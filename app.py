from __future__ import annotations

import os
import shutil
import subprocess
import time
from datetime import datetime

import streamlit as st
from google import genai
from google.genai import types
from openai import OpenAI

APP_TITLE = "Visper"
APP_VERSION = "v4.0"
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

TOPICS = [
    "Essential tools and shell usage", "Files, directories, links, and permissions",
    "Users, groups, and sudo", "dnf, packages, and repositories",
    "systemd services and targets", "Disks, filesystems, and LVM",
    "Networking and NetworkManager", "firewalld", "SELinux",
    "cron and at scheduling", "Logs and journalctl", "Boot process and GRUB",
    "Process management", "Archives and file transfer", "NFS and autofs",
    "Shell scripting", "Podman and containers",
]

SYSTEM_PROMPT = """You are Visper v4.0, a practical RHEL 9 and RHCSA mentor.
Keep answers concise, readable, and example-first. For command explanations use:
Purpose (brief), Syntax, Example, What each part does, Verification, and one memory tip.
Do not add long introductions or unnecessary sections.
Never claim to execute commands or inspect the user's system. Never invent output.
Start troubleshooting with read-only diagnostics. Clearly label commands that change
system state and explain important risks. Flag RHEL-version differences.
Exam practice must be original RHCSA-style practice, not claimed official questions.
Assess answers fairly and explain the score, correct points, omissions, ideal approach,
verification, and one improvement tip.
"""

def secret(name: str) -> str | None:
    try:
        value = st.secrets.get(name)
    except Exception:
        value = None
    return value or os.getenv(name)

def call_model(provider: str, prompt: str, system: str = SYSTEM_PROMPT) -> str:
    if provider == "Gemini":
        key = secret("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY is missing from Streamlit Secrets.")
        client = genai.Client(api_key=key)
        result = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(system_instruction=system, temperature=0.3),
        )
        answer = getattr(result, "text", None)
    else:
        key = secret("OPENAI_API_KEY")
        if not key:
            raise RuntimeError("OPENAI_API_KEY is missing from Streamlit Secrets.")
        client = OpenAI(api_key=key)
        result = client.responses.create(
            model=OPENAI_MODEL,
            instructions=system,
            input=prompt,
        )
        answer = result.output_text
    if not answer:
        raise RuntimeError("The selected model returned an empty response.")
    return answer

def provider_status() -> str:
    return f"Gemini: {'ready' if secret('GEMINI_API_KEY') else 'key missing'} · OpenAI: {'ready' if secret('OPENAI_API_KEY') else 'key missing'}"

def safe_local_man(command: str) -> str | None:
    """Try a local man page, only for a simple command name."""
    command = command.strip()
    if not command or not command.replace("-", "").replace("_", "").isalnum():
        return None
    man_bin = shutil.which("man")
    if not man_bin:
        return None
    try:
        completed = subprocess.run(
            [man_bin, command],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
            env={**os.environ, "MANPAGER": "cat", "PAGER": "cat"},
        )
        output = (completed.stdout or completed.stderr).strip()
        return output[:18000] if output else None
    except (OSError, subprocess.TimeoutExpired):
        return None

st.set_page_config(page_title="Visper v4.0 | RHEL Mentor", page_icon="🐧", layout="wide")

st.markdown("""
<style>
.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"]{background:#000!important;color:#fff!important}
[data-testid="stHeader"]{background:transparent}
.block-container{max-width:1200px;padding-top:1.1rem}
.visper-head{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;border:1px solid #333;background:#050505;border-radius:9px;padding:14px 18px;margin-bottom:16px}
.visper-title{color:#a6e3b1;font-size:1.5rem;font-weight:700}
.visper-sub{color:#bbb;font-size:.9rem}
.stMarkdown,.stMarkdown p,.stMarkdown li,.stChatMessage,[data-testid="stChatMessage"] p{color:#fff!important}
.stChatMessage{border:1px solid #333;border-radius:10px;background:#080808}
textarea,input,[data-testid="stChatInput"] textarea{background:#000!important;color:#fff!important;caret-color:#fff!important;border:1px solid #555!important;font-family:ui-monospace,SFMono-Regular,Consolas,monospace!important}
textarea::placeholder,input::placeholder{color:#bbb!important;opacity:1!important}
[data-testid="stCodeBlock"],[data-testid="stCodeBlock"] pre,[data-testid="stCodeBlock"] code,pre,code{background:#000!important;color:#fff!important}
[data-testid="stCodeBlock"] pre{border:1px solid #333!important;border-radius:8px!important;padding:14px!important}
.stButton button,.stFormSubmitButton button{background:#111!important;color:#fff!important;border:1px solid #555!important}
[data-testid="stTabs"] button{color:#fff!important}
</style>
""", unsafe_allow_html=True)

