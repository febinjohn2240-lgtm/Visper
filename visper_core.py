"""Visper core: prompts, Gemini calls (retry, fallback, streaming), parsing and stats.

No Streamlit dependency, so everything here can be unit-tested with plain Python.
"""
from __future__ import annotations

import json
import re
import time
from collections import defaultdict
from typing import Any, Iterable, Iterator

APP_VERSION = "v4.0"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_FALLBACK_MODEL = "gemini-3.1-flash-lite"
LETTERS = ("A", "B", "C", "D")
MIXED = "Mixed topics"

TOPICS = [
    "Essential tools and shell",
    "Files, permissions and links",
    "Users, groups and sudo",
    "dnf, packages and repositories",
    "systemd and targets",
    "Disks, filesystems and LVM",
    "Networking and NetworkManager",
    "firewalld",
    "SELinux",
    "cron and at",
    "Logs and journalctl",
    "Boot and GRUB",
    "Processes",
    "Archives and transfer",
    "NFS and autofs",
    "Shell scripting",
    "Podman/container fundamentals",
    "SSH, chrony and tuned",
]
DIFFICULTIES = ["Foundation", "Exam level", "Challenging"]
VERSIONS = ["9", "10"]

LESSON_STYLES = {
    "Full lesson": (
        "Teach this as a practical lesson. Include: plain explanation, syntax, a realistic command example, "
        "an explanation of each part, the expected result, how to verify, one common mistake and a memory tip. "
        "Clearly label risky changes."
    ),
    "Quick cheat sheet": (
        "Answer as a compact cheat sheet: the most useful commands/options grouped logically, each with a "
        "one-line purpose. Keep it short and scannable. Label risky commands."
    ),
    "Hands-on lab": (
        "Turn this into a hands-on lab: a short scenario, numbered steps the learner types in a VM, the "
        "expected output after key steps, verification commands and a cleanup/undo section. Label risky commands."
    ),
    "Troubleshooting": (
        "Treat this as a troubleshooting request: list likely causes from most to least probable, the safe "
        "diagnostic commands to run first (and what each result means), then the fix. Label risky commands."
    ),
    "Explain like I'm new": (
        "Explain for a complete beginner using simple language and an analogy, then show one tiny example "
        "command with its output explained line by line."
    ),
}


class GeminiError(Exception):
    """A Gemini problem with a human-readable message."""

    def __init__(self, message: str, transient: bool = False, model_unavailable: bool = False):
        super().__init__(message)
        self.transient = transient  # Google is busy / rate limited: waiting may help
        self.model_unavailable = model_unavailable  # model retired or not found: try another model


_MODEL_GONE_MARKERS = ("not_found", "no longer available", "is not found", "not supported for generatecontent")


def is_model_unavailable(message: str) -> bool:
    lowered = (message or "").lower()
    return any(m in lowered for m in _MODEL_GONE_MARKERS)


_TRANSIENT_MARKERS = (
    "503", "unavailable", "429", "resource_exhausted", "overloaded",
    "high demand", "timeout", "timed out", "deadline", "internal", "500",
)
_BACKOFF_SECONDS = (2, 5, 10)


def is_transient(message: str) -> bool:
    lowered = (message or "").lower()
    return any(m in lowered for m in _TRANSIENT_MARKERS)


# ---------- prompts ----------
def system_prompt(version: str = "9") -> str:
    return (
        f"You are Visper {APP_VERSION}, a precise RHEL {version} / RHCSA coach. Teach terminal-first.\n"
        "Never claim to have executed commands or to see the learner's system. For each command explain its "
        "purpose, syntax, a realistic example, the expected result and how to verify it.\n"
        "Label state-changing or risky commands clearly (for example '⚠️ changes system state') and give safe "
        "inspection commands first. Prefer RHEL-native tools and say where behaviour differs between versions.\n"
        "Exam tasks must be original RHCSA-style practice, never claimed to be official Red Hat questions.\n"
        "If you are unsure of a detail, say so and point to `man` pages or /usr/share/doc instead of guessing.\n"
        "Put commands in fenced ```bash blocks. Assess technical correctness fairly."
    )


