# 🐧 Visper v4: RHEL / RHCSA Terminal Mentor

A Streamlit app that teaches Linux the terminal-first way and gives you RHCSA-style
practice, powered by Google Gemini. It never runs commands for you: practise on a
lab VM (take a snapshot first).

## Features

| Tab | What it does |
|---|---|
| **01 Study & Code** | Streaming chat tutor. Pick a lesson style (full lesson, cheat sheet, hands-on lab, troubleshooting, beginner), or press *Teach me* on any of 18 RHCSA topics. Download the chat as Markdown. |
| **02 RHCSA Exam** | Original practical tasks by topic and difficulty. Free practice or a 3/5/8-task mock exam. Optional hint, per-task timer, and **structured marking**: score /10, pass/partial/fail, what you got right, what was missing, an ideal command sequence, verification and a tip. Session summary at the end. |
| **03 Quick Drill** | 5/10/15 multiple-choice command and concept questions, checked instantly, with explanations. |
| **04 Progress** | Combined exam and drill results by topic (weakest first), focus suggestions, and backup/restore as a JSON file. |

Also: automatic retry with backoff, automatic fallback to a backup model when Google is busy (503 / rate limit), RHEL 9 or 10 selector, optional password gate.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

mkdir -p .streamlit
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
# edit .streamlit/secrets.toml and paste your Gemini API key

streamlit run app.py
```

Get a free API key at <https://aistudio.google.com>. You can also paste the key into the sidebar.

## Put it on GitHub

```bash
git init
git add .
git commit -m "Visper v4"
git branch -M main
git remote add origin https://github.com/<your-username>/<repo-name>.git
git push -u origin main
```

Run `git status` before committing and confirm `.streamlit/secrets.toml` is **not** listed
(`.gitignore` already excludes it).

## Deploy free on Streamlit Community Cloud

1. Push the repo to GitHub.
2. Go to <https://share.streamlit.io>, click **New app**, choose the repo, branch `main`, main file `app.py`.
3. Under **Advanced settings → Secrets** paste:
   ```toml
   GEMINI_API_KEY = "your-key"
   APP_PASSWORD = "choose-a-password"   # recommended
   ```

## Things to know

- **Protect your API quota.** On a public link anyone can use your key. Set `APP_PASSWORD` or keep the app private.
- **Progress is per browser session.** Streamlit Cloud has no database, so a refresh clears it. Use *Progress → Download backup*.
- **Models.** Defaults are `gemini-2.5-flash` with `gemini-2.5-flash-lite` as backup. Change them in the sidebar or via `GEMINI_MODEL` / `GEMINI_FALLBACK_MODEL`.
- **AI can be wrong.** Verify commands with `man` pages and Red Hat's official documentation, and check the official RHCSA exam objectives for your RHEL version.
- This is an independent study tool, not an official Red Hat product.

## Project layout

```
app.py                  Streamlit UI (4 tabs)
visper_core.py          Prompts, Gemini calls (retry, fallback, streaming), parsing, stats
test_core.py            Unit tests:  python -m unittest test_core
requirements.txt
.streamlit/config.toml  Dark terminal theme
.streamlit/secrets.toml.example
```
