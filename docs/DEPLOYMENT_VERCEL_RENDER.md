# Deployment on Vercel and Render (free plans)

The frontend runs on Vercel. The API, the live rooms and the database run on Render, on its free plans. The decision and its reasons are in D-82, D-84 and D-86.

## How it fits together

```
Browser ── https://<site>.vercel.app ──► Vercel   static frontend
   │                                       │  /api/*  and  /media/*  proxied, with x-aidj-edge
   │                                       ▼
   └── wss://<api>.onrender.com/ws ──────► Render web service (one instance, free)
                                              │ private network
                                              ▼
                                           Render Postgres 16 (free)
```

- REST goes through Vercel, so the browser sees one site and the `SameSite=Strict` refresh cookie keeps working.
- The WebSocket goes straight to Render. Vercel documents proxying for HTTP only.
- The API refuses a WebSocket whose `Origin` is not the Vercel address (`FRONTEND_ORIGIN`).

## What the free plans do

From Render's own pages when this was written; check them before you rely on them.

| Limit | Effect on this app |
|---|---|
| The web service sleeps after 15 minutes without traffic and takes about a minute to wake | The first visit after a quiet period waits about a minute. Live lounges are in memory, so a sleep or a restart ends them. |
| The filesystem is wiped on every restart, redeploy and sleep | The 60 audio files are generated when the image is built (`BAKE_AUDIO=1`) so they are part of the image. Anything an administrator uploads later is lost at the next restart. |
| No Shell and no persistent disk | The catalogue is imported each time the service starts (`BOOTSTRAP_ON_START=1`). It imports only into an empty table, so it is safe to repeat. |
| 0.1 CPU, 512 MB RAM | Slow start-up (about a minute) and slower responses. |
| The free database expires 30 days after creation, then has 14 days before Render deletes it. No backups. One free database per workspace. | See "When the free database expires". |
| 750 free instance hours a month per workspace | One always-awake service fits; if the hours run out the service is suspended until the next month. |

One instance only. Lounges live in memory, so the service must never be scaled to two.

## Before you start

You need accounts on GitHub (the repository is already there), Render and Vercel, and Docker on your own machine for two one-off commands.

Choose these now, because several values refer to each other. Generate secrets on your own machine and keep them in a password manager, never in a file in the repository and never in a chat:

1. The Vercel project name. The site will be `https://<name>.vercel.app`. This is `FRONTEND_ORIGIN`.
2. A password for the database role the API uses: `python -c "import secrets; print(secrets.token_hex(24))"`. Hex keeps it safe inside a connection URL.
3. A shared secret of 64 hex characters: `python -c "import secrets; print(secrets.token_hex(32))"`. The same value goes into Render and into Vercel.
4. A JWT secret: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
5. A Gemini key, if you want live AI text. Without one the app uses its templates and works fully.

## 1. Create the database on Render

New, then PostgreSQL. Plan Free, version 16, region Oregon, database `aidj`, user `aidj_owner`. Keep the service and the database in the same region, since the private connection needs it.

## 2. Create the web service on Render

New, then Web Service, and choose the repository. (The Blueprint form asks for payment details; the manual form does not.)

| Setting | Value |
|---|---|
| Language | Docker |
| Branch | `main` |
| Root Directory | `backend` |
| Dockerfile Path | `./Dockerfile.render` |
| Instance type | Free |
| Health Check Path | `/api/v1/health/live` |
| Auto-Deploy | Off |

The health check path must be the liveness one. `/api/v1/health` also checks the database and answers 503 until step 4 is done, so Render would mark every earlier deploy as failed.

Environment variables:

| Key | Value |
|---|---|
| `APP_ENV` | `production` |
| `BAKE_AUDIO` | `1` |
| `BOOTSTRAP_ON_START` | `1` |
| `PORT` | `10000` |
| `WEB_CONCURRENCY` | `1` |
| `LOG_LEVEL` | `INFO` |
| `LLM_PROVIDER` | `gemini` |
| `LLM_DAILY_CALLS` | `500` |
| `TRUSTED_PROXY_HOPS` | `1` |
| `FRONTEND_ORIGIN` | `https://<name>.vercel.app`, no trailing slash |
| `EDGE_SHARED_SECRET` | the 64-character secret |
| `JWT_SECRET` | the JWT secret |
| `LLM_API_KEY` | the Gemini key, or leave it out |
| `DATABASE_URL` | `postgresql://x:x@localhost/x` for now; the real value is set in step 4 |