def study_prompt(question: str, history: list[dict], style: str = "Full lesson") -> str:
    instruction = LESSON_STYLES.get(style, LESSON_STYLES["Full lesson"])
    context = "\n\n".join(f'{m["role"]}: {str(m["content"])[:1500]}' for m in history[-8:])
    if context:
        context = f"Conversation so far:\n{context}\n\n"
    return f"{instruction}\n\n{context}Latest request:\n{question}"


def _topic_text(topic: str) -> str:
    return "a mixed RHCSA topic (choose any exam-relevant area)" if topic == MIXED else topic


def exam_question_prompt(topic: str, difficulty: str, previous: Iterable[str], version: str = "9") -> str:
    prev = [p.strip()[:200] for p in previous if p and p.strip()][-20:]
    return (
        f"Create exactly one practical, original RHEL {version} RHCSA-style task about {_topic_text(topic)}. "
        f"Difficulty: {difficulty}.\n"
        "Format with these markdown headings: **Scenario**, **Task** (numbered requirements the learner must "
        "perform on a lab system), **Constraints** (only if needed).\n"
        "Do NOT include hints, the answer or a marking rubric.\n"
        f"Avoid repeating these earlier tasks: {json.dumps(prev, ensure_ascii=False)}"
    )


def hint_prompt(question: str) -> str:
    return (
        "Give ONE short hint (2-3 sentences) for this task. Point to the right tool or concept but do NOT give "
        f"the full command sequence or the answer.\n\nTask:\n{question}"
    )


_MARKING_SHAPE = {
    "score": 0,
    "correct_points": ["..."],
    "missing_or_incorrect": ["..."],
    "ideal_commands": "multi-line command sequence",
    "verification": "how to verify the result",
    "tip": "one improvement tip",
}


def marking_prompt(question: str, answer: str, seconds: int, hints_used: int = 0) -> str:
    return (
        "Mark this answer for RHEL RHCSA practical correctness. Score out of 10 (a real exam needs about 70%). "
        "Be fair: accept valid alternative commands that achieve the same result. Do not credit unsafe commands, "
        "and do not credit commands that would not persist across a reboot when persistence was required.\n"
        "Return valid JSON only, in exactly this shape:\n"
        f"{json.dumps(_MARKING_SHAPE, ensure_ascii=False)}\n\n"
        f"Task:\n{question}\n\nCandidate answer:\n{answer}\n\n"
        f"Time taken: {seconds} seconds. Hints used: {hints_used}."
    )


def drill_prompt(topic: str, n: int, difficulty: str, previous: Iterable[str], version: str = "9") -> str:
    prev = [p.strip()[:120] for p in previous if p and p.strip()][-25:]
    example = {
        "questions": [
            {
                "question": "...",
                "options": {"A": "...", "B": "...", "C": "...", "D": "..."},
                "answer": "A",
                "topic": "one of the allowed topics",
                "explanation": "why the answer is right and why the common wrong picks fail",
            }
        ]
    }
    return (
        f"Create exactly {n} original multiple-choice questions for RHEL {version} / RHCSA practice about "
        f"{_topic_text(topic)}. Difficulty: {difficulty}.\n"
        "Test commands, options, file paths, config files and concepts. Exactly one option is correct, the "
        "distractors must be plausible, and the wording must not be tricky. Use `inline code` for commands.\n"
        f'"topic" must be one of: {", ".join(TOPICS)}.\n'
        f"Avoid repeating: {json.dumps(prev, ensure_ascii=False)}\n"
        "Return valid JSON only, in exactly this shape:\n"
        f"{json.dumps(example, ensure_ascii=False)}"
    )


# ---------- parsing ----------
def parse_json(text: str) -> Any:
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise


def _as_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def verdict_for(score: float) -> str:
    return "Pass" if score >= 7 else "Partial" if score >= 4 else "Fail"