st.markdown(f"""
<div class="visper-head">
 <div class="visper-title">🐧 VISPER / {APP_VERSION}</div>
 <div class="visper-sub">RHEL 9 · Linux terminal mentor · RHCSA practice</div>
</div>
""", unsafe_allow_html=True)

for key, default in {
    "study_history": [], "exam_question": None, "exam_started": None,
    "exam_topic": None, "exam_history": [], "exam_count": 0,
    "exam_provider": "Gemini",
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

with st.sidebar:
    st.markdown("### `visper@rhel:~`")
    st.caption(APP_VERSION)
    st.caption(provider_status())
    st.caption(f"Gemini model: `{GEMINI_MODEL}`")
    st.caption(f"OpenAI model: `{OPENAI_MODEL}`")
    with st.expander("RHCSA topic coverage"):
        for topic in TOPICS:
            st.write("• " + topic)
    if st.button("Reset exam session", use_container_width=True):
        for key, value in {"exam_question": None, "exam_started": None, "exam_topic": None,
                           "exam_history": [], "exam_count": 0}.items():
            st.session_state[key] = value
        st.rerun()
    if st.button("Clear study history", use_container_width=True):
        st.session_state.study_history = []
        st.rerun()

study_tab, exam_tab, man_tab, troubleshoot_tab = st.tabs([
    "01  STUDY & CODE", "02  RHCSA EXAM", "03  MANUAL (man)", "04  ERROR HELP"
])

with study_tab:
    st.subheader("Study & Code")
    provider = st.selectbox("Model", ["Gemini", "OpenAI", "Compare both"], key="study_provider")
    st.caption("Short explanations, syntax, a practical example, and how it works.")
    for item in st.session_state.study_history:
        with st.chat_message(item["role"], avatar="🐧" if item["role"] == "assistant" else "👤"):
            st.markdown(item["content"])
    with st.form("study_form", clear_on_submit=True):
        study_question = st.text_area("Study request", placeholder="Example: Explain chmod and show a RHEL 9 example.", height=95)
        study_submit = st.form_submit_button("Explain", use_container_width=True)
    if study_submit and study_question.strip():
        st.session_state.study_history.append({"role": "user", "content": study_question.strip()})
        prompt = ("Explain this Linux/RHEL question in the concise format: purpose, syntax, example, "
                  "brief breakdown, verification, and one memory tip. Include a realistic RHEL 9 example.\n\n"
                  + study_question.strip())
        with st.spinner("Visper is answering..."):
            try:
                if provider == "Compare both":
                    gemini_answer = call_model("Gemini", prompt)
                    openai_answer = call_model("OpenAI", prompt)
                    answer = "### Gemini\n" + gemini_answer + "\n\n---\n\n### OpenAI\n" + openai_answer
                else:
                    answer = call_model(provider, prompt)
            except Exception as exc:
                answer = f"**Request failed:** {exc}\n\nCheck the selected provider's API key, model access, quota, and app logs."
        st.session_state.study_history.append({"role": "assistant", "content": answer})
        st.rerun()

with exam_tab:
    st.subheader("RHCSA Exam Practice")
    st.caption("Original RHCSA-style practice questions—not official or guaranteed exam questions.")
    exam_provider = st.selectbox("Question and marking model", ["Gemini", "OpenAI"], key="exam_model")
    topic = st.selectbox("Topic", ["Mixed topics"] + TOPICS, key="exam_topic_select")
    if st.button("Start / Next question", type="primary", use_container_width=True):
        chosen = topic if topic != "Mixed topics" else "a mixed selection from RHEL 9 RHCSA topics"
        previous = [x["question"] for x in st.session_state.exam_history[-30:]]
        prompt = (f"Create exactly one practical original RHEL 9 RHCSA-style task about {chosen}. "
                  "Give only the scenario and task; do not reveal answer, hints, or rubric. Avoid repeating these prior questions: "
                  + repr(previous))
        with st.spinner("Generating a question..."):
            try:
                st.session_state.exam_question = call_model(exam_provider, prompt)
                st.session_state.exam_topic = chosen
                st.session_state.exam_started = time.time()
                st.session_state.exam_provider = exam_provider
                st.session_state.exam_count += 1
            except Exception as exc:
                st.error(f"Could not generate question: {exc}")
    if st.session_state.exam_question:
        st.markdown(f"**Question {st.session_state.exam_count}** · `{st.session_state.exam_topic}`")
        st.markdown(st.session_state.exam_question)
        elapsed = int(time.time() - (st.session_state.exam_started or time.time()))
        st.caption(f"Timer running · {elapsed // 60:02d}:{elapsed % 60:02d}")
        with st.form("exam_answer_form"):
            exam_answer = st.text_area("Your answer / commands", height=150, placeholder="Type commands and explain your approach...")
            exam_submit = st.form_submit_button("Submit for marking", use_container_width=True)
        if exam_submit:
            if not exam_answer.strip():
                st.warning("Enter an answer before submitting.")
            else:
                seconds = int(time.time() - (st.session_state.exam_started or time.time()))
                mark_prompt = ("Assess this answer for RHEL 9 RHCSA practical correctness. Give score /10, verdict, "
                               "correct points, missing/incorrect points, ideal command sequence, verification, and one improvement tip. "
                               "Do not credit unsafe or incorrect commands.\nQuestion:\n"
                               + st.session_state.exam_question + "\nCandidate answer:\n" + exam_answer
                               + f"\nTime taken: {seconds} seconds.")
                with st.spinner("Marking answer..."):
                    try:
                        review = call_model(st.session_state.exam_provider, mark_prompt)
                    except Exception as exc:
                        review = f"**Could not mark answer:** {exc}"
                st.session_state.exam_history.append({
                    "question": st.session_state.exam_question, "topic": st.session_state.exam_topic,
                    "answer": exam_answer, "seconds": seconds, "review": review,
                })
                st.session_state.exam_question = None
                st.session_state.exam_started = None
                st.markdown("### Result")
                st.caption(f"Time taken: {seconds // 60:02d}:{seconds % 60:02d}")
                st.markdown(review)
    if st.session_state.exam_history:
        total = sum(x["seconds"] for x in st.session_state.exam_history)
        st.divider()
        st.markdown(f"**Session:** {len(st.session_state.exam_history)} submitted · total answer time {total // 60:02d}:{total % 60:02d}")
        for index, item in enumerate(reversed(st.session_state.exam_history), 1):
            with st.expander(f"Attempt {len(st.session_state.exam_history)-index+1} · {item['topic']} · {item['seconds']} sec"):
                st.markdown("**Question**"); st.markdown(item["question"])
                st.markdown("**Your answer**"); st.markdown(item["answer"])
                st.markdown("**Review**"); st.markdown(item["review"])

with man_tab:
    st.subheader("Linux manual lookup")
    st.caption("Uses the host's local `man` command if installed. If unavailable, Visper creates a clearly labelled manual-style explanation.")
    man_provider = st.selectbox("Explanation model", ["Gemini", "OpenAI"], key="man_provider")
    with st.form("man_form"):
        man_name = st.text_input("Command or manual topic", placeholder="e.g. chmod, systemctl, ssh")
        man_submit = st.form_submit_button("Look up manual", use_container_width=True)
    if man_submit and man_name.strip():
        local_page = safe_local_man(man_name)
        if local_page:
            st.markdown("#### Local manual page")
            st.code(local_page, language="text")
        else:
            st.info("A local `man` page is not available in this hosted environment. Showing a model-generated manual-style reference instead.")
        with st.spinner("Preparing reference..."):
            try:
                reference = call_model(man_provider,
                    f"Give a concise manual-page-style reference for Linux/RHEL 9 command or topic `{man_name}`. "
                    "Include NAME, SYNOPSIS, DESCRIPTION, OPTIONS (only common accurate ones), EXAMPLES, and SEE ALSO. "
                    "Distinguish general Linux from RHEL-specific behavior. Do not claim this is copied from the local man database.")
                st.markdown("#### Manual-style explanation")
                st.markdown(reference)
            except Exception as exc:
                st.error(f"Lookup failed: {exc}")

with troubleshoot_tab:
    st.subheader("Error & command troubleshooting")
    st.caption("Paste the exact error and relevant command/output. Remove passwords, tokens, keys, and private data first.")
    error_provider = st.selectbox("Model", ["Gemini", "OpenAI", "Compare both"], key="error_provider")
    with st.form("error_form"):
        error_text = st.text_area("Error message / command output", height=170, placeholder="Paste error text here...")
        context_text = st.text_input("Context (optional)", placeholder="RHEL version, command run, what you expected")
        error_submit = st.form_submit_button("Analyze error", use_container_width=True)
    if error_submit and error_text.strip():
        prompt = ("Troubleshoot this Linux/RHEL issue. Be concise. Explain likely meaning, likely causes, "
                  "start with safe read-only diagnostic commands, explain what each checks, then suggest fixes "
                  "only with risks and verification. Do not claim commands were run.\nContext: "
                  + context_text + "\nError/output:\n" + error_text)
        with st.spinner("Analyzing..."):
            try:
                if error_provider == "Compare both":
                    answer = "### Gemini\n" + call_model("Gemini", prompt) + "\n\n---\n\n### OpenAI\n" + call_model("OpenAI", prompt)
                else:
                    answer = call_model(error_provider, prompt)
                st.markdown(answer)
            except Exception as exc:
                st.error(f"Analysis failed: {exc}")

st.divider()
st.caption("Visper v4.0 · Study/practice assistant; not an official Red Hat exam platform.")
