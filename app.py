import os, time
from datetime import datetime
import streamlit as st
from google import genai
from google.genai import types

APP_VERSION = "v3.0"
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
TOPICS = [
"Essential tools and shell", "Files, permissions and links", "Users, groups and sudo",
"dnf, packages and repositories", "systemd and targets", "Disks, filesystems and LVM",
"Networking and NetworkManager", "firewalld", "SELinux", "cron and at",
"Logs and journalctl", "Boot and GRUB", "Processes", "Archives and transfer",
"NFS and autofs", "Shell scripting", "Podman/container fundamentals"
]
SYSTEM = """You are Visper v3.0, a precise RHEL 9/RHCSA coach. Teach terminal-first.
Never claim to execute commands. Explain command purpose, syntax, realistic example,
expected result and verification. Label state-changing or risky commands and give
safe inspection first. Exam questions must be original RHCSA-style practice, not
claimed official questions. Assess technical correctness fairly."""
def api_key():
    try: return st.secrets.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY")
    except Exception: return os.getenv("GEMINI_API_KEY")
def ask(prompt):
    key=api_key()
    if not key: raise RuntimeError("Add GEMINI_API_KEY in Streamlit app Secrets.")
    client=genai.Client(api_key=key)
    result=client.models.generate_content(model=MODEL, contents=prompt,
        config=types.GenerateContentConfig(system_instruction=SYSTEM, temperature=0.3))
    if not getattr(result,"text",None): raise RuntimeError("Gemini returned an empty response.")
    return result.text

st.set_page_config(page_title="Visper v3.0 | RHEL Mentor", page_icon="🐧", layout="wide")
st.markdown("""<style>
.stApp{background:#080d12;color:#d7e2ea}.block-container{max-width:1180px;padding-top:1.2rem}
.vishead{font-family:ui-monospace,Consolas,monospace;border:1px solid #263746;background:#0d151d;border-radius:9px;padding:14px;margin-bottom:16px}
.visname{color:#9fe3b1;font-size:1.5rem;font-weight:700}.vissub{color:#91a6b6}
.stChatMessage{border:1px solid #263746;border-radius:10px;background:#0c141c}
textarea,input,code{font-family:ui-monospace,Consolas,monospace!important}
/* Dark background and readable text */
.stApp,
[data-testid="stAppViewContainer"],
[data-testid="stMain"],
[data-testid="stChatInput"],
[data-testid="stTextArea"] {
background-color: #000000 !important;
color: #ffffff !important;
}

/* Chat and study/exam text boxes */
textarea,
input,
[data-testid="stChatInput"] textarea,
[data-testid="stTextArea"] textarea {
background-color: #000000 !important;
color: #ffffff !important;
caret-color: #ffffff !important;
border: 1px solid #666666 !important;
}

/* Placeholder text */
textarea::placeholder,
input::placeholder {
color: #bdbdbd !important;
opacity: 1 !important;
}

/* Buttons */
.stButton button,
.stFormSubmitButton button {
background-color: #111111 !important;
color: #ffffff !important;
border: 1px solid #666666 !important;
}

/* Chat messages */
[data-testid="stChatMessage"] {
background-color: #080808 !important;
color: #ffffff !important;
border: 1px solid #333333 !important;
}
/* Assistant and user message text */
[data-testid="stChatMessage"],
[data-testid="stChatMessage"] p,
[data-testid="stChatMessage"] li,
[data-testid="stChatMessage"] span {
color: #ffffff !important;
}

/* Study and exam typing areas */
textarea,
[data-testid="stChatInput"] textarea {
background-color: #000000 !important;
color: #ffffff !important;
caret-color: #ffffff !important;
}

/* Placeholder text */
textarea::placeholder {
color: #bdbdbd !important;
opacity: 1 !important;
}
/* Readable terminal-style code blocks */
.stApp,
[data-testid="stAppViewContainer"] {
background: #000000 !important;
color: #ffffff !important;
}

[data-testid="stCodeBlock"],
[data-testid="stCodeBlock"] pre,
[data-testid="stCodeBlock"] code {
background: #000000 !important;
color: #ffffff !important;
}

[data-testid="stCodeBlock"] pre {
border: 1px solid #333333 !important;
border-radius: 8px !important;
padding: 16px !important;
overflow-x: auto !important;
}

/* Keep ordinary text and assistant replies readable */
.stMarkdown,
.stMarkdown p,
.stMarkdown li,
.stChatMessage {
color: #ffffff !important;
}

/* Study/exam text-entry areas */
textarea,
[data-testid="stTextArea"] textarea,
[data-testid="stChatInput"] textarea {
background: #000000 !important;
color: #ffffff !important;
caret-color: #ffffff !important;
}

</style>""",unsafe_allow_html=True)
st.markdown(f'<div class="vishead"><div class="visname">🐧 VISPER / {APP_VERSION}</div><div class="vissub">RHEL 9 · Linux terminal mentor · RHCSA practice</div></div>',unsafe_allow_html=True)

for key,default in {
"study":[],"exam_q":None,"exam_started":None,"exam_topic":None,
"exam_history":[],"exam_count":0
}.items():
    if key not in st.session_state: st.session_state[key]=default

