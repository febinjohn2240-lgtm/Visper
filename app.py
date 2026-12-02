"""Visper v4: RHEL / RHCSA terminal mentor (Streamlit + Gemini)."""
from __future__ import annotations

import hmac
import json
import os
import time
import uuid
from datetime import datetime

import pandas as pd
import streamlit as st

import visper_core as core

st.set_page_config(page_title=f"Visper {core.APP_VERSION} | RHEL Mentor", page_icon="🐧", layout="wide")

st.markdown(
    """<style>
.block-container{max-width:1180px;padding-top:1.2rem}
.vishead{font-family:ui-monospace,Consolas,monospace;border:1px solid #263746;background:#0d151d;
         border-radius:9px;padding:14px;margin-bottom:16px}
.visname{color:#9fe3b1;font-size:1.5rem;font-weight:700}.vissub{color:#91a6b6}
.stChatMessage{border:1px solid #263746;border-radius:10px}
textarea,input,code{font-family:ui-monospace,Consolas,monospace!important}
.stButton button,.stDownloadButton button{border-radius:8px}
</style>""",
    unsafe_allow_html=True,
)
st.markdown(
    f'<div class="vishead"><div class="visname">🐧 VISPER / {core.APP_VERSION}</div>'
    '<div class="vissub">RHEL · Linux terminal mentor · RHCSA practice</div></div>',
    unsafe_allow_html=True,
)


# ---------- settings & state ----------
def setting(name: str, default: str = "") -> str:
    try:
        value = st.secrets.get(name)
    except Exception:
        value = None
    return str(value) if value else os.getenv(name, default)


DEFAULTS = {"study": [], "exam": None, "exam_history": [], "drill": None, "drill_history": [], "authed": False}
for _k, _v in DEFAULTS.items():
    if _k not in st.session_state:
        st.session_state[_k] = _v.copy() if isinstance(_v, list) else _v

# Optional password gate (set APP_PASSWORD in secrets for public deployments)
_pw = setting("APP_PASSWORD")
if _pw and not st.session_state.authed:
    entered = st.text_input("Password", type="password")
    if entered:
        if hmac.compare_digest(entered, _pw):
            st.session_state.authed = True
            st.rerun()
        else:
            st.error("Wrong password.")
    st.stop()

secret_key = setting("GEMINI_API_KEY")
with st.sidebar:
    st.markdown("### `visper@rhel:~`")
    st.caption(core.APP_VERSION)
    typed_key = st.text_input(
        "Gemini API key",
        type="password",
        placeholder="Using key from secrets" if secret_key else "Paste your key here",
        help="Free key: aistudio.google.com. Never commit it to GitHub.",
    )
    model_name = st.text_input("Model", value=setting("GEMINI_MODEL", core.DEFAULT_MODEL)).strip()
    fallback = st.text_input(
        "Backup model",
        value=setting("GEMINI_FALLBACK_MODEL", core.DEFAULT_FALLBACK_MODEL),
        help="Used automatically when the main model is busy. Leave empty to disable.",
    ).strip()
    version = st.selectbox("RHEL version", core.VERSIONS, index=0)
    st.caption("Check Red Hat's official exam objectives for the version you are preparing for.")
    with st.expander("RHCSA topic coverage"):
        for t in core.TOPICS:
            st.write("• " + t)
    st.divider()
    if st.session_state.study:
        st.download_button(
            "Download study chat (.md)",
            data=core.chat_to_markdown(st.session_state.study),
            file_name=f"visper-notes-{datetime.now():%Y%m%d}.md",
            mime="text/markdown",
        )
    if st.button("Clear study chat"):
        st.session_state.study = []
        st.rerun()
    if st.button("Reset exam session"):
        st.session_state.exam = None
        st.rerun()

api_key = typed_key.strip() or secret_key
SYSTEM = core.system_prompt(version)


