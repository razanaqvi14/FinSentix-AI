# Deploying FinSentix AI to Render

The repo includes a [Render Blueprint](../render.yaml) that creates everything
in one go:

| Resource | Type | Plan | Why that plan |
|---|---|---|---|
| `finsentix-db` | PostgreSQL | Basic 256 MB | Free Postgres is deleted after 30 days |
| `finsentix-api` | Private service (Docker) | Standard, 2 GB | The three models need about 1.5 GB of RAM; Starter (512 MB) runs out of memory |
| `finsentix-web` | Web service (Docker) | Starter | Only serves pages and forwards API calls |

The API is a **private service**. It has no public URL, and only the website
can reach it over Render's private network. That's why the frontend proxies
`/api/*` instead of the browser calling FastAPI directly.

## First-time setup

1. Push this repo to GitHub, if it isn't there already.
2. In the Render dashboard, choose **New → Blueprint** and pick the repo.
   Render reads `render.yaml` and lists the three resources.
3. Click **Apply**. The first deploy takes 10 to 15 minutes, mostly because
   the backend image downloads the models while it builds.
4. When `finsentix-web` shows **Live**, open its `onrender.com` URL and
   click **Analyze Apple's Q1 2025 call** to check that everything works end
   to end.

There are no secrets to set. The database URL is wired from the database to
the API, and the API's internal address to the website, by `render.yaml`.

## How deploys happen after that

```
git push ──► GitHub Actions CI ──(all checks green)──► Render rebuilds and deploys
```

- Every service has `autoDeployTrigger: checksPass`. Render waits for the
  GitHub checks on a commit, and deploys only if they all pass. A red CI run
  leaves the current version live.
- CI is `.github/workflows/ci.yml`:
  1. **Backend tests**: pytest against SQLite with a fake model.
  2. **Frontend lint and build**: ESLint, TypeScript and `next build`.
  3. **Docker images build**: builds both Dockerfiles, the same way Render
     will.
- Each service has `rootDir` set, so a commit that only touches `frontend/`
  doesn't rebuild the API, and the other way round.
- Pull requests run CI too but don't deploy.

To deploy by hand: open the service in Render and choose
**Manual Deploy → Deploy latest commit**.

## Things to know

- **Cold starts:** each deploy starts a new API container, which loads the
  models in about 20 to 40 seconds. Analyses submitted during that window
  wait in the queue and then run; nothing is lost.
- **Interrupted analyses:** if the API restarts mid-analysis, it picks up
  any queued or in-progress transcripts when it boots.
- **Database changes:** tables are created on startup. There are no
  migrations yet, so a change to an existing column needs either a manual
  `ALTER TABLE` or an Alembic setup. Adding new tables needs neither.
- **Logs:** each service's **Logs** tab in Render. Failed analyses log the
  full traceback there, and the UI shows a short message with a
  **Try again** button.
- **Region:** everything is in `oregon`. The database and the services must
  share a region for the private network. To move, change all three
  `region` fields together.

## Running the same images locally

```bash
docker compose up --build
```

This builds the same Dockerfiles Render uses, with a local Postgres
container, at http://localhost:3000.
