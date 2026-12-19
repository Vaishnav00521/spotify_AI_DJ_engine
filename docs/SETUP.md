# Setup

Getting AI DJ Studio running on your machine.

> **Status: Phase 4 is done.** The stack, migrations, audio generation, seeding, sign-in, lounges, the live room, chat, Soundclash, Ask the DJ, recommendations and analytics work. After pulling Phase 3 or later, rebuild the backend image (`docker compose build backend`) because it adds `vaderSentiment` and `scikit-learn`. These steps were run on a clean clone on Windows with Docker (`docs/evidence/clean_clone.txt`); macOS and Linux were not tried.

---

## 1. Prerequisites

| Tool | Version | Needed for |
|---|---|---|
| Docker Desktop with Compose v2 | Current | Everything (recommended route) |
| Git | Any recent | Cloning |
| Node.js | 22.12+ or 24 | Running the frontend outside Docker |
| Python | 3.12+ | Running the backend outside Docker |
| Language model key (Gemini by default) | | Optional. Without it, AI text uses templates |

**Development machine, checked 17 December 2026** (Windows 11): Docker 29.10.2, Compose 5.8.1, Node 24.11.1, Python 3.14.0 and Git 2.56.1 are installed. Docker Desktop was **not running**, so start it first. `make` is not installed, so use `tasks.ps1`.

---

## 2. Quick start with Docker

**1. Get the code and create your settings file**

```powershell
git clone <repository-url> ai-dj-studio
cd ai-dj-studio
Copy-Item .env.example .env
```

**2. Generate a signing secret** and paste it into `.env` as `JWT_SECRET`

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

**3. Set database passwords** in `.env`: `POSTGRES_PASSWORD` (the owner, used for migrations, and the same value in `DATABASE_URL` outside Docker) and `APP_DB_PASSWORD` (the restricted role `aidj_app` that the API runs as, D-76). Use letters and digits only, to avoid URL escaping. On a fresh database volume the role is created on first start. On a volume that already exists, run `docker compose up -d db` and then `.\tasks.ps1 dbrole` once.

**4. Port conflict?** If PostgreSQL already runs on this machine's port 5432, set `DB_HOST_PORT=5435` and change the port in `TEST_DATABASE_URL` to `5435`. `DATABASE_URL` keeps `db:5432`, because the containers reach each other directly. A clean clone was run this way (`docs/evidence/clean_clone.txt`).