def parse_marking(text: str) -> dict | None:
    """Parse the marking JSON into a clean dict, or None if it is unusable."""
    try:
        data = parse_json(text)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    try:
        score = float(data.get("score"))
    except (TypeError, ValueError):
        return None
    ideal = data.get("ideal_commands", "")
    if isinstance(ideal, list):
        ideal = "\n".join(str(x) for x in ideal)
    return {
        "score": round(max(0.0, min(10.0, score)), 1),
        "correct_points": _as_list(data.get("correct_points")),
        "missing_or_incorrect": _as_list(data.get("missing_or_incorrect")),
        "ideal_commands": str(ideal).strip(),
        "verification": str(data.get("verification", "")).strip(),
        "tip": str(data.get("tip", "")).strip(),
    }


def clean_mcq(raw: Any, default_topic: str = MIXED) -> dict | None:
    if not isinstance(raw, dict):
        return None
    text = str(raw.get("question", "")).strip()
    options = raw.get("options")
    if not text or not isinstance(options, dict):
        return None
    options = {k: str(options.get(k, "")).strip() for k in LETTERS}
    if not all(options.values()) or len(set(options.values())) != 4:
        return None
    match = re.match(r"^\s*([A-D])\b", str(raw.get("answer", "")).upper())
    if not match:
        return None
    topic = str(raw.get("topic", "")).strip()
    if topic not in TOPICS:
        topic = default_topic
    return {
        "question": text,
        "options": options,
        "answer": match.group(1),
        "topic": topic,
        "explanation": str(raw.get("explanation", "")).strip(),
    }


# ---------- Gemini ----------
def _config(types, system: str, json_mode: bool, temperature: float):
    kwargs = {"system_instruction": system, "temperature": temperature}
    if json_mode:
        kwargs["response_mime_type"] = "application/json"
    return types.GenerateContentConfig(**kwargs)


def generate_text(
    api_key: str,
    model: str,
    prompt: str,
    system: str,
    json_mode: bool = False,
    temperature: float = 0.3,
    retries: int = 3,
) -> str:
    """One model, with retries and backoff for temporary errors."""
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:  # pragma: no cover
        raise GeminiError("google-genai is not installed. Run: pip install -r requirements.txt") from exc

    last = "Unknown error"
    for attempt in range(retries + 1):
        try:
            client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=90_000))
            result = client.models.generate_content(
                model=model, contents=prompt, config=_config(types, system, json_mode, temperature)
            )
            if getattr(result, "text", None):
                return result.text
            last = "Gemini returned an empty response."
        except Exception as exc:
            last = str(exc)
            if not is_transient(last):
                break  # bad key, unknown model, etc.: retrying will not help
        if attempt < retries:
            time.sleep(_BACKOFF_SECONDS[min(attempt, len(_BACKOFF_SECONDS) - 1)])
    raise GeminiError(last, transient=is_transient(last), model_unavailable=is_model_unavailable(last))


def ask(api_key: str, model: str, fallback: str, prompt: str, system: str, json_mode: bool = False) -> str:
    """Main model first; if it is busy or unavailable, try the backup model once."""
    try:
        return generate_text(api_key, model, prompt, system, json_mode)
    except GeminiError as exc:
        backup = (fallback or "").strip()
        if (exc.transient or exc.model_unavailable) and backup and backup != model:
            return generate_text(api_key, backup, prompt, system, json_mode)
        raise


