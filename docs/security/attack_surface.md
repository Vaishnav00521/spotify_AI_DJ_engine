# Attack surface: AI DJ Studio

Audit start: 2026-12-19 · Commit audited: `c148c60` (main) · Method: read from the running app (routes, dependencies) and from the source (gateway, services). Raw route dump: `docs/evidence/security/routes_dump.txt`.

**Note on the brief.** The audit brief names the Anthropic Claude API. Claude was removed in D-73; the language model is now Gemini (default), Groq or OpenRouter through one OpenAI-compatible client (`backend/app/ai_dj/llm.py`). Every LLM item in the brief is audited against that client. The brief also names an 84-commit rebuilt history and `backup/*` refs; those refs were deleted earlier, and the repository has 120 commits on `main` and no other branch or tag.

Nothing in this file is a finding yet. Items marked **lead** are things seen while mapping that Phase 3 must confirm or discard.

## 1. Trust boundaries

| Boundary | Between | Carries |
|---|---|---|
| B1 | Browser and REST API (`:8000/api/v1`) | Bearer access token (JS memory), refresh cookie (`HttpOnly`, path `/api/v1/auth`), JSON, multipart uploads |
| B2 | Browser and WebSocket gateway (`:8000/ws/lounges/{id}`) | Access token in subprotocol `bearer` or `?token=`, JSON text frames up to 16 KiB |
| B3 | App and PostgreSQL 16 | SQLAlchemy async (bound parameters), one DB role |
| B4 | App and language-model provider | HTTPS POST `/chat/completions` with a bearer key (server only) |
| B5 | App and the media folder | Uploaded audio and cover files, served back under `/media` |
| B6 | Developer machine and Git remote | Source, history, `.env` (ignored) |

## 2. REST routes (36, generated from the app, not by eye)

Prefix `/api/v1`. "user" = any signed-in account. "lounge role" = `require_lounge_role`, which loads the lounge and the caller's membership and compares the effective role.

| Route | Method | Access | Input |
|---|---|---|---|
| `/health`, `/health/gateway` | GET | **public** | none |
| `/auth/register` | POST | **public**, 5 per hour per client IP | JSON body |
| `/auth/login` | POST | **public**, 10 per 15 min per IP + email | form (OAuth2 password) |
| `/auth/refresh` | POST | **public**, refresh cookie, `Origin` checked | cookie |
| `/auth/logout` | POST | **public**, refresh cookie | cookie |
| `/users/me` | GET, PATCH | user | JSON body (display name) |
| `/users/me/dashboard`, `/users/me/likes` | GET | user | none |
| `/recommendations/me` | GET | user | `limit` |
| `/tracks` | GET | user | `q`, `bpm_min`, `bpm_max`, `key`, `energy_min`, `energy_max`, `limit`, `cursor` |
| `/tracks/{id}`, `/tracks/{id}/acoustic-profile`, `/tracks/{id}/compatible` | GET | user | path id, `tolerance_pct`, `limit` |
| `/tracks/{id}/like` | PUT, DELETE | user | path id |
| `/lounges` | POST | user | JSON body (seed track, vibe) |
| `/lounges/join` | POST | user, 10 per minute per user | JSON body (invite code) |
| `/lounges/{id}` | GET | lounge role listener | path id |
| `/lounges/{id}/queue` | GET | lounge role listener | path id |
| `/lounges/{id}/chat` | GET | lounge role listener | `before`, `limit` |
| `/lounges/{id}/ai/ask` | POST | lounge role listener | JSON body (question) |
| `/lounges/{id}/ai/segue` | POST | lounge role co-DJ, 20 per minute | JSON body |
| `/lounges/{id}/settings` | PATCH | lounge role host | JSON body |
| `/lounges/{id}/start`, `/lounges/{id}/end` | POST | lounge role host | none |
| `/analytics/lounges/{id}` | GET | lounge role listener | path id |
| `/admin/tracks` | POST | admin | JSON body |
| `/admin/tracks/{id}` | DELETE | admin | path id |
| `/admin/tracks/{id}/acoustic-profile` | PUT | admin | JSON body |
| `/admin/tracks/{id}/timeline` | POST | admin | JSON body (text becomes model context) |
| `/admin/tracks/{id}/audio` | POST | admin | multipart `file`, 25 MB |
| `/admin/tracks/{id}/cover` | POST, DELETE | admin | multipart `file`, 5 MB |
| `/admin/recommender/retrain` | POST | admin | none |

