# Deploying to Oracle Cloud (Always Free) — $0/month

This guide runs the **entire system** on Oracle Cloud's free tier: the FastAPI app,
PostgreSQL, and Caddy (automatic HTTPS) — one VM, zero monthly bill. The optional
WhatsApp Web bridge can run on the same VM later (see the last section).

## What you get

```
Teachers' WhatsApp            Oracle Cloud "Always Free" VM (Ubuntu 24.04)
        │                            ┌──────────────────────────────┐
        │  messages                  │  Caddy (ports 80/443)        │
        └──────────────────────────► │  auto-HTTPS ──► api:8000     │
                                     │         │                    │
   admins / browsers ───────────────►│         └─► Postgres (16)     │
   (https://school.duckdns.org)      │  WhatsApp bridge (optional)   │
                                     └──────────────────────────────┘
```

## Free tier limits (the honest part)

- **VM.Standard.A1.Flex (Ampere ARM)** — up to 4 OCPUs + 24 GB RAM, always free.
  Start with 2 OCPU / 12 GB; you can resize later.
- **VM.Standard.E2.1.Micro (x86)** — 1 OCPU / 1 GB, always free but slower; use only
  if ARM is unavailable in your region.
- **Boot volume** — up to 200 GB free (default 47 GB is plenty).
- **Outbound bandwidth** — 10 TB/month free.
- Oracle requires a **credit card for identity verification only. You are never
  charged** as long as you stay inside Always Free limits.

---

## Step 1 — Create the account (10 min)

1. Go to <https://signup.cloud.oracle.com>.
2. Pick **"Start for free"**. Choose your **Home Region** carefully — you cannot
   change it later. Pick the region closest to your school (e.g. Mumbai, Singapore).
3. Fill in your details. It asks for a **debit/credit card** — this is a $1
   authorization hold for a few days, then returned. The free tier is genuinely $0.
4. After the account is active (email confirmation), sign in at
   <https://cloud.oracle.com>.

## Step 2 — Create the VM (10 min)

1. Menu ☰ → **Compute → Instances → Create instance**.
2. **Name**: `slms`.
3. **Image**: select **Ubuntu 24.04** (minimal).
4. **Shape** → Change shape → **Specialty and legacy** or **Ampere** → select
   **VM.Standard.A1.Flex**. Set **OCPUs: 2, Memory: 12 GB**.
   (If A1 is greyed out in your region, use **VM.Standard.E2.1.Micro** and lower
   `WEB_CONCURRENCY` to 1–2 in `.env`.)
5. **Add SSH keys** → paste your **public** key. Generate one on your machine first:

   **Windows (PowerShell):**
   ```powershell
   ssh-keygen -t ed25519 -f $HOME\.ssh\slms_key
   ```
   Then paste the contents of `C:\Users\you\.ssh\slms_key.pub` into the form.
6. **Boot volume** → leave defaults (47 GB, free).
7. Click **Create**. Wait ~2 minutes until the instance shows **Running** and you
   have a **Public IP address** (e.g. `152.67.123.45`). Copy it down.

## Step 3 — Open firewall ports (2 min)

Oracle's default **security list** blocks HTTP/HTTPS. Unblock them:

1. Menu ☰ → **Networking → Virtual cloud networks** → your VCN → **Security Lists**
   → **Default Security List** → **Add Ingress Rules**.
2. Add three rules (source CIDR `0.0.0.0/0` for each):

   | Protocol | Port | Purpose |
   |---|---|---|
   | TCP | 22  | SSH |
   | TCP | 80  | HTTP (Caddy → HTTPS redirect) |
   | TCP | 443 | HTTPS |

> The IPtables/firewalld on Ubuntu is off by default, so the security list is the
> only firewall you need.

## Step 4 — Point a domain at the VM (free: DuckDNS)

Caddy needs a real hostname to issue a free HTTPS certificate.

1. Create a free account at <https://www.duckdns.org>.
2. **Add a subdomain** under **duckdns/domains**, e.g. `myschool.duckdns.org`.
3. DuckDNS shows you an IPv4 field — enter your **VM's public IP** and save.
4. Wait a minute, then from your machine verify it resolves to your VM:

   ```powershell
   Resolve-DnsName myschool.duckdns.org
   ```

   You should see the same IP as the instance. (If you later change the VM IP,
   update DuckDNS — it also offers a dynamic-update script for the VM itself.)

> Want a real domain later? Buy one (~$10/yr), add an **A record** pointing to the
> VM IP, and change `DOMAIN` in `.env`. Caddy handles the cert automatically.

## Step 5 — Connect via SSH (5 min)

From PowerShell:

```powershell
ssh -i $HOME\.ssh\slms_key ubuntu@152.67.123.45
```

First time it asks to accept the host key — type `yes`. You're now on the VM
(prompt shows `ubuntu@...`).

