# AlphaEdge V2 — Prototype Scaffold (No Document Uploads)

This folder is a **ground-up scaffold** that matches the new UI direction:
- **Two screens**: login/registration + 8-tile dashboard
- **Ticker-first** workflow: tiles remain blank until search; then show loading spinners
- **Independent tile loading**: each tile calls its own API endpoint
- **Bottom news ticker** (stubbed)
- **Download report** button (returns a placeholder PDF)

## Run locally

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # (Windows: .venv\Scripts\activate)
pip install -r requirements.txt
python app.py
```

Then open:
- http://127.0.0.1:5000/register
- http://127.0.0.1:5000/dashboard

## What’s stubbed (on purpose)

- Real market/fundamental data connectors
- Real DCF engine wiring
- Retrieval + chatbot
- Real news integration

The goal of this scaffold is to **validate the new data flow**: ticker → analysis_id → tile endpoints → report download.

## Optional: enable SEC-based headlines + company context

This scaffold now includes a **fail-soft** SEC connector that:
- maps ticker → CIK
- pulls recent SEC filings and uses them as a “high-signal” headline strip
- pulls basic context like company legal name / SIC description

To be polite to the SEC endpoints, set a real user agent:

```bash
export SEC_USER_AGENT="AlphaEdgeV2/0.1 (contact: you@domain.com)"
```