Public routes: 6 (`health` x2, `register`, `login`, `refresh`, `logout`). Every other route depends on `get_current_user`.

**Static mount (not an API route):** `GET /media/**` serves the media folder with no authentication (`StaticFiles`, `check_dir=False`, `X-Content-Type-Options: nosniff` added by middleware).

## 3. WebSocket gateway

Endpoint: `/ws/lounges/{lounge_id}?sessionId=...` (optional `?token=...`). Handshake order in `gateway/handlers.py`: accept, `Origin` compared with `FRONTEND_ORIGIN` (absent `Origin` is allowed), token from subprotocol or query, JWT decode, `sessionId` pattern, then `authorise` (user exists, lounge exists and is not ended, caller is a member, not removed, room not full). Close codes: 4401, 4403, 4409, 4410, 1008.

Per message (`GatewayService.handle_message`): parse and validate (Pydantic, `extra=forbid`, `strict`, 16 KiB cap), caller must be in the room, token expiry checked except for `ping` and `auth.refresh`, **permission checked per event** against `EVENT_PERMISSIONS`, duplicate `clientMsgId` acknowledged without re-running, queue-changing events refused while the room is frozen.

| Event (client to server) | Minimum role | Payload limits | Rate limit |
|---|---|---|---|
| `lounge.sync.ping` | listener | `clientSentAt`, `rttMs` | none seen |
| `lounge.auth.refresh` | listener | `accessToken` 10 to 4096 chars | none seen |
| `lounge.queue.vote` | listener | `entryId` 64 | 10 per 5 s per user |
| `lounge.queue.add` | co-DJ | `trackId` `^t_\d{1,12}$` | none seen |
| `lounge.queue.promote`, `lounge.queue.remove` | co-DJ | `entryId` | none seen |
| `lounge.segue.approve`, `lounge.segue.reject` | co-DJ | `selectedTrackId` | none seen |
| `lounge.chat.send` | listener | `body` 1 to 2000 | 5 per 5 s per user |
| `lounge.chat.typing` | listener | flag | 5 per 5 s |
| `lounge.chat.react` | listener | `messageId` 64, `emoji` 8 | 10 per 5 s (shared with energy vote) |
| `lounge.energy.vote` | listener | direction | 10 per 5 s (shared) |
| `lounge.track.like` | listener | `trackId` | none seen |
| `lounge.soundclash.submit` | listener | `trackId` | none seen |
| `lounge.soundclash.vote` | listener | `battleId`, `trackId` | none seen |
| `lounge.soundclash.open` | co-DJ | `durationSeconds` 15 to 300 | none seen |
| `lounge.soundclash.force_resolve` | co-DJ | `battleId` | none seen |
| `lounge.soundclash.tiebreak` | host | `battleId`, `trackId` | none seen |
| `lounge.ai.ask` | listener | `question` 1 to 1000 | 5 per 60 s per user |
| `lounge.mod.mute`, `.remove`, `.lock`, `.transfer_host`, `.set_co_dj` | host | `userId` 64 | none seen |

Outbound queue per socket: 256 messages (`WS_QUEUE_LIMIT`); a slow client is closed.

## 4. Where untrusted input enters

| Input | Entry | Treatment seen while mapping |
|---|---|---|
| Chat body, AI question, display name, vibe, track title and artist, bio, timeline text | REST bodies and WebSocket frames | `sanitize_text` / `sanitize_line` (nh3 with no tags, entities decoded back, control characters removed) in services |
| Track search (`q`, filters, `cursor`) | `GET /tracks` | SQLAlchemy expressions; cursor is base64 of a track id |
| Chat history paging (`before`) | `GET /lounges/{id}/chat` | **lead:** confirm parsing and bound parameters |
| Invite code | `POST /lounges/join` | rate limited per user; **lead:** keyspace |
| Uploaded audio and cover files | multipart | magic-byte sniff, size cap, server-made name |
| Timeline text and artist bio | Admin API | later retrieved into the model prompt (stored prompt-injection path) |
| Model output | provider response | JSON schema + grounding checks, template fallback; broadcast to the room as text |
| JWT, refresh cookie, `sessionId`, `Origin` header | headers, cookies, query | HS256 pinned, `exp` and `iat` and `sub` and `jti` required; cookie `HttpOnly` |

