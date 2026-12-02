from __future__ import annotations

import json
import os
import random
import time

import streamlit as st
from google import genai
from google.genai import types
from pypdf import PdfReader

APP_TITLE = "My PSC"
APP_VERSION = "v1.0"
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

EXAM_TYPES = [
    "Normal PSC — Prelims",
    "Normal PSC — Mains",
    "Assistant PSC — Prelims",
    "Assistant PSC — Mains",
]

SUBJECTS = [
    "Random",
    "Current Affairs",
    "History",
    "Geography",
    "Malayalam",
    "English",
    "Computer",
]

SYSTEM_PROMPT = """
You are My PSC, a Kerala PSC exam preparation mentor.

IMPORTANT:
- All questions, options, answers, explanations, and learning content must be in Malayalam.
- The app interface is in English.
- Create exactly four options: A, B, C, D.
- Provide exactly one correct answer.
- Keep explanations concise, accurate, and useful for revision.
- Match the selected PSC exam category and subject.
- Do not claim generated questions are official previous-year questions.
- Only treat a user-provided paper as a previous-year source.
- Do not claim future questions are guaranteed. Predictions are only syllabus- and pattern-based guidance.
- If a syllabus is supplied, base questions on its content.
- Return valid JSON only when JSON is requested.
"""

def get_secret(name: str) -> str | None:
    try:
        value = st.secrets.get(name)
    except Exception:
        value = None
    return value or os.getenv(name)


def call_gemini(prompt: str, system: str = SYSTEM_PROMPT) -> str:
    key = get_secret("GEMINI_API_KEY")
    if not key:
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Add it in Streamlit Settings → Secrets."
        )

    client = genai.Client(api_key=key)
    result = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system,
            temperature=0.5,
        ),
    )

    answer = getattr(result, "text", None)
    if not answer:
        raise RuntimeError("Gemini returned an empty response.")
    return answer


def extract_json(text: str) -> dict:
    """Parse JSON even if the model wraps it in markdown fences."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1]
        cleaned = cleaned.rsplit("```", 1)[0].strip()
    return json.loads(cleaned)


def extract_pdf_text(uploaded_file) -> str:
    reader = PdfReader(uploaded_file)
    pages = []
    for page in reader.pages:
        pages.append(page.extract_text() or "")
    return "\n".join(pages).strip()


def build_question_prompt(exam_type: str, subject: str, syllabus: str = "") -> str:
    selected_subject = (
        random.choice(SUBJECTS[1:]) if subject == "Random" else subject
    )

    syllabus_context = ""
    if syllabus.strip():
        syllabus_context = (
            "\nUse the following user-provided syllabus as the main source. "
            "Stay within its topics:\n"
            + syllabus[:16000]
        )

    return f"""
Create ONE original Kerala PSC multiple-choice practice question.

Exam category: {exam_type}
Selected subject: {selected_subject}

Write the question, options, correct answer, and explanation in Malayalam.
Use exactly four options named A, B, C, and D.
The answer must be one letter only: A, B, C, or D.
Do not reveal the answer before the user submits their choice.

Also create 3 short related practice questions based on the same concept.
For each related question, include its correct answer.

Return valid JSON only, using this structure:
{{
  "subject": "{selected_subject}",
  "question": "...",
  "options": {{
    "A": "...",
    "B": "...",
    "C": "...",
    "D": "..."
  }},
  "answer": "A",
  "explanation": "...",
  "related": [
    {{"question": "...", "answer": "..."}}
  ]
}}
{syllabus_context}
"""


def get_question(exam_type: str, subject: str, syllabus: str = "") -> dict:
    prompt = build_question_prompt(exam_type, subject, syllabus)
    response = call_gemini(prompt)
    data = extract_json(response)

    required = ["question", "options", "answer", "explanation"]
    if not all(key in data for key in required):
        raise ValueError("Gemini returned an incomplete question.")
    if not all(key in data["options"] for key in ["A", "B", "C", "D"]):
        raise ValueError("The question does not contain four options.")
    if data["answer"] not in ["A", "B", "C", "D"]:
        raise ValueError("The answer key is invalid.")

    return data


def analyze_previous_paper(paper_text: str, syllabus: str = "") -> str:
    prompt = f"""
Analyze the user-provided Kerala PSC previous-year paper.

Tasks:
1. Summarize the subjects and question patterns found in the paper.
2. Identify topics that appear repeatedly in the supplied paper.
3. Suggest syllabus-based areas worth revising.
4. Create 5 new practice MCQs in Malayalam with A-D options, answers, and brief explanations.
5. Clearly label generated questions as NEW PRACTICE QUESTIONS.
6. Do not claim that any question is certain to appear in a future exam.
7. Do not invent previous-year questions or claim unsupported frequency statistics.

User-provided paper:
{paper_text[:18000]}

