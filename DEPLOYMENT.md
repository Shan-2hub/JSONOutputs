# Deployment

This repository can be run as a Streamlit web application or as the five
assessment CLI tasks documented in README.md.

## Local web run

```bash
python -m pip install -r requirements-web.txt
streamlit run web_app.py
```

Open the local URL printed by Streamlit.

## Render

Create a **Web Service** from this repository's `main` branch.

- Runtime: Python
- Plan: Free
- Region: Frankfurt
- Build command: `pip install -r requirements-web.txt`
- Start command: `streamlit run web_app.py --server.address 0.0.0.0 --server.port $PORT --server.headless true`
- Health check path: `/_stcore/health`

Live model extraction requires `OPENAI_API_KEY`; add it in the Render service's
Environment page. Optionally add `OPENAI_MODEL` (defaults to `gpt-4o-mini`).
Do not commit credentials. Local schema validation and fuzz testing do not
require an API key.

Render Free services can sleep when idle and their local filesystem is
ephemeral. Trace files written at runtime are therefore best treated as
temporary; committed traces in the repository are the preserved assessment
evidence.