def ai(prompt: str, json_mode: bool = False) -> str:
    if not api_key:
        raise core.GeminiError("Add GEMINI_API_KEY in app Secrets or paste it in the sidebar.")
    return core.ask(api_key, model_name or core.DEFAULT_MODEL, fallback, prompt, SYSTEM, json_mode)


def show_error(exc: Exception):
    if getattr(exc, "model_unavailable", False):
        st.error(
            "The selected Gemini model is not available for your API key (it may have been retired). "
            "Open the sidebar and set Model to `gemini-3.5-flash-lite` or another current model."
        )
        with st.expander("Technical details"):
            st.code(str(exc))
    elif getattr(exc, "transient", False):
        st.error(
            "Google's Gemini servers are busy right now (temporary). The app already retried and tried the "
            "backup model. Wait a minute and try again."
        )
        with st.expander("Technical details"):
            st.code(str(exc))
    else:
        st.error(f"{exc}")


# ====================== 01 STUDY ======================
def tab_study():
    st.subheader("Study & Code")
    st.caption("Ask about a command, concept, configuration or troubleshooting task.")
    c1, c2, c3 = st.columns([2, 2, 1])
    style = c1.selectbox("Lesson style", list(core.LESSON_STYLES), key="study_style")
    pick = c2.selectbox("Quick topic", ["—"] + core.TOPICS, key="study_topic")
    quick = None
    c3.write("")
    if c3.button("Teach me") and pick != "—":
        quick = f"Teach me the essentials of: {pick}"

    for m in st.session_state.study:
        with st.chat_message(m["role"], avatar="🐧" if m["role"] == "assistant" else "🧑‍💻"):
            st.markdown(m["content"])

    typed = st.chat_input("Example: Explain chmod with a terminal example")
    user_text = (typed or quick or "").strip()
    if not user_text:
        return
    if not api_key:
        st.error("Add GEMINI_API_KEY in app Secrets or paste it in the sidebar.")
        return

    prompt = core.study_prompt(user_text, st.session_state.study, style)
    st.session_state.study.append({"role": "user", "content": user_text})
    with st.chat_message("user", avatar="🧑‍💻"):
        st.markdown(user_text)
    with st.chat_message("assistant", avatar="🐧"):
        try:
            answer = st.write_stream(
                core.stream_text(api_key, model_name or core.DEFAULT_MODEL, fallback, prompt, SYSTEM)
            )
        except core.GeminiError as exc:
            st.session_state.study.pop()  # let the user retry the same request
            show_error(exc)
            return
    st.session_state.study.append({"role": "assistant", "content": answer})


# ====================== 02 EXAM ======================
LENGTHS = {
    "Free practice (one task at a time)": 0,
    "Mock exam · 3 tasks": 3,
    "Mock exam · 5 tasks": 5,
    "Mock exam · 8 tasks": 8,
}


def fetch_question(ex: dict):
    previous = [h["question"] for h in st.session_state.exam_history[-20:]]
    ex["q"] = ai(core.exam_question_prompt(ex["topic"], ex["difficulty"], previous, version))
    ex.update(started=time.time(), hint=None, hints_used=0, draft="", result=None, index=ex["index"] + 1)


def render_review(result: dict):
    review = result["review"]
    if review is None:
        st.warning("Could not read a structured score, so here is the raw feedback.")
        st.markdown(result["raw"])
        return
    score = review["score"]
    verdict = core.verdict_for(score)
    {"Pass": st.success, "Partial": st.warning, "Fail": st.error}[verdict](
        f"**{score:g}/10 · {verdict}** · time {core.fmt_time(result['seconds'])}"
    )
    if review["correct_points"]:
        st.markdown("**✅ What you got right**")
        st.markdown("\n".join(f"- {p}" for p in review["correct_points"]))
    if review["missing_or_incorrect"]:
        st.markdown("**⚠️ Missing or incorrect**")
        st.markdown("\n".join(f"- {p}" for p in review["missing_or_incorrect"]))
    if review["ideal_commands"]:
        st.markdown("**Ideal command sequence**")
        st.code(review["ideal_commands"], language="bash")
    if review["verification"]:
        st.markdown("**Verification**")
        st.markdown(review["verification"])
    if review["tip"]:
        st.info("💡 " + review["tip"])