def stream_text(api_key: str, model: str, fallback: str, prompt: str, system: str) -> Iterator[str]:
    """Yield answer text as it arrives. Retries/falls back only before any text was shown."""
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:  # pragma: no cover
        raise GeminiError("google-genai is not installed. Run: pip install -r requirements.txt") from exc

    models = [model] + ([fallback.strip()] if fallback and fallback.strip() and fallback.strip() != model else [])
    last = "Unknown error"
    for m in models:
        for attempt in range(3):
            started = False
            try:
                client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=120_000))
                for chunk in client.models.generate_content_stream(
                    model=m, contents=prompt, config=_config(types, system, False, 0.3)
                ):
                    text = getattr(chunk, "text", None)
                    if text:
                        started = True
                        yield text
                if started:
                    return
                last = "Gemini returned an empty response."
            except Exception as exc:
                if started:
                    yield f"\n\n⚠️ *Response interrupted: {exc}*"
                    return
                last = str(exc)
                if is_model_unavailable(last):
                    break  # this model is gone: move on to the backup model
                if not is_transient(last):
                    raise GeminiError(last) from exc
            if attempt < 2:
                time.sleep(_BACKOFF_SECONDS[attempt])
    raise GeminiError(last, transient=is_transient(last), model_unavailable=is_model_unavailable(last))


def generate_drill(
    api_key: str,
    model: str,
    fallback: str,
    topic: str,
    n: int,
    difficulty: str,
    previous: Iterable[str],
    version: str,
    system: str,
    batch: int = 10,
) -> list[dict]:
    """Generate up to n validated, de-duplicated MCQs in batches."""
    avoid = list(previous)
    seen = {re.sub(r"\W+", "", a.lower()) for a in avoid}
    out: list[dict] = []
    default_topic = topic if topic in TOPICS else MIXED
    max_calls = -(-n // batch) + 2
    calls = 0
    while len(out) < n and calls < max_calls:
        calls += 1
        want = min(batch, n - len(out))
        prompt = drill_prompt(topic, want, difficulty, avoid, version)
        try:
            payload = parse_json(ask(api_key, model, fallback, prompt, system, json_mode=True))
        except (GeminiError, json.JSONDecodeError):
            if out:
                break
            raise
        raw_list = payload.get("questions") if isinstance(payload, dict) else payload
        for raw in raw_list if isinstance(raw_list, list) else []:
            q = clean_mcq(raw, default_topic)
            key = re.sub(r"\W+", "", q["question"].lower()) if q else ""
            if q and key not in seen and len(out) < n:
                seen.add(key)
                out.append(q)
                avoid.append(q["question"])
    return out


# ---------- stats / utilities ----------
def fmt_time(seconds: int) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def topic_summary(exam_history: list[dict], drill_history: list[dict]) -> list[dict]:
    data: dict[str, dict] = defaultdict(lambda: {"tasks": 0, "score": 0.0, "dn": 0, "dok": 0})
    for x in exam_history:
        if x.get("score") is None:
            continue
        d = data[x.get("topic") or MIXED]
        d["tasks"] += 1
        d["score"] += float(x["score"])
    for x in drill_history:
        d = data[x.get("topic") or MIXED]
        d["dn"] += 1
        d["dok"] += 1 if x.get("correct") else 0
    rows = []
    for topic, d in data.items():
        items = d["tasks"] + d["dn"]
        if not items:
            continue
        rows.append(
            {
                "Topic": topic,
                "Tasks": d["tasks"],
                "Avg score /10": round(d["score"] / d["tasks"], 1) if d["tasks"] else None,
                "Drill Qs": d["dn"],
                "Drill %": round(100 * d["dok"] / d["dn"]) if d["dn"] else None,
                "Overall %": round((d["score"] * 10 + d["dok"] * 100) / items),
            }
        )
    return sorted(rows, key=lambda r: r["Overall %"])


def chat_to_markdown(history: list[dict]) -> str:
    parts = ["# Visper study notes\n"]
    for m in history:
        who = "You" if m.get("role") == "user" else "Visper"
        parts.append(f"## {who}\n\n{m.get('content', '')}\n")
    return "\n".join(parts)


def validate_backup(data: Any) -> dict | None:
    if not isinstance(data, dict):
        return None
    out = {}
    for key in ("study", "exam_history", "drill_history"):
        value = data.get(key, [])
        if not isinstance(value, list) or not all(isinstance(x, dict) for x in value):
            return None
        out[key] = value
    if not all(m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str) for m in out["study"]):
        return None
    return out
