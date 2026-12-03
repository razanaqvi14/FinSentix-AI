# FinSentix AI

FinSentix AI is sentence-level sentiment analysis for earnings call transcripts. Upload a
transcript (.docx) and every sentence is tagged with its speaker and role,
scored for sentiment with [FinBERT](https://huggingface.co/ProsusAI/finbert),
classified by emotion, and checked for the organisations, figures and dates it
mentions. The results show up as a dashboard and can be exported as CSV.

## How it fits together

```
browser ──► Next.js (frontend/) ──/api/*──► FastAPI (backend/) ──► PostgreSQL
                                                │
                                                └─ background worker: FinBERT,
                                                   DistilRoBERTa emotions, spaCy
```

The two transformer models run as int8 ONNX files on onnxruntime rather than
PyTorch. That cuts the API's memory from about 1.4 GB to under 512 MB, so it
fits on Render's free plan, with results that match the original models on
almost every sentence (see [docs/deployment.md](docs/deployment.md)).

- **frontend/**: Next.js 16 app. It serves the UI and forwards `/api/*` to
  the backend, so the browser only ever talks to one origin.
- **backend/**: FastAPI. Parses uploads, stores transcripts and sentences,
  and runs the models on a single background worker thread. Progress is
  written to the database, and the frontend polls it.
- **PostgreSQL** in Docker locally and on Neon in production. Local development without Docker
  uses SQLite.

## Repository layout

```
backend/
  app/
    api/transcripts.py    HTTP routes
    nlp/parsing.py        .docx → speaker-attributed sentences
    nlp/cleaning.py       filler-word removal used to drop trivial sentences
    nlp/inference.py      sentiment, emotion and entity models (onnxruntime)
    services/analysis.py  background analysis worker
    models.py, schemas.py database tables and API shapes
    sample/               the Apple Q1 2025 transcript used by "try the sample"
  scripts/export_models.py  Hugging Face models → int8 ONNX (runs at image build)
  tests/
  Dockerfile
frontend/
  src/app/                pages and the /api proxy route
  src/components/         UI, charts and tables
  src/lib/                API client, formatting, aggregations
  Dockerfile
research/                 original notebooks, data, Power BI report, screenshots
docs/deployment.md        free deployment: Render + Neon
docker-compose.yml        full stack locally
render.yaml               Render Blueprint (API and website)
.github/workflows/ci.yml  tests, lint, build and Docker checks
```

## Running it

### With Docker (closest to production)

```bash
docker compose up --build
```

Then open http://localhost:3000. The first build takes a while because the
backend image downloads the models and converts them to ONNX. Later builds
reuse that layer.

### Without Docker

You need Python 3.12 and Node 20.9+.

Backend:

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows; use `source .venv/bin/activate` elsewhere
pip install -r requirements-dev.txt
pip install -r requirements-export.txt     # once, only for the next line
python scripts/export_models.py models     # writes backend/models/
uvicorn app.main:app --reload --port 8000
```

This uses SQLite (`backend/local.db`). To use Postgres instead, copy
`.env.example` to `.env` and set `DATABASE_URL`.

Frontend, in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. The frontend expects the API at
`http://localhost:8000`; set `API_URL` to point somewhere else.

## Tests and checks

```bash
cd backend && python -m pytest          # API and parsing tests, uses a fake model
RUN_MODEL_TESTS=1 python -m pytest      # also runs the real models (needs backend/models)

cd frontend && npm run lint && npm run typecheck && npm run build
```

CI runs all of these on every push and pull request, then builds both Docker
images.

## Configuration

| Variable | Service | Default | Notes |
|---|---|---|---|
| `DATABASE_URL` | backend | `sqlite:///./local.db` | `postgres://` URLs are accepted as-is |
| `MAX_UPLOAD_MB` | backend | `10` | |
| `PRELOAD_MODELS` | backend | `true` | Loads models at startup instead of on the first analysis |
| `MODELS_DIR` | backend | `backend/models` | Where the ONNX models are; the image sets `/opt/models/onnx` |
| `INFERENCE_THREADS` | backend | `1` | CPU threads per model; 1 suits Render's free plan |
| `CORS_ORIGINS` | backend | `["http://localhost:3000"]` | Only needed if a browser calls the API directly |
| `API_KEY` | both | unset | Shared secret; when set, the API only accepts requests carrying it |
| `API_URL` | frontend | `http://localhost:8000` | Read at request time, so one image works everywhere |

## API

Interactive docs are at `http://localhost:8000/docs` when the backend runs.

| Method | Path | |
|---|---|---|
| `GET` | `/api/transcripts` | History, newest first |
| `POST` | `/api/transcripts` | Upload a .docx (`multipart/form-data`, field `file`) |
| `POST` | `/api/transcripts/sample` | Analyse the bundled Apple transcript, or return the existing analysis of it |
| `GET` | `/api/transcripts/{id}` | Status, progress and summary counts |
| `GET` | `/api/transcripts/{id}/statements` | Every sentence with its scores |
| `GET` | `/api/transcripts/{id}/export.csv` | CSV with the same columns the old Power BI report used |
| `POST` | `/api/transcripts/{id}/retry` | Re-run a failed analysis |
| `DELETE` | `/api/transcripts/{id}` | |
| `GET` | `/api/sample.docx` | Download the sample transcript |
| `GET` | `/api/health` | |

## Transcript format

The parser expects the layout used by Seeking Alpha and similar sites:

```
Company Participants
Tim Cook - Chief Executive Officer

Conference Call Participants
Erik Woodring - Morgan Stanley

Tim Cook
Thank you. Good afternoon, everyone…
```

Participants can share one paragraph (line breaks) or sit one per paragraph.
Each speaker's name must be on its own line before what they said. Files that
don't match get a clear error instead of a crash.

## Deployment

Everything runs on free tiers with no card: the API and the website as two
free Render web services, and the database on Neon. Every push to `master`
runs CI, and when it passes Render redeploys both services.
[docs/deployment.md](docs/deployment.md) has the step-by-step setup.