def render_exam_summary(ex: dict):
    scored = [r["score"] for r in ex["records"] if r["score"] is not None]
    st.success(f"Session complete: {len(ex['records'])} task(s) submitted")
    if scored:
        c1, c2, c3 = st.columns(3)
        avg = sum(scored) / len(scored)
        c1.metric("Average score", f"{avg:.1f}/10")
        c2.metric("Overall", f"{round(avg * 10)}%", help="A real exam needs about 70%.")
        c3.metric("Total time", core.fmt_time(sum(r["seconds"] for r in ex["records"])))
    for i, r in enumerate(ex["records"], 1):
        label = "n/a" if r["score"] is None else f"{r['score']:g}/10"
        with st.expander(f"Task {i} · {label} · {core.fmt_time(r['seconds'])} · hints {r['hints']}"):
            st.markdown("**Task**")
            st.markdown(r["question"])
            st.markdown("**Your answer**")
            st.code(r["answer"], language="bash")
            if r["review"]:
                render_review({"review": r["review"], "raw": "", "seconds": r["seconds"]})
            else:
                st.markdown(r["raw"])
    if st.button("Start a new session", type="primary"):
        st.session_state.exam = None
        st.rerun()


def render_exam_active(ex: dict):
    total = ex["total"]
    label = f"Task {ex['index']} of {total}" if total else f"Task {ex['index']}"
    st.markdown(f"**{label}** · `{ex['topic']}` · {ex['difficulty']}")
    if total:
        done = ex["index"] - 1 + (1 if ex["result"] else 0)
        st.progress(done / total)
    st.markdown(ex["q"])

    if ex["result"] is None:
        elapsed = int(time.time() - ex["started"])
        st.caption(f"⏱ {core.fmt_time(elapsed)} elapsed (refreshes when you interact)")
        if ex["hint"]:
            st.info("**Hint:** " + ex["hint"])
        with st.form(f"answer_{ex['id']}_{ex['index']}"):
            answer = st.text_area(
                "Your answer / commands",
                value=ex["draft"],
                key=f"ans_{ex['id']}_{ex['index']}",
                height=170,
                placeholder="Type the commands you would run, and briefly explain your approach...",
            )
            c1, c2 = st.columns(2)
            hint_clicked = c1.form_submit_button("💡 Show a hint", disabled=ex["hint"] is not None)
            submit = c2.form_submit_button("Submit for marking", type="primary")

        if hint_clicked:
            ex["draft"] = answer
            try:
                ex["hint"] = ai(core.hint_prompt(ex["q"]))
                ex["hints_used"] += 1
                st.rerun()
            except core.GeminiError as exc:
                show_error(exc)
        elif submit:
            if not answer.strip():
                st.warning("Enter an answer first.")
                return
            seconds = int(time.time() - ex["started"])
            try:
                raw = ai(core.marking_prompt(ex["q"], answer, seconds, ex["hints_used"]), json_mode=True)
            except core.GeminiError as exc:
                show_error(exc)
                return
            review = core.parse_marking(raw)
            record = {
                "ts": datetime.now().isoformat(timespec="seconds"),
                "topic": ex["topic"],
                "difficulty": ex["difficulty"],
                "question": ex["q"],
                "answer": answer,
                "seconds": seconds,
                "hints": ex["hints_used"],
                "score": review["score"] if review else None,
                "review": review,
                "raw": "" if review else raw,
            }
            st.session_state.exam_history.append(record)
            ex["records"].append(record)
            ex["result"] = {"review": review, "raw": record["raw"], "seconds": seconds}
            st.rerun()
        return

    render_review(ex["result"])
    last = bool(total) and ex["index"] >= total
    c1, c2 = st.columns(2)
    if last:
        if c1.button("Finish & see summary", type="primary"):
            ex["finished"] = True
            st.rerun()
    elif c1.button("Next task", type="primary"):
        try:
            with st.spinner("Generating next task..."):
                fetch_question(ex)
            st.rerun()
        except core.GeminiError as exc:
            show_error(exc)
    if not last and c2.button("End session"):
        ex["finished"] = True
        st.rerun()


