# Deploying FinSentix AI for free

| Part | Where it runs | Free tier |
|---|---|---|
| Website (Next.js) | Render web service | 512 MB; sleeps after 15 minutes without visitors |
| API + models (FastAPI) | Oracle Cloud Always Free VM (ARM) | 2 OCPU / 12 GB RAM in the current free allowance |
| HTTPS for the API | Caddy + Let's Encrypt on the VM, `sslip.io` hostname | Free; no domain needed |
| Database | Neon Postgres | 0.5 GB storage, never expires |

Why this split: the models need about 1.5 GB of memory. Render's free plan
has 512 MB, and Hugging Face now charges for Docker Spaces. Oracle's Always
Free ARM VM has plenty of room.

```
browser ──► Render: finsentix-web ──/api/* + X-API-Key──► Oracle VM: Caddy ──► FastAPI ──► Neon
```

The API's address is public, so it only accepts requests that carry the
shared `API_KEY`. The website adds the key on the server, so browsers never
see it.

## One-time setup

### 1. Database on Neon

1. Sign up at https://neon.tech and create a project named `finsentix`.
2. Click **Connect**, turn **Connection pooling off**, and copy the
   connection string. It starts with `postgresql://` and ends with
   `?sslmode=require`.

### 2. API key

Any long random string works. In PowerShell:

```powershell
[guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")
```

### 3. SSH key for the server

In PowerShell, run the command below. When it asks for a passphrase, press
Enter twice.

```powershell
ssh-keygen -t ed25519 -C finsentix-deploy -f "$HOME\.ssh\finsentix"
```

This creates `finsentix` (private, which goes to GitHub) and `finsentix.pub`
(public, which goes to Oracle) in your `.ssh` folder.

### 4. Oracle Cloud account and VM

1. Sign up at https://signup.cloud.oracle.com. A card is needed to verify
   your identity; the Always Free resources used here aren't charged. Pick
   your **home region** carefully, because it can't be changed later and
   free ARM capacity varies by region.
2. Go to **Compute → Instances → Create instance**:
   - **Image:** Canonical Ubuntu 24.04.
   - **Shape:** Ampere, `VM.Standard.A1.Flex`, **2 OCPUs, 12 GB memory**.
   - **Networking:** create a new VCN with a public subnet, and make sure
     **Assign a public IPv4 address** is on.
   - **Add SSH keys:** choose **Paste public keys**, and paste the contents
     of `finsentix.pub`. In PowerShell:
     `Get-Content $HOME\.ssh\finsentix.pub`
3. Click **Create**. If you get **Out of capacity**, try another
   availability domain in the form, or try again later; free ARM capacity
   comes and goes.
4. When the instance is **Running**, copy its **Public IP address**.

### 5. Open ports 80 and 443 in Oracle's firewall

On the instance page, click the subnet, then the **Default Security List**,
then **Add Ingress Rules**:

| Source CIDR | IP Protocol | Destination Port Range |
|---|---|---|
| `0.0.0.0/0` | TCP | `80,443` |

### 6. Prepare the server

From the project folder in PowerShell, replacing `YOUR_IP`:

```powershell
scp -i $HOME\.ssh\finsentix deploy/oracle/setup.sh ubuntu@YOUR_IP:
```
```powershell
ssh -i $HOME\.ssh\finsentix ubuntu@YOUR_IP "bash setup.sh"
```

Type `yes` the first time SSH asks to trust the server. The script installs
Docker, opens ports 80 and 443 in the server's own firewall, and adds swap.
It finishes with "Done".

### 7. GitHub secrets

In the repo, go to **Settings → Secrets and variables → Actions → Secrets**:

| Name | Value |
|---|---|
| `ORACLE_HOST` | the VM's public IP |
| `ORACLE_USER` | `ubuntu` |
| `ORACLE_SSH_KEY` | the whole contents of the private key: `Get-Content $HOME\.ssh\finsentix -Raw`, including the `-----BEGIN` and `-----END` lines |
| `DATABASE_URL` | the Neon connection string |
| `API_KEY` | the key from step 2 |

`HF_TOKEN` and the `HF_SPACE` variable are no longer used; delete them.

### 8. Deploy the API

Go to **Actions → Deploy API → Run workflow**. The first run builds the image
on the VM, which takes 15–25 minutes because it downloads the models. Later
runs reuse that layer. The last step waits until this address answers:

```
https://YOUR-IP-WITH-DASHES.sslip.io/api/health
```

For example, IP `140.238.1.2` becomes `https://140-238-1-2.sslip.io`. The
response should be `{"status":"ok","models_loaded":true}`.

### 9. Website on Render

1. In Render, choose **New → Blueprint** and pick the repo. It shows one free
   web service, `finsentix-web`.
2. Fill in:
   - `API_URL`: `https://YOUR-IP-WITH-DASHES.sslip.io`, with no trailing
     slash.
   - `API_KEY`: the same key as the GitHub secret.
3. Click **Apply**. When it's **Live**, open the `onrender.com` URL and run
   the Apple sample.

## After setup: every push

```
git push ──► CI (tests, lint, build, Docker builds)
               ├─ passes ──► Deploy API ──► VM rebuilds the API container
               └─ passes ──► Render rebuilds the website
```

If CI fails, nothing deploys, and the live version stays as it was.

## Things to know

- **Idle reclamation:** Oracle may reclaim Always Free VMs that stay almost
  idle (very low CPU, network and memory use) for 7 days. A low-traffic app
  can fall into that. To rule it out, upgrade the account to **Pay As You
  Go** in the Oracle console. You still pay nothing as long as you stay
  within the Always Free shapes; it just removes the reclaim rule. If you
  stay on the free account and the VM is reclaimed, recreate it (steps 4–6),
  update `ORACLE_HOST`, and re-run Deploy API.
- **The website sleeps** on Render's free plan after 15 minutes, so the
  first visit after that takes about a minute. The API on Oracle doesn't
  sleep.
- **Render's 750 free hours a month** are shared with SarcaSense. Sleeping
  services don't use them.
- **If HTTPS fails** with a Let's Encrypt rate-limit error, `sslip.io` hit
  its weekly certificate limit. Wait a day, or switch to `nip.io` by
  changing `sslip.io` to `nip.io` in `.github/workflows/deploy-api.yml`, and
  update `API_URL` on Render to match.

## Looking at the server

```powershell
ssh -i $HOME\.ssh\finsentix ubuntu@YOUR_IP
```

Then, on the server:

```bash
cd ~/finsentix
docker compose ps                  # both containers should be "running"
docker compose logs -f api         # API and analysis logs
docker compose restart api         # restart after changing .env by hand
```

## Changing a secret later

Update it in GitHub, then run **Actions → Deploy API → Run workflow**. The
workflow rewrites the server's `.env` on every deploy. If you change
`API_KEY`, also update it on Render (**finsentix-web → Environment**).

## Running everything locally

```powershell
docker compose up --build
```

This runs at http://localhost:3000 with a local Postgres. No API key is
needed.
