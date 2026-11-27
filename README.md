# InvestRight

Evidence-backed financial risk profiling and investment decision support, built as a FastAPI + React app.

Most risk questionnaires only ask how brave you feel. InvestRight also asks what your finances can actually absorb, caps the recommendation when the two disagree, and shows its working. An AI advisor ("Fin") explains the results in plain language, but every number it quotes comes from deterministic code, not from the model.

Live demo: <https://investright-tawny.vercel.app> · Research paper: *AI-Assisted Financial Risk Profiling and Personalized Investment Decision Support* (artifacts in [`results_package/`](results_package/RESEARCH_RESULTS.md)).

> InvestRight is decision support, not licensed financial advice. Returns are never guaranteed. Check fees, taxes and scheme details with the provider before investing.

![Overview screen](docs/screenshots/overview.png)

*Screenshots use made-up demo data.*

## What it does

- **Separates willingness from capacity.** A short questionnaire scores risk willingness. A capacity score (emergency-fund months, monthly surplus, planned contributions) measures what you can absorb. If willingness is higher than capacity, the recommendation is capped and the overview shows both results and why.
- **Live recalculation.** Edit income, expenses, savings or horizon on the Profile screen and the capacity, guardrail and recommended category update as you type. Nothing is saved until you press Save.
- **A streaming advisor.** Ask Fin answers word by word over server-sent events, shows which calculation it is running, lists the sources behind each answer, and lets you stop or retry. It calls tools for every figure; it cannot do arithmetic of its own.
- **Retrieval-grounded memory.** Your saved profile is the authority. A small lexical ranking over past conversations is added as supporting context only. Three retrieval modes (none, full history, lexical RAG) are compared in the research artifacts.
- **Payslip and statement extraction with an evidence ledger.** PDFs are read from their text layer, images and scans go through a vision model with Tesseract as a fallback. Extracted values are stored with the filename, confidence and time, and nothing changes your profile until you confirm it.
- **The rest of a small money app.** Portfolio tracker, a SIP goal planner, Tamil / Malayalam / Kannada / English chat with voice input, a feedback survey, and an admin-only evaluation view that exports tables for the paper.

![Profile editor recalculating as the expenses figure changes](docs/screenshots/profile-live-preview.png)

<p>
  <img src="docs/screenshots/evidence-ledger.png" alt="Evidence ledger with confirmed and pending values" width="62%">
  <img src="docs/screenshots/mobile-overview.png" alt="Overview on a phone" width="26%">
</p>

## Architecture

![InvestRight architecture: React client, FastAPI service, calculation engine, AI advisor with retrieval, document pipeline with evidence ledger, SQL database and external services](docs/architecture.svg)

The one rule that shapes the design: the language model decides *which* deterministic tool to call and explains the result, and that is all. The calculation engine (`analytics.py`, `risk.py`, `capacity.py`, `recommendation.py`, combined in `snapshot.py`) is plain Python with unit tests. The dashboard, the what-if preview and the advisor's tools all use it, so they cannot disagree.

How one advisor question flows:

```mermaid
sequenceDiagram
    participant UI as React (Ask Fin)
    participant API as FastAPI /api/agent/stream
    participant R as retrieval.py
    participant LLM as Groq model
    participant E as Calculation engine
    participant DB as Database

    UI->>API: POST message + tone (bearer token)
    API->>R: profile facts + top-4 past turns
    R->>DB: read profile, risk, conversations
    API-->>UI: event: sources
    API->>LLM: context + question, stream=true
    LLM-->>API: tool call (e.g. financial_analysis)
    API-->>UI: event: tool_start
    API->>E: run the real function
    API-->>UI: event: tool_result
    API->>LLM: tool result
    LLM-->>API: answer tokens
    API-->>UI: event: delta (repeated)
    API->>DB: save the turn
    API-->>UI: event: done (final text, latency, tokens)
```

## Running it locally

You need Python 3.10 or newer and Node 18 or newer. Tesseract is optional (`brew install tesseract`); it is only the fallback for scanned images. A Groq key is optional too: everything works without one except live advisor answers, image OCR and the benchmark.

**Backend**

```bash
cd investright_app/backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # set JWT_SECRET, and GROQ_API_KEY if you have one
uvicorn app.main:app --reload --port 8000
```

The API is at <http://localhost:8000> and the interactive docs at <http://localhost:8000/docs>.

**Frontend**, in a second terminal:

```bash
cd investright_app/frontend
npm install
cp .env.example .env
npm run dev
```

Open <http://localhost:5173>.

### Configuration

