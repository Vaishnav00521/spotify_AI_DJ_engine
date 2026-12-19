# Debugging

Find the symptom, check the likely causes in order.

**Status:** written before the code, from the design and known behaviour of the tools. Add real problems and fixes as they come up; use the [template](#9-adding-an-entry) at the end.

---

## 1. First five checks

```powershell
docker compose ps                                        # everything up and healthy?
docker compose logs --tail 100 backend                   # any errors?
curl.exe http://localhost:8000/api/v1/health             # API and database
curl.exe http://localhost:8000/api/v1/health/gateway     # rooms, sockets, tick age
docker compose exec db psql -U aidj -d aidj              # look at the data
```

In PowerShell use `curl.exe`, so you get the real curl on every version.

**Reading gateway health**

| Field | Healthy | If not |
|---|---|---|
| `lastTickAgeMs` | Under 1000 | Event loop blocked, or the tick task died |
| `eventBufferDepth` | Near 0, brief peaks | Database writes failing |
| `sockets` | About the number of open tabs | Connections not being cleaned up |

### Following one lounge

Every log line carries `correlation_id`:

```powershell
docker compose logs backend --no-log-prefix | Select-String "lg_77120"
```

Set `LOG_LEVEL=DEBUG` for more detail. Do not share debug logs publicly.

---

## 2. Starting up

| Symptom | Likely cause | Fix |
|---|---|---|
| `failed to connect to the docker API … dockerDesktopLinuxEngine` | Docker Desktop is not running | Start it and wait until it is ready |
| `port is already allocated`, or `bind: An attempt was made to access a socket in a way forbidden by its access permissions` | 5432, 8000 or 5173 already in use, often by a local PostgreSQL | `Get-NetTCPConnection -State Listen -LocalPort 5432` shows the owner. For the database set `DB_HOST_PORT` (and the port in `TEST_DATABASE_URL`); for others, stop that program |
| Backend health is `degraded` when run on the host | `DATABASE_URL` still uses the Docker hostname `db` | Use `localhost` and `DB_HOST_PORT` in `DATABASE_URL` for host runs |
| Backend exits: `JWT_SECRET` error | Missing, short or still the placeholder | Generate one ([SETUP.md](SETUP.md#2-quick-start-with-docker)) |
| `password authentication failed` | Password changed after the volume was created; Postgres only reads it the first time | Restore the old password, or `docker compose down -v`, which **deletes the data** |
| `Connection refused` to `db` | Running outside Docker with host `db` | Use `localhost` in `DATABASE_URL` |
| Container script `not found` though it exists | Windows line endings | Convert to LF; check `.gitattributes` |
| `relation "…" does not exist` | Migrations not applied | `alembic upgrade head` |
| App refuses `WEB_CONCURRENCY` > 1 | Intended | Run one worker |

---

## 3. Authentication

| Symptom | Likely cause | Fix |
|---|---|---|
| Signed out on every page refresh | Refresh cookie not stored or sent | Use `localhost` for both app and API, not `127.0.0.1` for one of them. Requests need `credentials: "include"` |
| Signed out at random with two tabs | Both refreshed at once, seen as token reuse | Check the cross-tab refresh lock |
| CORS error in the console | `FRONTEND_ORIGIN` differs from the address bar | Match scheme, host and port exactly |
| CORS error, but the server log shows 500 | The real problem is the 500 | Fix the server error |
| 403 as Host | You are Host of a different lounge, or were replaced after a disconnect | Check `loungeRole` in `GET /lounges/{id}` |

---

## 4. WebSocket and sync

In browser DevTools: **Network → WS → Messages** shows every event.

| Symptom | Likely cause | Fix |
|---|---|---|
| Close code **1006**, no reason | Rejected before being accepted, or the server crashed | Server must accept, then close with 44xx; check the logs |
| Close **4401** | Token expired | Refresh, then reconnect |
| Close **4403** / **4409** / **4410** | Not a participant or locked / full / ended | Expected; show the message |
| Close **1013** repeatedly | Client reads too slowly | Look for slow rendering on each message |
| Connects, then closes at once in Chrome | Server did not return the `bearer` subprotocol | Pass `subprotocol="bearer"` to `accept()` |
| Host controls stop after 15 minutes | Token expired on an open socket | Client must send `lounge.auth.refresh` |
| **Two clients show different orders** | Compare `stateVersion` in both | Same version, different order: the client is sorting. Different version: an update was missed or ignored |
| Vote flickers back | Server refused it | Look for `lounge.error` with the same `clientMsgId` |
| Order does not change while votes do | Room frozen: Host disconnected | Expected; see the banner |
| `joined` shown twice | `sessionId` not reused | Check `sessionStorage` |
| Works with one tab, fails with several | More than one worker | Run one worker |
| Everything freezes briefly | Blocking call on the event loop | See §7 |

---

## 5. AI DJ

| Symptom | Likely cause | Fix |
|---|---|---|
| Always `generator: "template"` | No credential in the **container**, or calls failing | Check the start-up log line (`llm_enabled`, `provider`, `model`) with `docker compose logs backend`; after editing `.env`, run `docker compose up -d --force-recreate backend`; look for `llm_fallback` in the logs |
| Key added but nothing changed | Containers read `.env` when created | `docker compose up -d backend` recreates it; `restart` does not |
| API 400 on `tool_choice` | Forced tool use on Sonnet 5.5 | Use structured outputs |
| API 400 on `thinking` | `disabled` sent to a model that rejects it | Use `request_options(model)` in `llm.py` |
| API 400 on `temperature` | Sampling settings are not supported | Remove them |
| `stop_reason: "max_tokens"` | Thinking used up the limit | Disable thinking where allowed, or raise the limit |
| Takes about 7 s before falling back | SDK retries | `max_retries=0` |
| `AttributeError` reading the reply | First block is thinking, not text | Select the block with `type == "text"` |
| "I don't have anything on that" for a fair question | Retrieval score below threshold | Log the scores; add a synonym or a note. Lower the threshold only after re-running the sample questions |
| Banter mentions something untrue | Grounding failure | Save the input and output, add it to the grounding review, tighten the prompt |
| **Segue looks wrong** | Check `selectionSource` | `host_override` and `battle` are people's choices. For `ai`, read `matchReason` and `rejectedCandidates` |
| `NO_VALID_SEGUE` often | Tolerance very tight, or few compatible tracks | Raise tolerance (maximum 8%) or add tracks near that key |
| Votes are highest but it wasn't chosen | Votes pick the top 5; the score picks from them | Expected (D-05) |

Try a decision without affecting a room: `POST /lounges/{id}/ai/segue`. It changes nothing.

---

## 6. Sentiment, battles, analytics, recommendations

| Symptom | Likely cause | Fix |
|---|---|---|
| Mood stuck at 0.5 | No messages in 60 s, or all neutral | Check `sampleSize` |
| Slang scored wrongly | Not in the lexicon | Add it, then re-run the evaluation on the **dev** split |
| Burst barely moves the score | Busy room dilutes it | Expected; see [the maths](FEATURE_DEVELOPMENT.md#7-sentiment-fr-22-ac-23-kpi-4) |
| Cannot open a battle | Under 2 eligible tracks, or too near the outro | The error code says which |
| Entry refused | Breaks a tempo or key rule | Expected; the message says which |
| Analytics off for a live room | Up to 1 s of events still buffered | Expected; check again after ending |
| Analytics off for an ended room | Summary written before the final flush | Compare with the query below |
| Recommendations do not change | Model not retrained | Retrain as Admin, or wait 10 minutes; check `modelVersion` |

```sql
-- What really happened in a lounge
SELECT type, count(*) FROM queue_events WHERE lounge_id = 'lg_77120' GROUP BY type ORDER BY 2 DESC;

-- Did any AI choice have a suspicious match reason?
SELECT payload->>'fromTrackId' AS from_track, payload->>'toTrackId' AS to_track, payload->'matchReason' AS reason
FROM queue_events
WHERE type = 'segue' AND payload->>'selectionSource' = 'ai' AND lounge_id = 'lg_77120' ORDER BY ts;
```

---

## 7. Performance

**Blocked event loop.** Symptoms: every room pauses, `lastTickAgeMs` rises. Run the backend with `PYTHONASYNCIODEBUG=1`; it logs callbacks slower than 100 ms. Usual causes: bcrypt, model training or file reading on the loop; a synchronous HTTP client; `time.sleep`. Move the work to `asyncio.to_thread`.

**High drift.** Check in this order: a slow callback; I/O while holding the room lock; a send awaited inside the broadcast; the load-test client itself being overloaded.

**Slow API.** Turn on SQL logging in development and look for repeated queries, then use `EXPLAIN ANALYZE`.

---

## 8. Frontend and tests

| Symptom | Likely cause | Fix |
|---|---|---|
| No sound | Browser blocks autoplay | Click "Join audio" |
| Audio 404 | Files not generated | `python -m scripts.generate_audio` |
| Progress bar out by seconds | Clock offset not applied | Use the ping/pong estimate, not the local clock |
| `npm install` peer dependency error on React | `react-router` v8 installed | Use `react-router@7` |
| Environment change ignored | Vite reads `VITE_*` at start | Restart the dev server |
| Test passes alone, fails in the suite | Shared state: room registry, rate limiter, database rows | Reset in fixtures |
| Test fails sometimes | Real time or unseeded randomness | Inject the clock; wait for an event, not a delay |
| "Future attached to a different loop" | Database engine shared across event loops | Create the engine in a fixture with matching scope |

---

## 9. Adding an entry

```markdown
### <What you saw, including the exact error text>
**Cause:** …
**Fix:** …
**How it was confirmed:** …
**Prevented by:** <test name, or "nothing yet">
```

Fix a bug by writing a test that fails because of it first.