Syllabus, if supplied:
{syllabus[:10000]}
"""
    return call_gemini(prompt)


st.set_page_config(
    page_title=f"{APP_TITLE} | PSC Practice",
    page_icon="📘",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
<style>
.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"] {
    background:#101318 !important;
    color:#F2F4F8 !important;
}
[data-testid="stHeader"] {background:transparent;}
.block-container {max-width:1000px;padding-top:1.1rem;}
.visper-head {
    border:1px solid #343944;
    background:linear-gradient(135deg,#151a23,#202735);
    border-radius:14px;
    padding:16px 20px;
    margin-bottom:18px;
}
.visper-title {color:#d8e7ff;font-size:1.6rem;font-weight:750;}
.visper-sub {color:#b8c3d4;font-size:.95rem;}
.stMarkdown,.stMarkdown p,.stMarkdown li,
[data-testid="stChatMessage"] p {color:#F2F4F8 !important;}
textarea,input,[data-testid="stChatInput"] textarea {
    background:#151a23 !important;color:#fff !important;
    border:1px solid #515b6b !important;
}
.stButton button,.stFormSubmitButton button {
    min-height:44px;border-radius:10px;
}
[data-testid="stTabs"] button {color:#fff !important;}
div[data-testid="stAlert"] {border-radius:12px;}

/* Light, readable form controls */
.stTextInput input,
.stTextArea textarea,
.stSelectbox div[data-baseweb="select"],
.stNumberInput input {
    background-color: #FFFFFF !important;
    color: #202124 !important;
    border: 1px solid #C9CDD4 !important;
}

/* Dropdown options */
div[role="listbox"],
div[role="option"] {
    background-color: #FFFFFF !important;
    color: #202124 !important;
}

/* Labels and general text */
.stMarkdown,
.stText,
label {
    color: #202124;
}
</style>
""",
    unsafe_allow_html=True,
)

st.markdown(
    f"""
<div class="visper-head">
  <div class="visper-title">📘 {APP_TITLE} / {APP_VERSION}</div>
  <div class="visper-sub">Kerala PSC · Malayalam practice · Gemini-powered</div>
</div>
""",
    unsafe_allow_html=True,
)

for key, default in {
    "current_question": None,
    "question_started": None,
    "attempt_history": [],
    "question_number": 0,
    "feedback": None,
    "syllabus_text": "",
}.items():
    if key not in st.session_state:
        st.session_state[key] = default


with st.sidebar:
    st.markdown("### My PSC")
    st.caption(APP_VERSION)
    st.caption(f"Gemini model: `{GEMINI_MODEL}`")

    with st.expander("Exam categories"):
        for exam in EXAM_TYPES:
            st.write("• " + exam)

    if st.button("Reset current practice", use_container_width=True):
        st.session_state.current_question = None
        st.session_state.question_started = None
        st.session_state.feedback = None
        st.rerun()

    if st.button("Clear score history", use_container_width=True):
        st.session_state.attempt_history = []
        st.rerun()


practice_tab, paper_tab, progress_tab = st.tabs(
    ["01  PSC PRACTICE", "02  PAPER & SYLLABUS", "03  SCORE & PROGRESS"]
)


with practice_tab:
    st.subheader("PSC Practice")
    st.caption("Choose an exam category and subject, then generate a question.")

    exam_type = st.selectbox("Exam category", EXAM_TYPES)
    subject = st.selectbox("Subject", SUBJECTS)

    col1, col2 = st.columns([1, 1])
    with col1:
        if st.button("Generate question", type="primary", use_container_width=True):
            try:
                with st.spinner("Gemini is preparing a question..."):
                    question_data = get_question(
                        exam_type,
                        subject,
                        st.session_state.syllabus_text,
                    )
                st.session_state.current_question = question_data
                st.session_state.question_started = time.time()
                st.session_state.question_number += 1
                st.session_state.feedback = None
                st.rerun()
            except Exception as exc:
                st.error(f"Could not generate a question: {exc}")

    with col2:
        if st.button("Next random question", use_container_width=True):
            try:
                with st.spinner("Preparing a random question..."):
                    question_data = get_question(
                        exam_type,
                        "Random",
                        st.session_state.syllabus_text,
                    )
                st.session_state.current_question = question_data
                st.session_state.question_started = time.time()
                st.session_state.question_number += 1
                st.session_state.feedback = None
                st.rerun()
            except Exception as exc:
                st.error(f"Could not generate a question: {exc}")

    question_data = st.session_state.current_question

    if question_data:
        st.divider()
        st.markdown(
            f"**Question {st.session_state.question_number}**"
            f" · `{question_data.get('subject', subject)}`"
        )
        st.markdown(f"### {question_data['question']}")

        options = question_data["options"]
        selected = st.radio(
            "Select your answer",
            ["A", "B", "C", "D"],
            format_func=lambda key: f"{key}. {options[key]}",
            key=f"answer_{st.session_state.question_number}",
        )

        elapsed = int(time.time() - (st.session_state.question_started or time.time()))
        st.caption(f"Timer running · {elapsed // 60:02d}:{elapsed % 60:02d}")

        if st.button("Check answer", type="primary", use_container_width=True):
            seconds = int(
                time.time() - (st.session_state.question_started or time.time())
            )
            correct_answer = question_data["answer"]
            is_correct = selected == correct_answer

            st.session_state.feedback = {
                "selected": selected,
                "correct": correct_answer,
                "seconds": seconds,
                "is_correct": is_correct,
            }

            st.session_state.attempt_history.append(
                {
                    "exam": exam_type,
                    "subject": question_data.get("subject", subject),
                    "correct": is_correct,
                    "seconds": seconds,
                }
            )
            st.rerun()

        feedback = st.session_state.feedback
        if feedback:
            if feedback["is_correct"]:
                st.success(
                    f"Correct! Answer: {feedback['correct']} · "
                    f"Time: {feedback['seconds']} seconds"
                )
            else:
                st.error(
                    f"Incorrect. Correct answer: {feedback['correct']} · "
                    f"Time: {feedback['seconds']} seconds"
                )

            st.markdown("**Explanation**")
            st.info(question_data.get("explanation", ""))

            related = question_data.get("related", [])
            if related:
                with st.expander("Related practice questions"):
                    for index, item in enumerate(related, 1):
                        st.markdown(f"**{index}.** {item.get('question', '')}")
                        st.markdown(f"**Answer:** {item.get('answer', '')}")

            if st.button("Continue to next question", use_container_width=True):
                st.session_state.current_question = None
                st.session_state.question_started = None
                st.session_state.feedback = None
                st.rerun()