## 5. Database writes

Single Postgres role from `DATABASE_URL`; all writes through SQLAlchemy.

- Direct, in request handlers: users and refresh tokens (`services/auth.py`), lounges and participants (`services/lounges.py`), tracks, timeline events, interactions (`services/tracks.py`).
- Batched, from the gateway: queue events, chat messages, reactions, sentiment, battle rows (`persistence/batch_writer.py`), flushed every 1 s or 50 events. No write per vote or per sentiment tick.
- Seed script (`scripts/seed.py`), run by an operator, not exposed over HTTP.

## 6. Outbound calls

- **One:** `POST {LLM endpoint}/chat/completions` with `Authorization: Bearer <LLM_API_KEY>` from `ai_dj/llm.py` (httpx, 2.5 s timeout, no retries, 429 back-off). The key is held in a `SecretStr`, passed to the client at start-up, and is never sent to the browser.
- No other outbound HTTP from the app. No subprocess, `eval`, `exec`, pickle or YAML loading was found in `backend/app`.

## 7. File writes and file serving

- Writes: `media/tracks/{trackId}.{ogg|wav|mp3}` and `media/covers/{trackId}.{png|jpg|webp}`, via a temp file and `os.replace`, name from the track id only. The only file write found in `backend/app`.
- Serves: `/media` mount (public, no auth, no directory listing configured). **lead:** traversal, listing and content types.
- Seed and training scripts read `backend/data/` and write nothing outside `media/`.

## 8. Configuration and deployment surface

- `docker-compose.yml` (development): Postgres published on `127.0.0.1` only; API and Vite on `127.0.0.1`; backend runs with `--reload` and the source mounted; **leads:** the backend image has no `USER` (runs as root), the app connects with the Postgres bootstrap user (a superuser) and the compose file passes the whole `.env` to the container (`env_file`), including `FREE_LLM_API_KEY`, a second copy of the Gemini key that no code reads.
- CORS: one origin from `FRONTEND_ORIGIN`, credentials allowed, methods and headers listed. Response headers added by the app: `X-Request-ID`, `X-Content-Type-Options`. **lead:** no CSP, `X-Frame-Options`, `Referrer-Policy` or `Permissions-Policy` seen on API or on the Vite page; `frontend/index.html` has no CSP meta tag.
- Secrets: `.env` holds 26 variables; no Anthropic variable remains. `JWT_SECRET` must be 32 bytes or more and not the placeholder (validator), held as `SecretStr`. `.env` is git-ignored; `.env.example` is placeholders.
- Frontend: access token in memory, `sessionStorage` used by the WebSocket client (**lead:** confirm what it stores), no `dangerouslySetInnerHTML`, `innerHTML`, `eval` or `new Function` outside tests.
- `/docs` and `/openapi.json` are the FastAPI defaults (**lead:** reachable?).

## 9. Enhancements added since the last audit baseline (priority for this audit)

| Change | Decision | What it adds to the surface |
|---|---|---|
| Admin cover upload and removal | D-75 | Two admin routes, a file write under `media/covers`, a public static path, an image content check, a client-side resize, migration `0002`, `coverUrl` in room snapshots |
| Photograph covers and page photographs | D-74 | 65 static images in `frontend/public`, credits data, a loader that requests image URLs (uploaded covers are requested cross-origin from the API) |
| Gemini through an OpenAI-compatible client, Claude removed | D-73 | One outbound HTTPS call with a bearer key, new `LLM_*` settings, 429 back-off, a duplicate `FREE_LLM_*` pair left in the local `.env` |
| Track deletion | D-72 | Destructive admin route, file removal, cascade on likes and plays, conflict rule for used tracks |
| Admin track and audio forms | D-68 | Admin routes for create, edit, audio |
| Every-control-works work (library, track page, liked, profile, settings) | D-71 | `PATCH /users/me`, lounge settings, likes routes |
| Motion upgrade, lounge journey, transitions | D-69, D-72 | Frontend only; no new server input |

## 10. Existing security controls to test, not assume

Roles: listener, co-DJ, host, admin (global admin outranks lounge roles). `scripts/rbac_matrix.py` (140 cells) and `tests/integration/test_route_audit_and_rbac.py` exist; this audit re-derives access from the code and tests them again rather than trusting them.
