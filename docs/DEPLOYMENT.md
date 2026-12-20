# Deployment

Frontend on Vercel and the API on Render is a different route: see [DEPLOYMENT_VERCEL_RENDER.md](DEPLOYMENT_VERCEL_RENDER.md).

One small server, Docker Compose, and Caddy for automatic HTTPS. The same files were rehearsed locally with `DOMAIN=localhost` (D-77); only the domain and the secrets change on a real server.

## What runs

| Service | Purpose | Reachable from |
|---|---|---|
| `web` | Caddy. Serves the built frontend, proxies `/api/*`, `/ws/*` and `/media/*` to the API, gets and renews the certificate | The internet, ports 80 and 443 |
| `backend` | The API and the gateway. One Uvicorn worker, connects as `aidj_app` | `web` only |
| `db` | PostgreSQL 16 | `backend`, `migrate` and `bootstrap` only; no published port |
| `migrate` | One-shot `alembic upgrade head` with the owner password | Runs before `backend` starts |
| `bootstrap` | One-shot tools: generate audio, import the catalogue, create the admin | Run by hand |

The browser talks to one hostname, because the refresh cookie is `SameSite=Strict` and the WebSocket origin check uses `FRONTEND_ORIGIN`.

## 1. What you need

- A VPS running Ubuntu 24.04 with 2 vCPU, 2 to 4 GB of memory and 40 GB of disk.
- A domain name with an `A` record (and an `AAAA` record if the server has IPv6) pointing at the server.
- A fresh Gemini key if you want model-written lines. Without one, the app uses templates.
- The repository on GitHub, private, with a read-only deploy key for the server.

## 2. Prepare the server

```bash
adduser deploy && usermod -aG sudo deploy
rsync --archive --chown=deploy:deploy ~/.ssh /home/deploy
# log in again as deploy, then turn off root and password logins
sudo sed -i 's/^#\?PermitRootLogin.*/PermitRootLogin no/; s/^#\?PasswordAuthentication.*/PasswordAuthentication no/' /etc/ssh/sshd_config
sudo systemctl restart ssh

sudo ufw allow 22/tcp && sudo ufw allow 80/tcp && sudo ufw allow 443/tcp && sudo ufw allow 443/udp
sudo ufw enable
sudo apt update && sudo apt install -y unattended-upgrades fail2ban git
```

Install Docker Engine and the Compose plugin from Docker's apt repository (docs.docker.com/engine/install/ubuntu), then `sudo usermod -aG docker deploy` and log in again. Only `web` publishes ports; Docker bypasses `ufw` for published ports, so do not add `ports:` to any other service.

## 3. First deploy

```bash
sudo mkdir -p /opt/aidj && sudo chown deploy:deploy /opt/aidj
git clone <your repository address> /opt/aidj && cd /opt/aidj
cp .env.production.example .env.production && chmod 600 .env.production
```

Edit `.env.production`:

| Variable | Value |
|---|---|
| `DOMAIN` | Your hostname, for example `aidj.yourdomain.com`. No `https://` |
| `POSTGRES_PASSWORD`, `APP_DB_PASSWORD` | `openssl rand -hex 24` each (letters and digits only) |
| `JWT_SECRET` | `openssl rand -base64 48` |
| `LLM_API_KEY` | The new Gemini key, or leave empty |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | The one admin account. At least 12 characters; the placeholder is refused |

Then, in this order:

```bash
c="docker compose --env-file .env.production -f docker-compose.prod.yml"
$c build
$c up -d db
$c run --rm bootstrap python -m scripts.generate_audio
$c up -d backend web
$c run --rm bootstrap python -m scripts.bootstrap
```

Generate the audio **before** the bootstrap: a track only gets an audio address if its file exists when the catalogue is imported. `up -d backend` runs the migration first and waits for it. The bootstrap is safe to run again: it never overwrites an existing catalogue, an existing admin or a password.

Caddy asks Let's Encrypt for a certificate on the first request to the domain. If it cannot, check that ports 80 and 443 are open and that the `A` record has reached the server (`$c logs web`).

## 4. Check it

```bash
curl -I http://$DOMAIN/              # 308 to https
curl https://$DOMAIN/api/v1/health   # {"status":"ok","db":"ok"}
curl -I https://$DOMAIN/             # HSTS, CSP, nosniff, frame deny
curl -s -o /dev/null -w '%{http_code}\n' https://$DOMAIN/api/docs   # 404
```

Sign in as the admin, create a lounge from a phone and a laptop, join with the invite code, and confirm the queue updates on both and the audio plays. Check the refresh cookie in the browser tools: `Secure`, `HttpOnly`, `SameSite=Strict`. Try `ssllabs.com/ssltest` on the domain.

The API sees each visitor's real address (Caddy sets `X-Forwarded-For` and Uvicorn trusts it, because the API is reachable only from Caddy), so the login and join limits count per visitor. Do not add a `ports:` entry to `backend`: that would let anyone forge the header.

## 5. Operate

| Task | Command |
|---|---|
| Update | `cd /opt/aidj && ./deploy/backup.sh && git pull && $c build && $c up -d` |
| Roll back | `git checkout <previous commit> && $c build && $c up -d` (restore the database too if a migration ran) |
| Logs | `$c logs -f backend` |
| Backup | `./deploy/backup.sh` writes a database dump and a media archive to `/var/backups/aidj` and removes ones older than 14 days |
| Restore | `./deploy/restore.sh /var/backups/aidj/db-<stamp>.dump` |
| Lost password (any account) | An admin opens Admin, Password reset, enters the email and sends the link. Locked out of the only admin: `$c run --rm bootstrap python -m scripts.reset_password --email you@example.com` prints a link (valid 60 minutes, works once) built from `FRONTEND_ORIGIN` |

Schedule the backup: `crontab -e` and add `17 3 * * * cd /opt/aidj && ./deploy/backup.sh >> /var/log/aidj-backup.log 2>&1`. Copy the backups off the server as well; a backup on the same disk does not survive losing the disk.

A deploy restarts the API, so open lounges reconnect for a few seconds. That is a consequence of the single worker the design requires.

Monitor `https://$DOMAIN/api/v1/health` with any uptime service. To rotate a secret, change it in `.env.production` and run `$c up -d`; a new `JWT_SECRET` signs everyone out. Changing `APP_DB_PASSWORD` on an existing database also needs `ALTER ROLE aidj_app PASSWORD '...'` run as the owner.

## 6. Limits

- One server and one API worker. The load test (`docs/PERFORMANCE.md`) covered 50 sockets in one lounge and 5 lounges of 10, on a laptop; repeat it against the real server before quoting a capacity. Scaling past one worker is the path in section 11 of `docs/ARCHITECTURE.md`, and is out of scope.
- The Content Security Policy allows inline styles, because the motion library sets them on elements.
- Uploaded covers and audio live in the `media` volume and are covered by the backup script.
- The rehearsal used a local certificate authority. The Let's Encrypt step can only be checked on a real domain.
