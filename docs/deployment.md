# Deploying FinSentix AI for free

| Part | Where it runs | Free tier |
|---|---|---|
| Website (Next.js) | Render web service `finsentix-web` | 512 MB, 0.1 CPU; sleeps after 15 minutes without visitors |
| API + models (FastAPI) | Render web service `finsentix-api` | Same |
| Database | Neon Postgres | 0.5 GB storage, never expires |

No card is needed anywhere.

```
browser ──► finsentix-web ──/api/* + X-API-Key──► finsentix-api ──► Neon
```

The API's address is public, so it only accepts requests that carry the
shared `API_KEY`. Render generates the key and gives it to both services.
The website adds it on the server, so browsers never see it.

## How the models fit in 512 MB

The original PyTorch models need about 1.4 GB of memory. The Docker build
converts FinBERT and the emotion model to ONNX with int8 weights
(`backend/scripts/export_models.py`). It keeps the feed-forward output layers
at full precision, because those are the ones int8 hurts. The API runs them
on onnxruntime without PyTorch and loads one model at a time during an
analysis. Entity extraction uses spaCy's small English model.

Measured on the bundled Apple transcript (336 sentences), against the
original PyTorch models:

| | Original | Free-tier build |
|---|---|---|
| Peak memory | 1,425 MB | ~400 MB |
| Sentiment labels (positive / neutral / negative) | 129 / 192 / 15 | 127 / 193 / 16 |
| Same sentiment label | — | 98.5% of sentences |
| Same emotion label | — | 97.9% of sentences |
| Sentiment score difference | — | 0.02 on average |
| Docker image | 4.3 GB | 1.7 GB |

Focus areas come from spaCy's small model instead of the medium one, so a
few entities are missed (for example some "iPhone" mentions). 80% of
sentences get exactly the same list.

## One-time setup

### 1. Database on Neon

1. Sign up at https://neon.tech and create a project named `finsentix`.
   Pick the region **AWS Europe Central 1 (Frankfurt)**, next to the Render
   services. A project in another region also works, just with slower
   database calls.
2. Click **Connect**, turn **Connection pooling off**, and copy the
   connection string. It starts with `postgresql://` and ends with
   `?sslmode=require`.

### 2. Push the code

CI has to pass on `master` before Render deploys anything
(`autoDeployTrigger: checksPass` in `render.yaml`).

### 3. Create both services from the Blueprint

1. In Render, choose **New → Blueprint** and pick the repo. It lists two free
   web services, `finsentix-api` and `finsentix-web`.
2. Fill in:
   - `DATABASE_URL` (finsentix-api): the Neon connection string.
   - `API_URL` (finsentix-web): `https://finsentix-api.onrender.com`, with no
     trailing slash.
   - `API_KEY` isn't asked for. Render generates it and copies it to the
     website.
3. Click **Apply**. The first API build takes 15–20 minutes because it
   downloads and converts the models. The website takes about 5.
4. Open `finsentix-api` and check that its URL really is
   `https://finsentix-api.onrender.com`. If the name was taken, Render adds a
   suffix (for example `finsentix-api-x1y2.onrender.com`). Then put that URL in
   **finsentix-web → Environment → API_URL** and save, which redeploys the
   website.
5. Open the `finsentix-web` URL and run the Apple sample.

### 4. Clean up old GitHub secrets

The API no longer deploys from GitHub Actions. Under **Settings → Secrets
and variables → Actions**, you can delete `ORACLE_HOST`, `ORACLE_USER`,
`ORACLE_SSH_KEY`, `DATABASE_URL`, `API_KEY`, `HF_TOKEN` and the `HF_SPACE`
variable if any of them are there.

## After setup: every push

```
git push ──► CI (tests, lint, build, Docker builds)
               └─ passes ──► Render rebuilds finsentix-api and finsentix-web
```

If CI fails, nothing deploys, and the live version stays as it was.

## Things to know

- **Both services sleep** after 15 minutes without visitors. The first visit
  after that wakes the website and then the API, which takes a minute or
  two. Later requests are fast.
- **Analyses are slow** on the free plan's 0.1 CPU: in a test limited to the
  same 0.1 CPU, the Apple transcript took about 40 minutes (1.5 minutes on a
  normal machine). The page
  shows progress the whole time. While it's open, its polling keeps the API
  awake. If everyone closes the page mid-analysis, the API may go to sleep;
  the analysis then starts over by itself the next time the API wakes up.
- **The sample is analysed only once.** "Analyze Apple's Q1 2025 call" reuses
  the existing sample analysis, finished or still running, so after the first
  run every visitor sees the dashboard straight away. Delete it from the
  history to run it again.
- **Render's 750 free hours a month** are shared by every free service in the
  workspace, including SarcaSense. Sleeping services don't use hours, so a
  portfolio project stays well inside the limit.
- **Neon's free compute** also pauses when idle. The first query after a
  pause takes about a second.

## Changing a secret later

- **Database:** update `DATABASE_URL` in **finsentix-api → Environment**.
- **API key:** change `API_KEY` in **finsentix-api → Environment**, then
  redeploy `finsentix-web` so it picks up the new value.

## Running everything locally

```powershell
docker compose up --build
```

This runs at http://localhost:3000 with a local Postgres. No API key is
needed.