Create the service. The first build takes a few minutes. It should show Live; the logs may show `bootstrap: could not reach the database (...)` once, which is expected until step 4.

Note the service address. If it is not `aidj-studio-api.onrender.com`, change that host in `frontend/vercel.json` in three places (two destinations and the `connect-src` entry) before step 5.

## 3. Create the restricted role and the tables

The API connects as `aidj_app`, which can read and write rows but cannot change the schema. The database owner is used only here, from your machine. On the Render database page, copy the External Database URL. It looks like `postgresql://aidj_owner:...@<host>.oregon-postgres.render.com/aidj`; add `?sslmode=require` if it is missing.

In PowerShell, from the repository root:

```powershell
$env:OWNER_URL = "<paste the external URL>"
$env:APP_PW = "<the role password from step 2 of Before you start>"

Get-Content deploy\render-app-role.sql | docker run --rm -i postgres:16-alpine `
  psql $env:OWNER_URL -v ON_ERROR_STOP=1 -v app_password=$env:APP_PW -v owner=aidj_owner -v target_db=aidj

docker build -f backend\Dockerfile.render -t aidj-api backend
$env:JWT_SECRET = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
docker run --rm -e DATABASE_URL=$env:OWNER_URL -e JWT_SECRET --entrypoint alembic aidj-api upgrade head
```

The JWT secret here is a throwaway value that only satisfies the settings check; the migration never uses it. The role is created first so that the tables the migration makes are granted to it automatically. Run the same migration command again after any release that adds a migration, before you deploy it. If `CREATE ROLE` is refused, Render's database user cannot create roles; stop. Running the API as the owner is weaker and needs its own recorded decision.

Then clear the variables: `Remove-Item Env:OWNER_URL, Env:APP_PW, Env:JWT_SECRET`.

## 4. Point the service at the database

On the service's Environment page set `DATABASE_URL` to:

```
postgresql://aidj_app:<APP_PW>@<internal host>:5432/aidj?sslmode=require
```

The internal host is shown on the database page as the Internal Database URL host. Use that one, not the external one. The application rewrites `postgresql://` and `sslmode=` to the form its driver needs. Save and let the service redeploy. The logs should then show `catalogue imported: 60 tracks`, and `/api/v1/health` should return `{"status":"ok","db":"ok"}`.

## 5. Deploy the frontend on Vercel

1. In Vercel, choose Add New Project and import the repository.
2. Set Root Directory to `frontend`. Vercel detects Vite; the build command is `npm run build`.
3. Name the project as chosen in "Before you start".
4. Add two environment variables, for all environments:
   - `VITE_WS_URL`: `wss://<your Render host>` (no path).
   - `EDGE_SHARED_SECRET`: the same secret as in Render.
5. Do not set `VITE_API_URL`; a production build without it uses the page's own address.
6. Deploy. After changing a `VITE_` value, redeploy: it is baked in at build time.

## 6. Making yourself the administrator

An administrator is only needed to manage tracks and to issue password-reset links. Nobody has to be one for the app to work, and no admin password is ever stored in Render.

1. Open the site and **Register** with your own email and a password only you know, like any user.
2. Sign in once to make sure the password works.
3. In Render, add one variable to the web service: `BOOTSTRAP_ADMIN_EMAIL` = the email you just registered. It is not a secret.
4. Save. The service restarts and the logs show `admin <email>: promoted`. Sign out and in again; the Admin page is now available.
5. You can delete the variable afterwards. It does nothing once an administrator exists.

Safety rules built into this: the account must already exist, so the script never creates one; nobody is promoted while another administrator exists; the password you chose is never read or changed.

## 7. Check it

Do these in order and stop at the first failure.

