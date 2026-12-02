# Deploying FinSentix AI for free

| Part | Where it runs | Free tier |
|---|---|---|
| Website (Next.js) | Render web service | 512 MB; sleeps after 15 minutes without visitors |
| API + models (FastAPI) | Hugging Face Space (Docker) | 2 vCPU, 16 GB RAM; sleeps after 48 hours without requests |
| Database | Neon Postgres | 0.5 GB storage, never expires |

Why not all on Render: the models need about 1.5 GB of memory, but Render's
free plan has 512 MB, and Render's free Postgres is deleted after 30 days.

```
browser ──► Render: finsentix-web ──/api/* + X-API-Key──► Hugging Face Space ──► Neon
```

The API has a public `hf.space` URL, so it only accepts requests that carry
the shared `API_KEY`. The website adds that key on the server, so it never
reaches the browser.

## One-time setup

### 1. Database on Neon

1. Sign up at https://neon.tech and create a project named `finsentix`. Pick
   the region closest to you; it doesn't need to match the others.
2. On the project dashboard, click **Connect**. Turn **Connection pooling
   off**, then copy the connection string. It starts with
   `postgresql://` and ends with `?sslmode=require`.

### 2. Make an API key

Any long random string works. In PowerShell:

```powershell
[guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")
```

Keep it handy. It goes into GitHub and Render.

### 3. Hugging Face token

1. Sign up at https://huggingface.co.
2. Go to **Settings → Access Tokens → Create new token**, choose type
   **Write**, name it `finsentix-deploy`, and copy it.

You don't need to create the Space yourself. The deploy workflow creates it.

### 4. GitHub secrets

In the GitHub repo, go to **Settings → Secrets and variables → Actions**.

On the **Secrets** tab, add three repository secrets:

| Name | Value |
|---|---|
| `HF_TOKEN` | the Hugging Face token from step 3 |
| `DATABASE_URL` | the Neon connection string from step 1 |
| `API_KEY` | the key from step 2 |

On the **Variables** tab, add one repository variable:

| Name | Value |
|---|---|
| `HF_SPACE` | `<your-hf-username>/finsentix-ai-api` |

### 5. Deploy the API

Push to `master`, or open **Actions → Deploy API → Run workflow**. After CI
passes, the workflow uploads `backend/` to the Space, and Hugging Face builds
the Docker image. The first build takes 15–20 minutes. Follow it on the
Space page under **Logs → Build**.

When the Space shows **Running**, open:

```
https://<your-hf-username>-finsentix-ai-api.hf.space/api/health
```

You should see `{"status":"ok","models_loaded":true}`. In the hostname, any
`_` or `.` in your username becomes `-`, and the whole name is lowercase.

### 6. Website on Render

1. In Render, choose **New → Blueprint** and pick this repo. Render reads
   `render.yaml` and shows one free web service, `finsentix-web`.
2. Render asks for two values:
   - `API_URL`: the `https://…hf.space` address from step 5, with no
     trailing slash.
   - `API_KEY`: the same key as the GitHub secret.
3. Click **Apply**. When it shows **Live**, open the `onrender.com` URL and
   click **Analyze Apple's Q1 2025 call**.

## After setup: what happens on every push

```
git push ──► CI (tests, lint, build, Docker builds)
               ├─ passes ──► Deploy API workflow ──► Hugging Face rebuilds the API
               └─ passes ──► Render rebuilds the website (autoDeployTrigger: checksPass)
```

If CI fails, neither side deploys, and the current version stays live.

## Free-tier behaviour to expect

- **The first visit after a quiet spell is slow.** Render wakes the website
  in about a minute. If nobody used the API for 48 hours, Hugging Face needs
  a couple of minutes to wake it and load the models. Until then the site
  shows "The analysis service isn't reachable right now". Refresh after a
  minute.
- **Render's 750 free hours a month are shared** across all your free
  services, including SarcaSense. Sleeping services don't use hours, so two
  low-traffic sites fit comfortably.
- **Neon's 0.5 GB** holds thousands of analysed transcripts; each one is
  roughly 100–200 KB.
- **Analysis speed:** about 1–3 minutes per transcript on the Space's two
  CPUs.

## Changing a secret later

- Database URL or API key: update the GitHub secret, then run
  **Actions → Deploy API → Run workflow**. It copies the secrets to the
  Space.
- API key: also update `API_KEY` on Render (**finsentix-web → Environment**).
  The two must match.
- To check the Space directly, open its page on Hugging Face. **Settings**
  shows the secrets (names only), and **Logs** shows the container output.

## Running the same thing locally

```powershell
docker compose up --build
```

This runs the same images with a local Postgres at http://localhost:3000. No
API key is needed locally.
