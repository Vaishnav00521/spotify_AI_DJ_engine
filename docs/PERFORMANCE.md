# Performance

Every figure here comes from a script in `backend/scripts/`, and its raw output is in `docs/evidence/`. Nothing is estimated.

**Read this first.** Every run was on one Windows 11 laptop under Docker Desktop (WSL2). Client and server shared the machine, and the load-test clients were one asyncio loop. Network time was about zero, so these are **best-case** figures that show the server's own cost. They say nothing about the public internet, a slow phone or a hosted deployment. Re-run the scripts on the target machine before quoting them as a capacity claim.

---

## 1. Summary against the PRD targets

| ID | Target | Measured | Verdict | Evidence |
|---|---|---|---|---|
| NFR-P1 | API P95 < 200 ms (non-AI) | Worst endpoint 12.9 ms (dashboard); 11 endpoints, 500 requests each, 0 errors | Met | `api_latency.txt` |
| NFR-P3 / KPI-1 | Queue sync drift < 100 ms | 50 clients: drift P95 2.7 ms (max 3.2). 10 clients: P95 0.5 ms | Met on one machine | `load_test.txt` |
| NFR-P4 | Fan-out < 500 ms at design capacity | 50 clients: vote reaches the last client P95 4.0 ms (max 4.7) | Met on one machine | `load_test.txt` |
| KPI-3 | 50 concurrent participants in one lounge | 50 sockets in one lounge, 50 simultaneous votes converge to one identical queue in 94 ms; `slowClosed` 0 | Met | `load_test.txt` |
| NFR-P5 | No single-room assumption | 5 lounges × 10 clients at once: 0 foreign events, each lounge ends on its own identical queue | Met | `load_test.txt` |
| Snapshot | Late join < 2 s | 8.9 ms to receive the snapshot among 49 others (worst connect-to-snapshot while 50 joined: 35 ms) | Met | `load_test.txt` |
| NFR-P2 / KPI-2 | AI transition P95 < 3 s | **Live model (Gemini, D-73):** 6 lounges, median 612 ms, P95 900 ms, 6 of 6 written by the model; 30 direct calls, median 589 ms, max 881 ms. Earlier template path: 8 lounges, P95 1.7 ms | **Met on one machine, free tier** | `live_llm_gemini.txt`, `transition_latency.txt` |

---

## 2. Queue sync drift and fan-out

`scripts/load_test.py` creates 50 throwaway users directly in the database, signs their tokens with the app's own function, opens real WebSocket connections, and removes the users and lounges at the end. It makes no use of the registration endpoint, which is rate limited.

**How drift is measured.** Every client records when it receives each `stateVersion`. Drift for that version is the latest arrival minus the earliest. All clients run in one process and share one clock, which is what makes the subtraction valid. "Fan-out" is the time from a client sending a vote to the last client holding the update.

| Run | Fan-out median / P95 / max | Drift median / P95 / max | Other |
|---|---|---|---|
| 1 lounge, 10 clients | 1.4 / 2.0 / 2.2 ms | 0.3 / 0.5 / 1.3 ms | Simultaneous votes converge in 11 ms |
| 1 lounge, 50 clients | 2.8 / 4.0 / 4.7 ms | 1.7 / 2.7 / 3.2 ms | Simultaneous votes converge in 94 ms |
| 5 lounges × 10 clients | all 50 votes delivered inside the 1 s wait | not separated per lounge | 0 foreign events |

The load test passed 10 of 10 checks.

**What the figures do not show.**
- Network latency and jitter. Over a real network, drift is bounded by the slowest client's link, which the server cannot change.
- Client rendering time. The test stops at "the message arrived".
- Browser tabs. They were Python clients, not browsers.
- Sustained load. Each run lasts seconds. There is no soak test, and no run above 50 sockets.
- Chat bursts and battles at 50 clients. The votes are measured; a chat burst at the same time is not part of this script.

---

## 3. API latency

`scripts/api_latency.py`: one caller, 500 sequential requests per endpoint, seeded host account. Milliseconds.