def tab_exam():
    st.subheader("RHCSA Exam Practice")
    st.caption("Original RHCSA-style practice, not official exam questions. Practise on a VM with a snapshot.")
    ex = st.session_state.exam
    if ex is None:
        c1, c2, c3 = st.columns(3)
        topic = c1.selectbox("Topic", [core.MIXED] + core.TOPICS, key="ex_topic")
        difficulty = c2.selectbox("Difficulty", core.DIFFICULTIES, index=1, key="ex_diff")
        length = c3.selectbox("Session", list(LENGTHS), key="ex_len")
        if st.button("Start", type="primary", key="ex_start"):
            new = {
                "id": uuid.uuid4().hex[:6], "topic": topic, "difficulty": difficulty, "total": LENGTHS[length],
                "index": 0, "q": None, "started": None, "hint": None, "hints_used": 0, "draft": "",
                "result": None, "records": [], "finished": False,
            }
            try:
                with st.spinner("Generating question..."):
                    fetch_question(new)
            except core.GeminiError as exc:
                show_error(exc)
                return
            st.session_state.exam = new
            st.rerun()
        return
    if ex["finished"]:
        render_exam_summary(ex)
    else:
        render_exam_active(ex)


# ====================== 03 DRILL ======================
def tab_drill():
    st.subheader("Quick Drill")
    st.caption("Multiple-choice command and concept drills, checked instantly with no marking delay.")
    drill = st.session_state.drill

    if drill is None:
        c1, c2, c3 = st.columns(3)
        topic = c1.selectbox("Topic", [core.MIXED] + core.TOPICS, key="dr_topic")
        difficulty = c2.selectbox("Difficulty", core.DIFFICULTIES, index=1, key="dr_diff")
        count = c3.select_slider("Questions", options=[5, 10, 15], value=10, key="dr_count")
        if st.button("Generate drill", type="primary", key="dr_go"):
            if not api_key:
                st.error("Add GEMINI_API_KEY in app Secrets or paste it in the sidebar.")
                return
            previous = [q["question"] for q in st.session_state.get("drill_seen", [])][-25:]
            try:
                with st.spinner("Preparing drill..."):
                    qs = core.generate_drill(
                        api_key, model_name or core.DEFAULT_MODEL, fallback, topic, count, difficulty,
                        previous, version, SYSTEM,
                    )
            except (core.GeminiError, json.JSONDecodeError) as exc:
                show_error(exc)
                return
            if not qs:
                st.warning("No valid questions came back. Please try again.")
                return
            st.session_state.drill_seen = (st.session_state.get("drill_seen", []) + qs)[-50:]
            st.session_state.drill = {"id": uuid.uuid4().hex[:6], "qs": qs, "answers": None}
            st.rerun()
        return

    qs = drill["qs"]
    if drill["answers"] is None:
        with st.form(f"drill_{drill['id']}"):
            picks = []
            for i, q in enumerate(qs):
                st.markdown(f"**{i + 1}. {q['question']}**")
                picks.append(
                    st.radio(
                        f"Answer {i + 1}",
                        list(core.LETTERS),
                        index=None,
                        format_func=lambda k, q=q: f"{k}. {q['options'][k]}",
                        key=f"dr_{drill['id']}_{i}",
                        label_visibility="collapsed",
                    )
                )
            submitted = st.form_submit_button("Check all answers", type="primary")
        if st.button("Cancel drill"):
            st.session_state.drill = None
            st.rerun()
        if submitted:
            drill["answers"] = picks
            for q, pick in zip(qs, picks):
                st.session_state.drill_history.append(
                    {"ts": datetime.now().isoformat(timespec="seconds"), "topic": q["topic"],
                     "question": q["question"], "correct": pick == q["answer"]}
                )
            st.rerun()
        return

    right = sum(1 for q, a in zip(qs, drill["answers"]) if a == q["answer"])
    st.success(f"Score: {right}/{len(qs)} ({round(100 * right / len(qs))}%)")
    for i, (q, pick) in enumerate(zip(qs, drill["answers"]), 1):
        ok = pick == q["answer"]
        with st.expander(f"{'✅' if ok else '❌'} {i}. {q['question']}", expanded=not ok):
            st.markdown(f"Your answer: **{pick + '. ' + q['options'][pick] if pick else 'not answered'}**")
            st.markdown(f"Correct answer: **{q['answer']}. {q['options'][q['answer']]}**")
            if q["explanation"]:
                st.info(q["explanation"])
    if st.button("New drill", type="primary"):
        st.session_state.drill = None
        st.rerun()