with paper_tab:
    st.subheader("Previous-year Paper & Syllabus")
    st.caption(
        "Upload a syllabus PDF to guide question generation, or upload a previous-year "
        "paper for pattern analysis."
    )

    syllabus_file = st.file_uploader(
        "Add syllabus PDF",
        type=["pdf"],
        key="syllabus_upload",
    )

    if syllabus_file:
        try:
            syllabus_text = extract_pdf_text(syllabus_file)
            if syllabus_text:
                st.session_state.syllabus_text = syllabus_text
                st.success("Syllabus text extracted and saved for this session.")
                with st.expander("View extracted syllabus text"):
                    st.text(syllabus_text[:10000])
            else:
                st.warning(
                    "No selectable text was found. This may be a scanned PDF; "
                    "OCR may be needed."
                )
        except Exception as exc:
            st.error(f"Could not read syllabus PDF: {exc}")

    if st.button("Remove syllabus from this session"):
        st.session_state.syllabus_text = ""
        st.rerun()

    st.divider()

    paper_file = st.file_uploader(
        "Add previous-year paper (PDF)",
        type=["pdf"],
        key="previous_paper_upload",
    )

    if paper_file and st.button(
        "Analyze paper and suggest practice",
        type="primary",
        use_container_width=True,
    ):
        try:
            paper_text = extract_pdf_text(paper_file)
            if not paper_text:
                st.warning(
                    "No selectable text was found in the paper. "
                    "Scanned PDFs may need OCR before analysis."
                )
            else:
                with st.spinner("Gemini is analyzing the supplied paper..."):
                    analysis = analyze_previous_paper(
                        paper_text,
                        st.session_state.syllabus_text,
                    )
                st.markdown("### Paper analysis")
                st.markdown(analysis)
        except Exception as exc:
            st.error(f"Could not analyze the paper: {exc}")

    st.caption(
        "Future-question suggestions are not guaranteed predictions. "
        "Use them as revision guidance alongside the official syllabus."
    )


with progress_tab:
    st.subheader("Score & Progress")

    history = st.session_state.attempt_history

    if not history:
        st.info("Answer some questions to see your progress.")
    else:
        total = len(history)
        correct = sum(item["correct"] for item in history)
        accuracy = round((correct / total) * 100)

        metric1, metric2, metric3 = st.columns(3)
        metric1.metric("Questions answered", total)
        metric2.metric("Correct answers", f"{correct}/{total}")
        metric3.metric("Accuracy", f"{accuracy}%")

        average_time = round(
            sum(item["seconds"] for item in history) / total, 1
        )
        st.metric("Average answer time", f"{average_time} seconds")

        st.markdown("### Subject-wise score")
        subjects_attempted = sorted(set(item["subject"] for item in history))

        for current_subject in subjects_attempted:
            subject_rows = [
                item for item in history if item["subject"] == current_subject
            ]
            subject_correct = sum(item["correct"] for item in subject_rows)
            st.write(
                f"**{current_subject}:** "
                f"{subject_correct}/{len(subject_rows)} correct"
            )

        st.markdown("### Recent attempts")
        for index, item in enumerate(reversed(history), 1):
            result = "Correct" if item["correct"] else "Incorrect"
            st.write(
                f"{index}. {item['exam']} · {item['subject']} · "
                f"{result} · {item['seconds']} sec"
            )


st.divider()
st.caption(
    "My PSC · Gemini-powered study and practice tool. "
    "Generated questions are for practice and are not official PSC questions."
)
