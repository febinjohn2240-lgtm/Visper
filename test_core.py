import unittest

import visper_core as core


def mcq(**over):
    q = {
        "question": "Which command lists block devices?",
        "options": {"A": "lsblk", "B": "ls -b", "C": "blkls", "D": "devls"},
        "answer": "A",
        "topic": "Disks, filesystems and LVM",
        "explanation": "lsblk lists block devices.",
    }
    q.update(over)
    return q


class ParseTests(unittest.TestCase):
    def test_parse_json_variants(self):
        self.assertEqual(core.parse_json('{"a":1}'), {"a": 1})
        self.assertEqual(core.parse_json('```json\n{"a":1}\n```'), {"a": 1})
        self.assertEqual(core.parse_json('Sure! {"a":1} done'), {"a": 1})
        with self.assertRaises(Exception):
            core.parse_json("nothing")

    def test_marking_ok_and_clamped(self):
        m = core.parse_marking('{"score": 12, "correct_points": ["a"], "missing_or_incorrect": "b", '
                               '"ideal_commands": ["x", "y"], "verification": "v", "tip": "t"}')
        self.assertEqual(m["score"], 10.0)
        self.assertEqual(m["missing_or_incorrect"], ["b"])
        self.assertEqual(m["ideal_commands"], "x\ny")

    def test_marking_bad(self):
        self.assertIsNone(core.parse_marking("not json"))
        self.assertIsNone(core.parse_marking('{"score": "high"}'))
        self.assertIsNone(core.parse_marking("[1,2]"))

    def test_verdict(self):
        self.assertEqual(core.verdict_for(7), "Pass")
        self.assertEqual(core.verdict_for(6.9), "Partial")
        self.assertEqual(core.verdict_for(3.9), "Fail")

    def test_mcq_validation(self):
        self.assertEqual(core.clean_mcq(mcq(answer="b."))["answer"], "B")
        for bad in ("", "AB", "E", None):
            self.assertIsNone(core.clean_mcq(mcq(answer=bad)), bad)
        self.assertIsNone(core.clean_mcq(mcq(options={"A": "x", "B": "x", "C": "y", "D": "z"})))
        self.assertEqual(core.clean_mcq(mcq(topic="Nonsense"), "SELinux")["topic"], "SELinux")


class PromptTests(unittest.TestCase):
    def test_prompts(self):
        self.assertIn("RHEL 10", core.system_prompt("10"))
        p = core.exam_question_prompt(core.MIXED, "Challenging", ["old task"], "9")
        self.assertIn("mixed RHCSA topic", p)
        self.assertIn("old task", p)
        self.assertIn("firewalld", core.exam_question_prompt("firewalld", "Foundation", [], "9"))
        self.assertIn("Hints used: 2", core.marking_prompt("q", "a", 30, 2))
        self.assertIn("exactly 5", core.drill_prompt("SELinux", 5, "Foundation", [], "9"))

    def test_study_prompt_uses_style_and_history(self):
        hist = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "x" * 5000}]
        p = core.study_prompt("what is chmod", hist, "Quick cheat sheet")
        self.assertIn("cheat sheet", p)
        self.assertIn("what is chmod", p)
        self.assertLess(len(p), 2500)  # assistant text is truncated
        self.assertIn("practical lesson", core.study_prompt("q", [], "unknown style"))


