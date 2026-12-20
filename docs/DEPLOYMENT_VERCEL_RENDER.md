# Deployment on Vercel and Render

The frontend runs on Vercel. The API, the live rooms and the database run on Render. The decision and its reasons are in D-82. The one-server route in [DEPLOYMENT.md](DEPLOYMENT.md) still works and is the simpler of the two.

## How it fits together

```
Browser ── https://<site>.vercel.app ──► Vercel   static frontend
   │                                       │  /api/*  and  /media/*  proxied, with x-aidj-edge
   │                                       ▼
   └── wss://<api>.onrender.com/ws ──────► Render web service (one instance, disk at /app/media)
                                              │ private network
                                              ▼
                                           Render Postgres 16
```

- REST goes through Vercel, so the browser sees one site and the `SameSite=Strict` refresh cookie keeps working.
- The WebSocket goes straight to Render. Vercel documents proxying for HTTP only.
- The API refuses a WebSocket whose `Origin` is not the Vercel address (`FRONTEND_ORIGIN`).

## What it costs and what it cannot do

Figures are from Render's pricing page when this was written; check them before you commit.

| Item | Plan | About |
|---|---|---|
| Render web service | `0.5c-512mb` | 7 USD a month |
| Render Postgres | `0.1c-256mb` | 6 USD a month |
| Render disk, 5 GB | | 1.25 USD a month |
| Vercel | Hobby | free, but for non-commercial use only |

- The free Render plans cannot be used. A free web service sleeps after 15 minutes and loses its files on every restart, which would empty every live lounge and delete uploads. Free Postgres expires after 30 days and has no backups.
- One instance only. Lounges live in memory, so the service must never be scaled to two. A disk also turns off zero-downtime deploys: each deploy closes open lounges for a moment, and the clients reconnect and the lounges are restored.
- 512 MB is a guess for a demo. The service used a peak of 192 MB in the local rehearsal with no real load. If Render reports out-of-memory restarts, change `plan` in `render.yaml` to `1c-2g`.

## The free version (`render.free.yaml`)

Use this when you do not want to pay. It deploys the same application on Render's free plans and changes how the first data and the files are handled, because the free plans have no disk and no Shell. In the Render Blueprint form, set **Blueprint Path** to `render.free.yaml`.

What the free plans do, from Render's own pages:

| Limit | Effect on this app |
|---|---|
| The web service sleeps after 15 minutes without traffic (HTTP requests, or messages on an open WebSocket) and takes about a minute to wake | The first visit after a quiet period waits about a minute. A lounge with people actively playing and voting should keep it awake; an empty one will not. Live lounges are in memory, so a sleep or a restart ends them. |
| The filesystem is wiped on every restart, redeploy and sleep | The 60 audio files are generated when the image is built (`BAKE_AUDIO=1`) so they are part of the image and survive. Anything an administrator uploads later (covers, new audio) is lost at the next restart. |
| No Shell and no persistent disk | The catalogue is imported automatically each time the service starts (`BOOTSTRAP_ON_START=1` makes `render-entrypoint.sh` run `scripts.bootstrap`). It is safe to run repeatedly: it imports only into an empty table. No admin password is stored anywhere; see "Making yourself the administrator" below. |
| 0.1 CPU and 512 MB RAM | Slower start-up and slower responses than the paid plan. |
| The free database expires 30 days after creation, then has 14 days to upgrade before Render deletes it. No backups. Only one free database per workspace. | See "When the free database expires" below. |
| 750 free instance hours a month per workspace | One always-awake service fits in a month; if the hours run out, the service is suspended until the next month. |

The steps are the ones below with these differences:

- Step 1: no administrator values are asked for. Leave `LLM_API_KEY` empty if you have no Gemini key.
- Steps 2 and 3 are unchanged.
- Step 4 does not exist. When the service starts after step 3, the logs show `catalogue imported: 60 tracks`.
- Steps 5 and 6 are unchanged, except that you register as a normal user first (below). Skip the audio upload test; uploads do not survive a restart on this plan.

### Making yourself the administrator

An administrator is only needed to manage tracks and to issue password-reset links. Nobody has to be one for the app to work, and no admin password is ever stored in Render.

1. Open the site and **Register** with your own email and a password only you know, like any user.
2. Sign in once to make sure the password works.
3. In Render, open the web service's **Environment** page and add one variable: `BOOTSTRAP_ADMIN_EMAIL` = the email you just registered. It is not a secret.
4. Save. The service restarts, and the logs show `admin <email>: promoted`. Sign out and in again; the Admin page is now available.
5. You can delete the variable afterwards. It does nothing once an administrator exists.