| Endpoint | P50 | P95 | P99 | Max | Errors |
|---|---|---|---|---|---|
| GET /health | 2.5 | 3.1 | 5.3 | 8.7 | 0 |
| GET /users/me | 3.8 | 4.8 | 7.1 | 14.6 | 0 |
| GET /users/me/dashboard | 9.0 | 12.9 | 16.8 | 21.9 | 0 |
| GET /tracks?limit=50 | 4.9 | 5.9 | 9.5 | 11.1 | 0 |
| GET /tracks/{id} | 3.8 | 4.8 | 6.5 | 10.6 | 0 |
| GET /tracks/{id}/acoustic-profile | 4.5 | 5.6 | 7.7 | 18.2 | 0 |
| GET /lounges/{id} | 5.4 | 8.2 | 9.7 | 10.5 | 0 |
| GET /lounges/{id}/queue | 4.6 | 5.5 | 6.6 | 8.9 | 0 |
| GET /lounges/{id}/chat | 5.2 | 6.0 | 8.0 | 21.3 | 0 |
| GET /analytics/lounges/{id} | 5.3 | 8.0 | 9.7 | 20.0 | 0 |
| GET /recommendations/me | 4.3 | 6.3 | 9.2 | 22.6 | 0 |

This is not a throughput test. Concurrent callers were not measured.

The AI segue endpoint has only **20 samples** because it is limited to 20 calls a minute per user by design. Its median is 5.4 ms, and one first call took 563 ms (a refused Claude call before the template fallback). Twenty samples cannot support a P95.

---

## 4. AI transition latency (KPI-2)

**Live model, measured 2026-12-19 (D-73).** The same script on six lounges with Gemini (`gemini-3.5-flash-lite`, free tier) answering through the app's own client:

| Samples | Median | P95 | Max | Written by the model |
|---|---|---|---|---|
| 6 lounges | 612 ms | 900 ms | 900 ms | **6 of 6** |
| 30 direct calls (`live_llm_check`, spaced 6.5 s apart) | 589 ms | not computed | 881 ms | 28 of 30 (the other 2 were refused by the app's own checks: an invalid reply and a line over the word limit) |

This meets the 3 s target with a large margin. Limits: six lounges is a small sample; the free tier allows few requests a minute, so a busy deployment would hit it, and the app then uses templates until the limit lapses (it never waits); one machine; no stress at the rate a larger room would produce. Output: `docs/evidence/live_llm_gemini.txt`.

**Earlier measurement, template path only** (kept as history; at that time Claude was the planned provider and the account had no credit):

`scripts/transition_latency.py` starts 8 lounges at once on the shortest tracks (90–99 s) and measures, per lounge, the time from the `lounge.nowplaying.update` that sets `phase: "outro"` to the `lounge.ai.dj_announcement` reaching a client.

| Samples | Median | P95 | Max | Written by the model |
|---|---|---|---|---|
| 8 | 0.5 ms | 1.7 ms | 1.7 ms | **0 of 8** |

**This is the template path.** The Anthropic account had no credit, so every call was refused with HTTP 400 (billing) and the app fell back to a template (D-44). The figure shows the gateway's own decide-and-announce path is fast. It says **nothing about how long a real Claude response takes**, which will dominate in practice: the client uses an explicit timeout (`LLM_TIMEOUT_SECONDS`, default 2.5 s), and a call that exceeds it falls back to the template. By design the line is therefore never later than that timeout plus the template time, which is under the 3 s target. That bound comes from the code and the setting, not from a measurement of real Claude calls.

Task 4.5 (at least 30 live calls, P50/P95 and the model-versus-template share) is done with Gemini, not Claude (D-73): see the table above.

---

## 5. Design choices that keep these figures low

- One room state per lounge in memory behind one lock; broadcast after the lock is released; no database or model call while holding it.
- Votes and sentiment ticks are batched and written in the background, not one write each.
- A client gets a full snapshot after every queue change, so it never needs to merge diffs.
- One Uvicorn worker, so a lounge's state exists in exactly one process. This is also the capacity ceiling: more worker processes would need shared state, which is out of scope (see ARCHITECTURE.md).

---

## 6. How to reproduce

```powershell
docker compose up -d
docker compose exec -T backend python -m scripts.load_test
docker compose exec -T backend python -m scripts.api_latency
docker compose exec -T backend python -m scripts.transition_latency 8
```

Do not edit backend files while one of these runs: the dev server reloads and drops the sockets.