class GeminiLogicTests(unittest.TestCase):
    def setUp(self):
        self._orig = core.generate_text

    def tearDown(self):
        core.generate_text = self._orig

    def test_fallback_on_transient(self):
        used = []

        def fake(api_key, model, prompt, system, json_mode=False, *a, **k):
            used.append(model)
            if model == "main":
                raise core.GeminiError("503", transient=True)
            return "ok"

        core.generate_text = fake
        self.assertEqual(core.ask("k", "main", "backup", "p", "s"), "ok")
        self.assertEqual(used, ["main", "backup"])

    def test_model_gone_detection_and_fallback(self):
        msg = "404 NOT_FOUND. models/gemini-2.5-flash is no longer available to new users"
        self.assertTrue(core.is_model_unavailable(msg))
        self.assertFalse(core.is_transient(msg))
        self.assertFalse(core.is_model_unavailable("503 UNAVAILABLE"))
        used = []

        def fake(api_key, model, prompt, system, json_mode=False, *a, **k):
            used.append(model)
            if model == "old":
                raise core.GeminiError(msg, model_unavailable=True)
            return "ok"

        core.generate_text = fake
        self.assertEqual(core.ask("k", "old", "new", "p", "s"), "ok")
        self.assertEqual(used, ["old", "new"])

    def test_no_fallback_on_permanent(self):
        used = []

        def fake(api_key, model, prompt, system, json_mode=False, *a, **k):
            used.append(model)
            raise core.GeminiError("API key not valid")

        core.generate_text = fake
        with self.assertRaises(core.GeminiError):
            core.ask("k", "main", "backup", "p", "s")
        self.assertEqual(used, ["main"])

    def test_drill_batches_and_dedupes(self):
        calls = []

        def fake(api_key, model, prompt, system, json_mode=False, *a, **k):
            calls.append(prompt)
            base = len(calls) * 100
            qs = [mcq(question=f"Question {base + i}?") for i in range(10)]
            qs.append(mcq(question="Question 100?"))  # duplicate of batch 1
            return '{"questions": %s}' % __import__("json").dumps(qs)

        core.generate_text = fake
        out = core.generate_drill("k", "m", "", "SELinux", 15, "Foundation", [], "9", "sys")
        self.assertEqual(len(out), 15)
        self.assertEqual(len({q["question"] for q in out}), 15)
        self.assertIn("Question 105?", calls[1])  # later batches avoid earlier questions

    def test_drill_keeps_partial_when_later_batch_fails(self):
        state = {"n": 0}

        def fake(api_key, model, prompt, system, json_mode=False, *a, **k):
            state["n"] += 1
            if state["n"] > 1:
                raise core.GeminiError("boom")
            return '{"questions": [%s]}' % ",".join(
                __import__("json").dumps(mcq(question=f"Q{i}?")) for i in range(10)
            )

        core.generate_text = fake
        out = core.generate_drill("k", "m", "", "SELinux", 15, "Foundation", [], "9", "sys")
        self.assertEqual(len(out), 10)


class StatsTests(unittest.TestCase):
    def test_summary_sorted_weakest_first(self):
        exam = [
            {"topic": "SELinux", "score": 4},
            {"topic": "SELinux", "score": 6},
            {"topic": "firewalld", "score": 9},
            {"topic": "firewalld", "score": None},
        ]
        drill = [{"topic": "SELinux", "correct": True}, {"topic": "firewalld", "correct": True}]
        rows = core.topic_summary(exam, drill)
        self.assertEqual([r["Topic"] for r in rows], ["SELinux", "firewalld"])
        self.assertEqual(rows[0]["Tasks"], 2)
        self.assertEqual(rows[0]["Avg score /10"], 5.0)
        self.assertEqual(rows[0]["Overall %"], round((10 * 10 + 100) / 3))

    def test_misc(self):
        self.assertEqual(core.fmt_time(125), "02:05")
        self.assertEqual(core.fmt_time(-5), "00:00")
        self.assertIn("## You", core.chat_to_markdown([{"role": "user", "content": "hi"}]))

    def test_backup_validation(self):
        ok = {"study": [{"role": "user", "content": "x"}], "exam_history": [], "drill_history": []}
        self.assertIsNotNone(core.validate_backup(ok))
        self.assertIsNone(core.validate_backup({"study": [{"role": "bot", "content": "x"}]}))
        self.assertIsNone(core.validate_backup({"exam_history": "x"}))
        self.assertIsNone(core.validate_backup([]))


if __name__ == "__main__":
    unittest.main()