Safety rules built into this: the account must already exist, so the script never creates one; nobody is promoted while another administrator exists; the password you chose is never read or changed. Register first and confirm you can sign in before you add the variable, so the address cannot be taken by someone else.

### When the free database expires

Before day 30, either upgrade the database to a paid plan in Render, or move the data to a new free one:

```powershell
docker run --rm postgres:16-alpine pg_dump "<external URL>" > aidj-backup.sql
```

Delete the old database, create a new free one, rerun step 2 against it, load the dump with `psql`, and update `DATABASE_URL` (step 3). Do this before day 44, because after that Render deletes the database and its data for good.

## Before you start

You need accounts on GitHub (the repository is already there), Render and Vercel, and Docker on your own machine for two one-off commands.

Choose these now, because several values refer to each other:

1. The Vercel project name. The site will be `https://<name>.vercel.app`. This is `FRONTEND_ORIGIN`.
2. A password for the database role the API uses: 48 hex characters from `python -c "import secrets; print(secrets.token_hex(24))"`. Hex keeps it safe inside a connection URL. Keep it in a password manager, not in a file in the repository.
3. A shared secret, 64 hex characters. Make one with `python -c "import secrets; print(secrets.token_hex(32))"` (or `openssl rand -hex 32`). Do not use PowerShell's `Get-Random`; it is not meant for secrets.
   The same value goes into Render and into Vercel.
4. The email address and a long passphrase for the first administrator.
5. A new Gemini key, if you want live AI text. Without one the app uses its templates and works fully.

## 1. Create the Render services

1. In Render, choose New, then Blueprint, and select this repository. Render reads `render.yaml` and proposes one web service, `aidj-studio-api`, and one database, `aidj-db`. Both are in region Oregon; keep them together, since the private connection needs the same region.
2. Render asks for the values marked `sync: false`:
   - `EDGE_SHARED_SECRET`: the secret from step 3 above.
   - `FRONTEND_ORIGIN`: `https://<name>.vercel.app` with no trailing slash.
   - `LLM_API_KEY`: the Gemini key, or leave it empty.
   - `DATABASE_URL`: type any `postgresql://` address for now, for example `postgresql://x:x@localhost/x`. You set the real one in step 3. The service will start but report the database as unreachable until then, and the first deploy may show as unhealthy. That is expected.
3. Choose Apply. `JWT_SECRET` is generated by Render.
4. When the service exists, note its address. If it is not `aidj-studio-api.onrender.com`, change that host in `frontend/vercel.json` in three places (two destinations and the `connect-src` entry) before step 4.

## 2. Create the restricted role and the tables

The API connects as `aidj_app`, which can read and write rows but cannot change the schema. The database owner is used only here, from your machine. In the Render database page, copy the External Database URL. It looks like `postgresql://aidj_owner:...@<host>.oregon-postgres.render.com/aidj`; add `?sslmode=require` if it is missing.

In PowerShell, from the repository root:

```powershell
$env:OWNER_URL = "<paste the external URL>"
$env:APP_PW = "<the role password from step 2 above>"

Get-Content deploy\render-app-role.sql | docker run --rm -i postgres:16-alpine `
  psql $env:OWNER_URL -v ON_ERROR_STOP=1 -v app_password=$env:APP_PW -v owner=aidj_owner -v target_db=aidj

docker build -f backend\Dockerfile.render -t aidj-api backend
$env:JWT_SECRET = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
docker run --rm -e DATABASE_URL=$env:OWNER_URL -e JWT_SECRET --entrypoint alembic aidj-api upgrade head
```

The JWT secret here is a throwaway value that only satisfies the settings check; the migration never uses it. The role is created first so that the tables the migration makes are granted to it automatically. Run the same migration command again after any release that adds a migration, before you deploy it. If `CREATE ROLE` is refused, Render's database user cannot create roles; stop. The alternative, running the API as the owner, is weaker and needs its own recorded decision.

Then clear the variables: `Remove-Item Env:OWNER_URL, Env:APP_PW, Env:JWT_SECRET`.

## 3. Point the service at the database

Open the service's Environment page and set `DATABASE_URL` to:

```
postgresql://aidj_app:<APP_PW>@<internal host>:5432/aidj?sslmode=require
```

The internal host is shown on the database page as the Internal Database URL host. Use that one, not the external one. The application rewrites `postgresql://` and `sslmode=` to the form its driver needs. Save, and let the service redeploy. Its health check, `/api/v1/health`, should turn green.