**5. Optional: add** `LLM_API_KEY` (a Google AI Studio key for Gemini; other providers in [INTEGRATIONS.md](INTEGRATIONS.md#1-language-model-google-gemini-by-default))

**6. Start, then seed**

```powershell
docker compose up --build -d
docker compose exec backend python -m scripts.generate_audio
docker compose exec backend python -m scripts.seed
```

**7. Open**

| URL | What |
|---|---|
| http://localhost:5173 | App |
| http://localhost:8000/docs | Interactive API docs |
| http://localhost:8000/api/v1/health | Should show `{"status":"ok","db":"ok"}` |

The backend applies migrations when it starts.

### Demo accounts

| Email | Role |
|---|---|
| `admin@example.com` | Admin |
| `host@example.com` | Host of the demo lounge |
| `codj@example.com` | Co-DJ in the demo lounge |
| `listener@example.com` | Listener |

Passwords are the `SEED_*_PASSWORD` values in your `.env`. They are for development only. The seed refuses to run while a password is missing, still starts with `change-me`, or breaks the password policy (10 to 72 bytes). It never resets the password of an account that already exists.

Run `generate_audio` **inside the backend container** (as in step 5). The `media` volume hides the host folder, so files made on the host are not served.

To try two people at once, use a normal window and a private window. Two tabs of one window share a login.

---

## 3. Environment variables

`.env` is ignored by Git. `.env.example` lists every variable with a placeholder.

| Variable | Default | Notes |
|---|---|---|
| `POSTGRES_USER`, `POSTGRES_DB` | `aidj` | |
| `DB_HOST_PORT` | `5432` | Port the database is published on. Change it if something else already uses 5432, and change the port in `TEST_DATABASE_URL` to match (D-28) |
| `POSTGRES_PASSWORD` | none | **Required.** The database owner; used for migrations and tests |
| `APP_DB_PASSWORD` | none | **Required.** Password of `aidj_app`, the role the API connects as: it can read and write rows and cannot create tables, roles or databases |
| `DATABASE_URL` | none | **Required.** `postgresql+asyncpg://aidj:<password>@db:5432/aidj`; use `localhost` outside Docker |
| `TEST_DATABASE_URL` | none | For tests; must point to a different database. The owner, used for migrations and scratch databases |
| `TEST_APP_DATABASE_URL` | none | Optional. The same test database as `aidj_app`; when set, the tests run the application as the restricted role (Docker sets it) |
| `MIGRATION_DATABASE_URL` | none | Optional owner URL for migrations; blank uses `DATABASE_URL` (Docker sets both) |
| `APP_ENV` | `development` | `production` turns the API docs off, makes cookies secure and stops the seed script |
| `DOCS_ENABLED` | follows `APP_ENV` | `true` or `false` forces `/docs` and `/openapi.json` on or off |
| `JWT_SECRET` | none | **Required**, at least 32 bytes |
| `ACCESS_TOKEN_MINUTES` | `15` | Maximum 60 |
| `REFRESH_TOKEN_DAYS` | `7` | |
| `COOKIE_SECURE` | blank | Blank means secure when `FRONTEND_ORIGIN` is https or `APP_ENV` is production. `false` with an https origin is refused at start |
| `FRONTEND_ORIGIN` | `http://localhost:5173` | CORS and WebSocket origin check |
| `LLM_API_KEY` | empty | Optional; without it, templates |
| `LLM_PROVIDER` | `gemini` | `gemini`, `groq`, `openrouter` or a custom name |
| `LLM_MODEL` | provider default | `gemini-3.5-flash-lite` for Gemini; transitions and Q&A |
| `LLM_BASE_URL` | provider default | Needed only for a custom provider |
| `LLM_TIMEOUT_SECONDS` | `2.5` | Transitions |
| `LLM_LOUNGE_CALLS_PER_HOUR`, `LLM_DAILY_CALLS` | `120`, `2000` | Model-call budgets per lounge and for the whole server; over budget, templates are used |
| `OUTRO_WINDOW_SECONDS` | `20` | |
| `HOST_GRACE_SECONDS` | `30` | |
| `SENTIMENT_WINDOW_SECONDS` | `60` | |
| `BATCH_FLUSH_SECONDS`, `BATCH_FLUSH_EVENTS` | `1`, `50` | |
| `LOG_LEVEL` | `INFO` | |
| `SEED_ADMIN_PASSWORD`, `SEED_HOST_PASSWORD`, `SEED_CODJ_PASSWORD`, `SEED_LISTENER_PASSWORD` | none | Development accounts |
| `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD`, `BOOTSTRAP_ADMIN_NAME` | none, none, `Administrator` | Production only: read by `python -m scripts.bootstrap`; the password needs 12 or more characters. See [DEPLOYMENT.md](DEPLOYMENT.md) |
| `VITE_API_URL`, `VITE_WS_URL` | `http://localhost:8000`, `ws://localhost:8000` | Frontend. **Anything starting `VITE_` is visible in the browser**, so never put a secret there |

---

## 4. Running without Docker for the code

Useful for faster reloads and debugging. The database still runs in Docker.

```powershell
docker compose up -d db

# Backend, terminal 1
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
alembic upgrade head
python -m scripts.generate_audio
python -m scripts.seed
uvicorn app.main:app --reload --workers 1

# Frontend, terminal 2
cd frontend
npm install
npm run dev
```

On macOS or Linux, activate with `source .venv/bin/activate`.

Set `DATABASE_URL` to use `localhost`. **Never run more than one worker:** room state is held in memory, so users would be split between separate copies of the same room.

---

## 5. Everyday commands

| Task | Windows | macOS / Linux |
|---|---|---|
| Start everything | `.\tasks.ps1 dev` | `make dev` |
| All tests | `.\tasks.ps1 test` | `make test` |
| Seed data | `.\tasks.ps1 seed` | `make seed` |
| Lint and format | `.\tasks.ps1 lint` | `make lint` |
| Sentiment and recommender evaluation | `.\tasks.ps1 eval` | `make eval` |
| Load test | `.\tasks.ps1 loadtest` | `make loadtest` |

If PowerShell refuses to run the script: `powershell -ExecutionPolicy Bypass -File .\tasks.ps1 dev`.

Other useful commands:

```powershell
docker compose logs -f backend     # follow logs
docker compose down                # stop, keep data
docker compose down -v             # stop and DELETE the database
```

---

## 6. Check it works

1. `GET /api/v1/health` returns `ok`.
2. Log in as `host@example.com` and create a lounge.
3. In a private window, log in as `listener@example.com` and join with the code.
4. As Host, start the session and add three tracks.
5. As Listener, vote for the last one. It moves to the top in **both** windows.

If something fails, see [DEBUGGING.md](DEBUGGING.md).

---

## 7. Notes for Windows

- The project folder has spaces in its name, so quote paths in scripts.
- `.gitattributes` keeps `*.sh` files on LF line endings; with CRLF, container scripts fail with "not found".
- If file changes are not picked up inside containers, use §4, or keep the project in the WSL file system.
