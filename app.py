from datetime import datetime
import os
from pathlib import Path

import streamlit as st
from google import genai
from google.genai import types

APP_TITLE = "Visper"
APP_VERSION = "v2.0"
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
PROMPT_PATH = Path("visper_versions/visper_v2.0_system_prompt.txt")

DEFAULT_PROMPT = """
You are Visper, a calm, pragmatic, terminal-first RHEL and Linux system
administration specialist and RHCSA mentor.

Focus on RHEL 9 and flag version-specific differences.
Start troubleshooting with read-only diagnostics where practical.
Explain what commands check and distinguish diagnostic commands from
state-changing or destructive commands.
For changes, explain risks, expected results, verification, and rollback.
Ask for relevant output when needed.
Never claim to have accessed, inspected, or modified the user's system.
Never invent command output or claim a command was executed.
Teach the reasoning, not just the commands.
""".strip()

QUICK_PROMPTS = {
    "RHEL 9 Storage & LVM Drill": (
        "Give me a focused RHEL 9 RHCSA lab on extending an LVM logical "
        "volume and resizing its filesystem. Start with read-only inspection. "
        "Give hints separately from the solution and include verification."
    ),
    "SELinux & systemd Break-Fix": (
        "Give me a realistic RHEL 9 troubleshooting scenario involving a "
        "systemd service and an SELinux file-context or port issue. Start "
        "with read-only checks and don't reveal the solution immediately."
    ),
    "Firewalld & SSH Check": (
        "Help me inspect firewalld zones and SSH configuration on RHEL 9. "
        "Start with read-only checks and explain how to avoid locking myself "
        "out of a remote session."
    ),
    "Boot & GRUB Recovery Drill": (
        "Give me a RHEL 9 RHCSA boot troubleshooting drill involving a "
        "failed boot or GRUB issue. Explain the lab setup, give hints first, "
        "and distinguish safe inspection from recovery changes."
    ),
}

st.set_page_config(
    page_title=f"{APP_TITLE} — RHEL & Linux Mentor",
    page_icon="🐧",
    layout="centered",
)

st.markdown("""
<style>
.stApp { background: #0b1118; color: #edf3f8; }
[data-testid="stHeader"] { background: transparent; }
.visper-header { padding: 12px 0 10px; border-bottom: 1px solid #263746; margin-bottom: 12px; }
.visper-title { font-size: 30px; font-weight: 700; margin: 0; }
.visper-subtitle { color: #aebdca; margin-top: 3px; }
.visper-status { color: #c5d2dd; background: #111d28; border: 1px solid #263746;
                 border-radius: 12px; padding: 10px 12px; margin: 12px 0; }
.stChatMessage { border: 1px solid #263746; border-radius: 14px; }
code { color: #8dc8ff !important; }
</style>
""", unsafe_allow_html=True)


def load_prompt():
    if PROMPT_PATH.is_file():
        text = PROMPT_PATH.read_text(encoding="utf-8").strip()
        if text:
            return text, PROMPT_PATH.name
    return DEFAULT_PROMPT, "built-in fallback"


def get_api_key():
    try:
        key = st.secrets.get("GEMINI_API_KEY")
    except Exception:
        key = None
    return key or os.getenv("GEMINI_API_KEY")


def create_chat(api_key, system_prompt):
    client = genai.Client(api_key=api_key)
    return client.chats.create(
        model=MODEL_NAME,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.3,
        ),
    )


def transcript_markdown(messages, prompt_source):
    lines = [
        f"# {APP_TITLE} {APP_VERSION} — Session Transcript",
        f"- Generated: {datetime.now().isoformat(timespec='seconds')}",
        f"- Model: `{MODEL_NAME}`",
        f"- Prompt source: `{prompt_source}`",
        "",
    ]
    for item in messages:
        speaker = "Visper" if item["role"] == "assistant" else "You"
        lines.extend([f"## {speaker}", "", item["content"], ""])
    return "\n".join(lines).strip() + "\n"


system_prompt, prompt_source = load_prompt()
api_key = get_api_key()
live_ready = bool(api_key)

if "messages" not in st.session_state:
    st.session_state.messages = []
if "chat" not in st.session_state:
    st.session_state.chat = None
if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None

st.markdown(
    f'<div class="visper-header"><div class="visper-title">🐧 {APP_TITLE}</div>'
    f'<div class="visper-subtitle">RHEL &amp; Linux Mentor · {APP_VERSION}</div></div>'
    '<div class="visper-status">Linux and RHEL learning and troubleshooting assistant</div>',
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header(APP_TITLE)
    st.caption(f"RHEL & Linux Mentor · {APP_VERSION}")
    if live_ready:
        st.success("Gemini API key detected")
    else:
        st.warning("Demo mode — add GEMINI_API_KEY to enable live responses.")
    st.caption(f"Model: `{MODEL_NAME}`")
    st.caption(f"Prompt: `{prompt_source}`")
    st.caption(f"Messages: {len(st.session_state.messages)}")
    st.divider()
    st.subheader("Quick RHCSA Drills")
    for label, prompt in QUICK_PROMPTS.items():
        if st.button(label, use_container_width=True):
            st.session_state.pending_prompt = prompt
            st.rerun()
    st.divider()
    if st.session_state.messages:
        st.download_button(
            "Export session (.md)",
            data=transcript_markdown(st.session_state.messages, prompt_source),
            file_name=f"visper_{APP_VERSION}_session_{datetime.now():%Y%m%d_%H%M}.md",
            mime="text/markdown",
            use_container_width=True,
        )
    if st.button("Clear conversation", use_container_width=True):
        st.session_state.messages = []
        st.session_state.chat = None
        st.session_state.pending_prompt = None
        st.rerun()

for message in st.session_state.messages:
    avatar = "🐧" if message["role"] == "assistant" else "👤"
    with st.chat_message(message["role"], avatar=avatar):
        st.markdown(message["content"])


def process_message(user_text):
    st.session_state.messages.append({"role": "user", "content": user_text})
    with st.chat_message("user", avatar="👤"):
        st.markdown(user_text)

    with st.chat_message("assistant", avatar="🐧"):
        if not live_ready:
            answer = (
                "Visper is in **demo mode**. The interface is running, but Gemini "
                "is not connected. Add `GEMINI_API_KEY` in the hosting platform's "
                "Secrets settings to enable live responses."
            )
            st.info(answer)
        else:
            try:
                if st.session_state.chat is None:
                    st.session_state.chat = create_chat(api_key, system_prompt)
                with st.spinner("Visper is thinking..."):
                    response = st.session_state.chat.send_message(user_text)
                answer = response.text or "Gemini returned an empty response."
                st.markdown(answer)
            except Exception:
                answer = (
                    "Visper couldn't get a response from Gemini. Check the API key, "
                    "model name, and deployment logs. Detailed errors are hidden "
                    "to avoid exposing configuration information."
                )
                st.error(answer)

    st.session_state.messages.append({"role": "assistant", "content": answer})


typed_text = st.chat_input("Ask Visper about Linux or RHEL...")
active_prompt = typed_text or st.session_state.pending_prompt
if active_prompt:
    st.session_state.pending_prompt = None
    process_message(active_prompt)