| Variable | What it does | Default |
| --- | --- | --- |
| `DATABASE_URL` | SQLAlchemy URL (SQLite or PostgreSQL) | `sqlite:///./investright.db` |
| `JWT_SECRET` | Signs login tokens. Change it. | placeholder |
| `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES` | Token settings | `HS256`, `10080` |
| `GROQ_API_KEY`, `GROQ_MODEL` | Enables the live advisor and image OCR | empty, `openai/gpt-oss-120b` |
| `GOOGLE_CLIENT_ID` | Enables Google sign-in (set `VITE_GOOGLE_CLIENT_ID` on the frontend too) | empty |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Creates the admin account that can open Evaluation and read feedback. Nothing is created if either is empty. | empty |
| `CORS_ORIGINS` | Comma-separated allowed origins | `http://localhost:5173` |
| `VITE_API_URL` (frontend) | Where the API lives | `http://localhost:8000` |

`.env` files are git-ignored.

## Tests

```bash
# backend: calculation engine, guardrails, retrieval, streaming, auth and admin rules
cd investright_app/backend && python -m pytest tests -q

# frontend: SSE reader, advisor message reducer, goal maths, lint and a production build
cd investright_app/frontend && npm test && npm run lint && npm run build
```

The backend suite runs against a throwaway SQLite file. The streaming tests replay scripted model output, so they need no network or API key; the handful of live-model tests skip themselves when `GROQ_API_KEY` is not set. GitHub Actions runs all of this on every push.

## Deploying

The frontend is a static Vite build (`npm run build`, output in `dist/`) and is deployed on Vercel. The backend is an ordinary ASGI app, so any host that can run `uvicorn app.main:app` works. Set the environment variables above, use PostgreSQL via `DATABASE_URL` for anything beyond a demo, and add the frontend's origin to `CORS_ORIGINS`. If a proxy sits in front of the API, make sure it does not buffer `text/event-stream`; the stream endpoint already sends `X-Accel-Buffering: no`.

## API

All routes except `/api/auth/signup`, `/login`, `/google` and `/api/health` need a bearer token. Evaluation and the feedback list also need the admin account.

| Area | Routes |
| --- | --- |
| Auth | `POST /api/auth/signup`, `/login`, `/google` · `GET/PATCH/DELETE /api/auth/me` |
| Profile | `GET/POST/PATCH /api/profile` · `POST /api/profile/extract-media` |
| Evidence | `GET /api/profile/evidence` · `POST /api/profile/evidence/{id}/confirm` |
| Risk | `POST /api/risk-assessment` · `GET /api/risk-assessment/latest` |
| Dashboard | `GET /api/dashboard` · `POST /api/dashboard/preview` |
| Portfolio | `GET/POST /api/portfolio` · `DELETE /api/portfolio/{id}` |
| Advisor | `GET /api/agent/conversations` · `POST /api/agent/query` · `POST /api/agent/stream` |
| Feedback | `POST /api/feedback` · `GET /api/feedback`, `/summary` (admin) |
| Evaluation (admin) | `GET /api/evaluation/benchmark-5-users`, `/paper-latex`, `/export-zip` · `POST /api/evaluation/re-evaluate` |

## How the recommendation is computed

1. **Willingness** is the questionnaire score, banded Conservative, Moderate or Aggressive with cut points calibrated on a reference population (`risk_bands.json`).
2. **Capacity** is 0 to 100: up to 45 points for emergency-fund months (six counts as full), 35 for the share of income left after expenses (half of income counts as full) and 20 for planned contributions (a quarter of income counts as full). Under 40 is Limited, under 70 is Resilient, otherwise Strong.
3. **Guardrail:** Limited caps anything above Conservative at Conservative, and Resilient caps Aggressive at Moderate.
4. **Category** comes from a fixed table of guarded risk level and horizon (under five years is short).

## Repository layout

```text
investright/
├── docs/                      architecture diagram and screenshots
├── investright_app/
│   ├── backend/
│   │   ├── app/               FastAPI app: routers/, engine, advisor, retrieval, extraction
│   │   ├── scripts/           calibration, retrieval and benchmark experiments
│   │   └── tests/
│   └── frontend/
│       └── src/               screens/, components/, lib/ (SSE, formatting, maths), api/
├── results_package/           figures, tables and raw data for the paper
└── .github/workflows/ci.yml
```

## Research artifacts

- [`results_package/RESEARCH_RESULTS.md`](results_package/RESEARCH_RESULTS.md) is the main report: Table IV/V reproduction, risk-distribution figures, retrieval experiment, calibration parameters and suggested next steps.
- [`investright_app/RESULTS.md`](investright_app/RESULTS.md) holds the retrieval comparison (`no_memory`, `full_history`, `lexical_rag`).
- Everything is reproducible: scripts in `investright_app/backend/scripts/` run against the real backend code and need no API key or network.

```bash
cd investright_app/backend
python -m scripts.calibrate_risk_thresholds
```

## Known limits

- The risk-band cut points are calibrated on a synthetic reference population, and the capacity weights are a reasoned heuristic, not fitted to real users. Do not treat either as validated for regulated use.
- The platform list is a small curated placeholder, not live data. Fund names come from a live search of listed schemes.
- Uploaded documents are not retained, but the extracted text is. Add malware scanning, encryption and consent flows before collecting real financial documents.
- Replace `create_all` with migrations (Alembic) before changing the schema in production.