## 4. First data, from the Render Shell

The catalogue needs the audio files on the disk, so this runs on the service, not before it. Open the service's Shell tab (paid plans only) and run:

```sh
cd /app
setpriv --reuid=10001 --regid=10001 --clear-groups python -m scripts.generate_audio
printf 'Admin email: '; read -r BOOTSTRAP_ADMIN_EMAIL
printf 'Admin password: '; stty -echo; read -r BOOTSTRAP_ADMIN_PASSWORD; stty echo; echo
export BOOTSTRAP_ADMIN_EMAIL BOOTSTRAP_ADMIN_PASSWORD
setpriv --reuid=10001 --regid=10001 --clear-groups python -m scripts.bootstrap
```

If `id` shows the Shell already runs as user 10001, leave out the `setpriv ...` prefix; if it runs as root, keep it. Audio generation takes about a minute. `setpriv` makes the files belong to the same user the server runs as; the file ownership is repaired at every start anyway. `bootstrap` imports the 60 tracks only when the table is empty and creates one administrator, so it is safe to run again. The password is typed into the shell, not stored in Render. Close the shell afterwards.

## 5. Deploy the frontend on Vercel

1. In Vercel, choose Add New Project and import the repository.
2. Set Root Directory to `frontend`. Vercel detects Vite; the build command is `npm run build`.
3. Name the project the same as in step 1 of "Before you start".
4. Add two environment variables, for all environments:
   - `VITE_WS_URL`: `wss://<your Render host>` (no path).
   - `EDGE_SHARED_SECRET`: the same secret as in Render.
5. Do not set `VITE_API_URL`; a production build without it uses the page's own address.
6. Deploy.

## 6. Check it

Do these in order and stop at the first failure.

1. `https://<name>.vercel.app/api/v1/health` returns `{"status":"ok","db":"ok"}`. This proves the proxy, the Render service and the database.
2. Sign in with the administrator account. Reload the page; you should stay signed in (the refresh cookie crosses the proxy).
3. Create a lounge, open it in a second browser, and see both listeners. This proves the WebSocket.
4. Play a track and drag the seek bar. Audio proves `/media` through Vercel and range requests.
5. As the administrator, upload a small cover image. Then try an audio file of a few megabytes. If the second fails while the first works, Vercel's proxy is limiting the body size and uploads need a direct route to Render, which is a code change.
6. Give a wrong password twice on the login page, then open the Render logs and find the two `access_denied` lines. The `ip` field must be your own public address, the same on both. If it is a Render or Vercel address, `TRUSTED_PROXY_HOPS` or the edge secret is wrong. If a wrong value makes everyone share one address, the limit throttles all users together; set `TRUSTED_PROXY_HOPS` to `2` or `0`, redeploy and check again.
7. Open the browser's network panel on any page and confirm the response headers include the Content-Security-Policy and Strict-Transport-Security.

## Later

- Release: push, then use Manual Deploy on the service (auto deploy is off so that a migration can run first). If the release has a migration, run the migration command from section 2 before deploying.
- Backups: on paid plans check what Render keeps for you, and also take your own copy now and then:
  `docker run --rm postgres:16-alpine pg_dump "<external URL>" > aidj-backup.sql`. Uploaded files exist only on the disk; copy them out from the Shell if you need them.
- Lost password: an administrator can issue a reset link from the Admin page; with no administrator able to sign in, use the service Shell with `python -m scripts.reset_password --email <address>`.
- Rotating the edge secret: change it in Render and in Vercel, then redeploy both; until both match, REST works but every visitor is rate-limited by the proxy's address.
- Stop paying: delete the web service, the database and the disk in Render. Deleting the database deletes the data.

## What is verified, and what is not

Rehearsed on this machine (D-82): the image, the disk ownership repair, running as an unprivileged user, the role SQL, the migration and the application as the restricted role, the first-data commands, range requests, the rate-limit behaviour against a forged header, the configuration parsing of Render's URL form, the frontend build, and `vercel.json` against Vercel's schema.

Not verified, because it needs the real platforms: the Vercel header transform and body limits, the `X-Forwarded-For` order on Render, Render's role permissions, the Shell user, and memory under real use. Step 6 of the check list covers the ones that matter for security.