with st.sidebar:
    st.markdown("### `visper@rhel:~`")
    st.caption(APP_VERSION)
    st.success("Gemini key detected") if api_key() else st.warning("Add GEMINI_API_KEY in app Secrets")
    st.caption(f"Model: `{MODEL}`")
    with st.expander("RHCSA topic coverage"):
        for t in TOPICS: st.write("• "+t)
    if st.button("Reset exam session",use_container_width=True):
        for k,v in {"exam_q":None,"exam_started":None,"exam_topic":None,"exam_history":[],"exam_count":0}.items(): st.session_state[k]=v
        st.rerun()
    if st.button("Clear study chat",use_container_width=True):
        st.session_state.study=[]; st.rerun()

study_tab,exam_tab=st.tabs(["01  STUDY & CODE","02  RHCSA EXAM"])
with study_tab:
    st.subheader("Study & Code")
    st.caption("Ask about a command, concept, configuration, or troubleshooting task.")
    for m in st.session_state.study:
        with st.chat_message(m["role"],avatar="🐧" if m["role"]=="assistant" else "👤"): st.markdown(m["content"])
    with st.form("study_form",clear_on_submit=True):
        question=st.text_area("Study request",placeholder="Example: Explain chmod with a RHEL 9 terminal example.",height=95)
        go=st.form_submit_button("Run study request",use_container_width=True)
    if go and question.strip():
        st.session_state.study.append({"role":"user","content":question.strip()})
        context="\n\n".join(f'{m["role"]}: {m["content"]}' for m in st.session_state.study[-8:])
        prompt=("Teach this as a practical lesson. Include plain explanation, syntax, a realistic RHEL 9 command example, "
        "explain each part, expected result, verification, common mistake and memory tip. Clearly label risky changes.\n"+context)
        with st.spinner("Visper is preparing the lesson..."):
            try: answer=ask(prompt)
            except Exception as e: answer=f"Gemini error: {e}\nCheck the API key, model access and app logs."
        st.session_state.study.append({"role":"assistant","content":answer}); st.rerun()

with exam_tab:
    st.subheader("RHCSA Exam Practice")
    st.caption("Original RHCSA-style practice—not official exam questions. Type commands and/or explain your approach.")
    topic=st.selectbox("Topic",["Mixed topics"]+TOPICS)
    if st.button("Start / Next question",type="primary",use_container_width=True):
        chosen=topic if topic!="Mixed topics" else "a mixed RHEL 9 RHCSA topic"
        previous=[x["question"] for x in st.session_state.exam_history[-20:]]
        prompt=(f"Create exactly one practical original RHEL 9 RHCSA-style task about {chosen}. State scenario and task clearly. "
        "Do not provide hints, answer or rubric. Avoid these previous questions: "+repr(previous))
        with st.spinner("Generating question..."):
            try:
                st.session_state.exam_q=ask(prompt); st.session_state.exam_topic=chosen
                st.session_state.exam_started=time.time(); st.session_state.exam_count+=1
            except Exception as e: st.error(f"Could not generate question: {e}")
    if st.session_state.exam_q:
        st.markdown(f"**Question {st.session_state.exam_count}** · `{st.session_state.exam_topic}`")
        st.markdown(st.session_state.exam_q)
        elapsed=int(time.time()-(st.session_state.exam_started or time.time()))
        st.caption(f"Timer running · {elapsed//60:02d}:{elapsed%60:02d}")
        with st.form("answer_form"):
            answer=st.text_area("Your answer / commands",height=150,placeholder="Type your answer here...")
            submit=st.form_submit_button("Submit for marking",use_container_width=True)
        if submit:
            if not answer.strip(): st.warning("Enter an answer first.")
            else:
                seconds=int(time.time()-(st.session_state.exam_started or time.time()))
                prompt=("Mark this answer for RHEL 9 RHCSA practical correctness. Return score /10, verdict, correct points, "
                "missing/incorrect points, ideal command sequence, verification and one improvement tip. Do not credit unsafe commands.\n"
                f"Question:\n{st.session_state.exam_q}\nCandidate answer:\n{answer}\nTime: {seconds} seconds.")
                with st.spinner("Marking..."):
                    try: review=ask(prompt)
                    except Exception as e: review=f"Could not mark: {e}. Check API key/model and app logs."
                st.session_state.exam_history.append({"question":st.session_state.exam_q,"topic":st.session_state.exam_topic,
                    "answer":answer,"seconds":seconds,"review":review})
                st.session_state.exam_q=None; st.session_state.exam_started=None
                st.markdown("### Result")
                st.caption(f"Time taken: {seconds//60:02d}:{seconds%60:02d}")
                st.markdown(review)
    if st.session_state.exam_history:
        st.divider(); st.markdown("#### Session review")
        total=sum(x["seconds"] for x in st.session_state.exam_history)
        st.write(f"Submitted: **{len(st.session_state.exam_history)}** · Total time: **{total//60:02d}:{total%60:02d}**")
        for i,x in enumerate(reversed(st.session_state.exam_history),1):
            with st.expander(f"Attempt {len(st.session_state.exam_history)-i+1} · {x['topic']} · {x['seconds']} sec"):
                st.markdown("**Question**"); st.markdown(x["question"])
                st.markdown("**Your answer**"); st.markdown(x["answer"])
                st.markdown("**Review**"); st.markdown(x["review"])
st.divider()
st.caption("Visper v3.0 · Study and practice tool; not an official Red Hat exam platform.")
