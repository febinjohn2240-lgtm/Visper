# Visper v2.0

Phone-friendly Streamlit chat interface for Visper, a RHEL/Linux learning assistant.

## Run locally
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export GEMINI_API_KEY="your-key"
streamlit run app.py
```
Open the local URL Streamlit prints.

## Deploy
Push these files to GitHub and deploy the repository on Streamlit Community Cloud with `app.py` as the main file.
In the app's Secrets settings, add:
```toml
GEMINI_API_KEY = "your-key"
```
Never commit your API key. Without a key, the interface runs in demo mode.