# ====================== 04 PROGRESS ======================
def tab_progress():
    st.subheader("Progress")
    exam_h, drill_h = st.session_state.exam_history, st.session_state.drill_history
    scored = [x["score"] for x in exam_h if x.get("score") is not None]
    c1, c2, c3 = st.columns(3)
    c1.metric("Exam tasks marked", len(scored), f"avg {sum(scored) / len(scored):.1f}/10" if scored else None)
    drill_ok = sum(1 for x in drill_h if x.get("correct"))
    c2.metric("Drill accuracy", f"{round(100 * drill_ok / len(drill_h))}%" if drill_h else "—")
    c3.metric("Drill questions", len(drill_h))

    rows = core.topic_summary(exam_h, drill_h)
    if rows:
        st.markdown("**By topic (weakest first)**")
        st.dataframe(
            pd.DataFrame(rows),
            hide_index=True,
            column_config={"Overall %": st.column_config.ProgressColumn("Overall %", min_value=0, max_value=100, format="%d%%")},
        )
        weak = [r["Topic"] for r in rows if r["Overall %"] < 60][:4]
        if weak:
            st.warning("Focus next on: " + ", ".join(weak))
    else:
        st.info("Complete exam tasks or drills to see your progress.")

    st.divider()
    st.markdown("**Backup & restore**")
    st.caption("Progress lives in this browser session only. Download a backup to keep it.")
    backup = {k: st.session_state[k] for k in ("study", "exam_history", "drill_history")}
    st.download_button(
        "Download progress backup",
        data=json.dumps(backup, ensure_ascii=False, indent=1),
        file_name=f"visper-progress-{datetime.now():%Y%m%d}.json",
        mime="application/json",
    )
    uploaded = st.file_uploader("Restore from backup", type="json", key="restore_file")
    if uploaded is not None and st.button("Restore (replaces current progress)"):
        try:
            data = core.validate_backup(json.load(uploaded))
        except (json.JSONDecodeError, UnicodeDecodeError):
            data = None
        if data is None:
            st.error("That file is not a valid Visper backup.")
        else:
            for key, value in data.items():
                st.session_state[key] = value
            st.success("Progress restored.")
            st.rerun()
    if (exam_h or drill_h) and st.button("Clear exam & drill history"):
        st.session_state.exam_history, st.session_state.drill_history = [], []
        st.rerun()


# ====================== LAYOUT ======================
t1, t2, t3, t4 = st.tabs(["01  STUDY & CODE", "02  RHCSA EXAM", "03  QUICK DRILL", "04  PROGRESS"])
with t1:
    tab_study()
with t2:
    tab_exam()
with t3:
    tab_drill()
with t4:
    tab_progress()

st.divider()
st.caption(
    f"Visper {core.APP_VERSION} · Study and practice tool; not an official Red Hat exam platform. "
    "AI answers can be wrong: verify with man pages and official documentation."
)