## Step 6 — Install Docker on the VM (5 min)

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2
sudo systemctl enable --now docker
sudo usermod -aG docker ubuntu     # lets you run docker without sudo
```

Log out and back in (or run `newgrp docker`) so the group change applies.

## Step 7 — Get the code and configure it (10 min)

On the VM:

```bash
git clone <your-repo-url> slms
cd slms
```

> **No repo hosted yet?** Zip the project folder locally, upload it, and unzip:
> ```bash
> # from your machine:
> scp -i $HOME\.ssh\slms_key -r "d:\chatgpt\New project" ubuntu@152.67.123.45:~/slms
> ```

Then create `.env` and fill in real secrets:

```bash
cp .env.example .env
nano .env
```

| Key | Value |
|---|---|
| `APP_ENV` | `production` |
| `POSTGRES_PASSWORD` | `openssl rand -hex 24` output |
| `JWT_SECRET_KEY` | `openssl rand -hex 32` output |
| `WHATSAPP_WEBHOOK_TOKEN` | `openssl rand -hex 32` output |
| `DOMAIN` | `myschool.duckdns.org` (your DuckDNS name) |
| `WEB_CONCURRENCY` | `2` on the 1-OCPU shape, `4` on Ampere |

> These `openssl rand` commands run **on the VM** in the same terminal — easiest.

**Never commit `.env`** — it's already in `.gitignore`.

## Step 8 — Start everything (2 min)

```bash
docker compose up -d --build
```

The `api` container runs migrations automatically on startup
([docker-entrypoint.sh](docker-entrypoint.sh): `alembic upgrade head`), so
there's nothing else to run.

Check status:

```bash
docker compose ps
```

All three services should show `Up` / `healthy`.

## Step 9 — Create the administrator (2 min)

```bash
docker compose exec api python -m app.cli.create_admin admin
```

It prompts for a password (not logged in shell history). Save it somewhere safe.

## Step 10 — Verify it's live

From your own machine:

```powershell
# Health check through HTTPS
curl https://myschool.duckdns.org/api/v1/health

# Open the dashboard
Start-Process https://myschool.duckdns.org/admin/login
```

Sign in with the `admin` account you created. You should also see the Swagger
docs at `https://myschool.duckdns.org/api/v1/docs`.

**HTTPS certificate note:** the first request can take ~30 s while Caddy obtains
the certificate from Let's Encrypt. After that it renews itself automatically.

---

## Day-to-day operations

**View logs**
```bash
docker compose logs -f api
```

**Deploy a new version** (after `git pull` on the VM)
```bash
git pull
docker compose up -d --build
```

**Back up the database** (cron, nightly — free tier has no managed DB)
```bash
# add with:  crontab -e
0 3 * * * docker exec slms-postgres-1 pg_dump -U slms slms | gzip > ~/backups/slms-$(date +\%F).sql.gz
```
Keep the backups off-VM too (e.g. copy to your computer monthly).

**Uptime alerts** — UptimeRobot (free): monitor `https://myschool.duckdns.org/api/v1/health`.

---

## Connecting WhatsApp for real (later step)

The app is a **webhook receiver**; it does not call WhatsApp itself. To go live:

1. Run a **WhatsApp Web bridge** (e.g. `whatsapp-http-api`, Node + whatsapp-web.js)
   on the **same VM**, port 3001, and scan its QR code with a dedicated phone number.
2. Point the bridge's inbound handler at:
   `https://myschool.duckdns.org/api/v1/whatsapp/webhook` with header
   `X-Webhook-Token: <your WHATSAPP_WEBHOOK_TOKEN>` and a JSON body like
   `{"phone_number": "+919876543210", "original_message": "half leave tomorrow", "received_at": "2026-08-10T09:00:00Z"}`.
3. Set `WHATSAPP_BRIDGE_URL` to the bridge's send endpoint
   (e.g. `http://127.0.0.1:3001/send`) and rebuild: `docker compose up -d --build`.

⚠️ WhatsApp Web bridges are unofficial and can get the number banned — use a
dedicated number. This trade-off is documented in the README; an official
Business API provider can be swapped in later without touching the app code.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `HTTPS` won't load | Verify DuckDNS resolves to the VM IP (Step 4) and port 443 ingress rule exists (Step 3). Check `docker compose logs caddy`. |
| `docker compose up` fails on `POSTGRES_PASSWORD` / `DOMAIN` | Those keys must exist in `.env` (Step 7). |
| Site loads but dashboard login fails | Run Step 9 to create the admin. |
| App is slow on 1-OCPU shape | Set `WEB_CONCURRENCY=1` or `2` in `.env` and rebuild. |
| Migrations don't run | Check `docker compose logs api` — the entrypoint runs `alembic upgrade head` on every start. |
| Got charged something | Always Free never charges for the VM; double-check you didn't resize above the free limits or provision a paid block volume. |