1. `https://<name>.vercel.app/api/v1/health` returns `{"status":"ok","db":"ok"}`. This proves the proxy, the Render service and the database.
2. Sign in. Reload the page; you should stay signed in (the refresh cookie crosses the proxy).
3. Create a lounge, open it in a second browser, and see both listeners. This proves the WebSocket.
4. Play a track and drag the seek bar. Audio proves `/media` through Vercel and range requests.
5. Give a wrong password twice on the login page, then open the Render logs and find the two `access_denied` lines. The `ip` field must be your own public address, the same on both. If it is a Render or Vercel address, `TRUSTED_PROXY_HOPS` or the edge secret is wrong. If a wrong value makes everyone share one address, set `TRUSTED_PROXY_HOPS` to `2` or `0`, redeploy and check again.
6. Open the browser's network panel on any page and confirm the response headers include the Content-Security-Policy and Strict-Transport-Security.

Skip any upload test on the free plan; uploads do not survive a restart.

## If a deploy goes wrong

| Log line | Meaning and fix |
|---|---|
| `health_db_unreachable` with `error=...` | The database address or password is wrong, or step 3 was not done. Check `DATABASE_URL` against step 4. |
| `bootstrap: could not reach the database (...)` | Same cause. The server still starts; fix `DATABASE_URL` and redeploy. |
| `PermissionError ... /root/.postgresql/postgresql.key` | An old image. The entrypoint now sets `HOME=/home/app` before dropping privileges (D-86); deploy the latest commit. |
| Deploy "canceled" or never Live | Check the Health Check Path is `/api/v1/health/live`, then Manual Deploy, Deploy latest commit. |

## Keeping the service awake with an uptime monitor

The free web service sleeps after 15 minutes without traffic. A monitor that calls it every 5 minutes keeps it awake and emails you when it is down. UptimeRobot's free plan is enough; check its current limits first. Add two HTTP(s) monitors, both at a 5-minute interval, with your email as the alert contact:

| Name | URL | What it proves |
|---|---|---|
| `aidj api live` | `https://aidj-studio-api.onrender.com/api/v1/health/live` | The API process is up; keeps it awake without touching the database |
| `aidj site health` | `https://<name>.vercel.app/api/v1/health` | Vercel, the proxy, Render and the database all work |

Things to know:

- An always-awake service uses about 744 of Render's 750 free instance hours a month. That fits one service. If the workspace has another free web service, the hours run out and Render suspends them until the next month.
- It does not stop redeploys and restarts, which still end live lounges and lose uploads, and it does not extend the free database's 30 days.
- UptimeRobot checks with `HEAD` requests. The two health paths answer `HEAD` as well as `GET` (D-86); before that they returned 405 and the monitor showed the service as down while it was fine.
- Do not check more often than every 5 minutes; it gains nothing and uses hours.
- The health paths are not written to the request log (D-86), so the monitor and Render's own health check do not fill it.

## When the free database expires

Before day 30, either upgrade the database to a paid plan in Render, or move the data to a new free one:

```powershell
docker run --rm postgres:16-alpine pg_dump "<external URL>" > aidj-backup.sql
```

Delete the old database, create a new free one, rerun step 3 against it, load the dump with `psql`, and update `DATABASE_URL` (step 4). Do this before day 44, because after that Render deletes the database and its data for good.

## Later

- Release: push, then use Manual Deploy on the service (auto deploy is off so that a migration can run first). If the release has a migration, run the migration command from step 3 before deploying.
- Rotating the edge secret: change it in Render and in Vercel, then redeploy both; until both match, REST works but every visitor is rate-limited by the proxy's address.
- Stop: delete the web service and the database in Render. Deleting the database deletes the data.

## What is verified, and what is not

Rehearsed on this machine (D-82, D-84, D-85, D-86): the image, running as an unprivileged user with the free plan's CPU and memory limits, the role SQL, the migration and the application as the restricted role, range requests, the rate-limit behaviour against a forged header, the configuration parsing of Render's URL form, the first deploy's failure (the driver reading a key under root's home as the unprivileged user) and its fix, the liveness check, the frontend build, and `vercel.json` against Vercel's schema.

Not verified, because it needs the real platforms: the Vercel header transform and body limits, the `X-Forwarded-For` order on Render, Render's role permissions, and memory under real use. Step 5 of the check list covers the ones that matter for security.
