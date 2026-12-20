# Implementation Plan

The working plan for building AI DJ Studio: what gets built in which order, what each phase must prove, and the decisions already taken. Requirement IDs (`FR-`, `AC-`, `KPI-`) are defined in [PRD.md](PRD.md).

**Status:** Phase 4 complete (checkpoint reported 2026-12-17), with two measured targets missed (sentiment accuracy, D-53; Precision@5, D-58) and two gaps recorded: no person's browser walkthrough, and the recording (owner). Claude was removed and the language model moved to Gemini (D-73), which closed the earlier gaps of an unverified live call and template-only AI latency. The build plan is finished; what remains is listed in `docs/RETROSPECTIVE.md` and `docs/TEST_REPORT.md` section 5.

**Contents:** [1 Approach](#1-approach) · [2 Open questions](#2-questions-for-the-project-owner) · [3 Decision register](#3-decision-register) · [4 Phases](#4-phases) · [5 Dependencies](#5-build-order-and-dependencies) · [6 Traceability](#6-requirement-traceability) · [7 Risks](#7-risks) · [8 Scope cuts](#8-scope-cut-order) · [9 Definition of Done](#9-definition-of-done)

---

## 1. Approach

- **Vertical slices.** First slice: register → create lounge → join from a second browser → vote → both queues reorder. Everything else is added to that.
- **Rules before plumbing.** The matcher, queue state machine, sentiment scorer and battle resolver are pure modules with full unit tests before any socket calls them.
- **One phase at a time.** Each phase ends with a checkpoint report (what was built, commands run, pasted test output, what is not done, deviations, next steps). The next phase starts only when the owner says "continue".
- **Effort follows the rubric.** Epic 2 (30%) and Epic 1 (25%) come first. Epic 3 (10%) is kept deliberately simple.

Phases map one-to-one to the PRD's weeks. Phase 0 is a short bootstrap at the start of Week 1.

---

## 2. Questions for the Project Owner

Work can start without answers: the default applies until you say otherwise.

| # | Question | Default |
|---|---|---|
| Q1 | May a Host *loosen* BPM tolerance above 8%? PRD §5.1 makes it configurable, but §6.2 makes ±8% a hard rule. | No. Hosts can tighten to 1–8%, never loosen (D-04) |
| Q2 | Is it acceptable to use structured outputs instead of the forced tool call in the build prompt? | Yes (D-01) |
| Q3 | Is a 60-track catalogue acceptable, rather than 15? The recommender KPI is not meaningful with 15. | Yes (D-14) |
| Q4 | Which Git host and repository name should be used for the remote? | Local Git only until you provide one |
| Q5 | Will you review the sentiment labels yourself? The PRD requires a *manually* labelled set. | Yes. Labels stay marked "draft" until you do |

**Only you can do these:** create a Gemini (or other provider) key and put it in `.env` as `LLM_API_KEY`; start Docker Desktop; review `sentiment_labeled.csv`; record the walkthrough.

---

## 3. Decision Register

Choices made while reconciling the PRD with the build prompt. In Phase 0 these become ADR entries in `docs/DECISIONS.md` (Context → Decision → Consequences), which is then the live log.

### 3.1 Corrections: following the source text literally would fail

| ID | Issue | Decision |
|---|---|---|
| **D-01** | The build prompt forces a tool call (`tool_choice`) with `max_tokens` around 120 and a 2.5 s timeout. Claude Sonnet 5.5, its suggested Q&A model, rejects forced `tool_choice` with a 400. Claude Haiku 5.5 thinks by default, and thinking counts towards `max_tokens`, so small caps truncate. The SDK also retries twice by default, so a 2.5 s timeout could take over 7.5 s. | Use structured outputs (`output_config.format`) for both calls, `max_tokens` 400 for transitions and 1024 for Q&A, thinking disabled for Haiku transitions, and `max_retries=0`. See [INTEGRATIONS.md](INTEGRATIONS.md#1-anthropic-claude-api) |
| **D-10** | The prompt asks for WebSocket close codes 4401/4403/4409 at handshake. Closing *before* accepting makes the server answer HTTP 403, and the browser only sees code 1006. | Validate the token, then `accept()` and immediately `close(44xx)` on failure. No room data is sent first |
| **D-11** | Access tokens last 15 minutes and are re-validated on sensitive actions, so a Host in a long session would lose their controls. | Add a client event, `lounge.auth.refresh`, that swaps in a new token on the open socket |
| **D-14** | KPI-6 (Precision@5 ≥ 0.6) with 15 tracks is close to meaningless: with 5 relevant items among about 10 unseen tracks, random picks already score about 0.5. It also needs at least 5 held-out items per user, or 1.0 is unreachable. | 60 tracks (15 hand-authored "hero" tracks, 45 generated), hold out 5 positives per user, and always report random and popularity baselines beside the result |
| **D-16** | Current React Router (v8) needs React 19.2+, but the stack specifies React 18. | Pin `react-router@7` |
| **D-21** | `bleach` is deprecated. | Use `nh3`, which the prompt already allows |

### 3.2 Gaps: behaviour the source documents leave undefined

| ID | Question | Decision |
|---|---|---|
| **D-04** | Can tolerance break the hard rule? | `bpm_tolerance_pct` is limited to 1–8 by a database CHECK and by Pydantic |
| **D-05** | Votes order the queue, but the AI also picks the next track. Who wins? | Fixed precedence at the outro: (1) battle winner, (2) Host/Co-DJ pin, (3) AI choice from the top 5 of Next Up, (4) AI choice from the rest of Next Up, (5) AI choice from the catalogue. Votes decide *who is considered*; the score decides *who is chosen* |
| **D-06** | What if a battle is still open when the track changes? Eligibility was judged against the old track. | `closesAt` is limited to at least 10 s before the outro window. A battle cannot open with less than 25 s left before the outro |
| **D-07** | The current Next Up #1 is automatically a candidate. What if it clashes with Now Playing? | It must pass the same rules. If it fails, it is left out and the battle needs 2 eligible challengers |
| **D-08** | What exactly freezes when the Host drops? | *User-initiated* queue mutations. System actions (track advance, AI segue, timed battle close) continue, because playback keeps running. Votes are counted but reordering waits |
| **D-09** | What if nobody approves a pending segue? | It is auto-approved at track end and logged with `approvedBy: "timeout"`, so the room never goes silent |
| **D-19** | "Sentiment slope over the last 3 windows" has no formula. | Three consecutive 20 s buckets; `trend = clamp(2 × (mean(newest) − mean(oldest)), −1, 1)`; 0 if either bucket is empty |
| **D-23** | Does `POST /ai/segue` change the queue? | No. It is a read-only decision. Only the room's tick loop advances playback |
| **D-24** | What role does a returning original Host get after someone was promoted? | Co-DJ. The new Host can transfer the role back |

### 3.3 Design choices

| ID | Choice | Why |
|---|---|---|
| **D-02** | Document names follow the owner's 15-file list: `API.md` replaces `API_REFERENCE.md`, `DATABASE.md` replaces `SCHEMA.md`, and this file replaces `PLAN.md`. | One canonical file per topic |
| **D-03** | Host and Co-DJ are roles *per lounge*. Only `admin` is global, and seeded accounts get Host/Co-DJ from a demo lounge. | A global `host` value combined with "higher of the two roles" would make that user Host of every room |
| **D-12** | Broadcasting under the room lock only places messages on per-connection queues. A writer task per socket does the sending. | One slow client cannot stall the room |
| **D-13** | Queue rows are written behind: changed rooms are saved once per flush, however many votes occurred. | Satisfies "never write per vote" and still allows recovery after a restart |
| **D-15** | 300 labelled messages (the minimum is 200), giving 90 test rows. | At 85% accuracy, 60 test rows give about ±9 points of uncertainty; 90 give about ±7 |
| **D-17** | Timeline items include their `id` in the acoustic-profile response. | Otherwise clients cannot resolve `sourceEvents` citations. Additive to the PRD shape |
| **D-18** | Extra `queue_events` types: `energyVote`, `reaction`, `session`. | These feed sentiment and session duration, so analytics cannot reconcile without them |
| **D-20** | The refresh token lives in an `httpOnly`, `SameSite=Strict` cookie; the access token is held in memory only. | Script injection cannot read the long-lived credential |
| **D-22** | `Makefile` plus an equivalent `tasks.ps1`. | `make` is not available on the development machine (Windows) |
| **D-25** | Passwords are limited to 72 UTF-8 bytes. | bcrypt's input limit; reject clearly rather than truncate or crash |
| **D-26** | Containers use Python 3.12. Host-run development may use 3.12 or later. | Matches the spec. The dependency set also resolves on the Python 3.14 installed here |

---

## 4. Phases

Each task lists the files it touches and how it is proved. Feature-level design is in [FEATURE_DEVELOPMENT.md](FEATURE_DEVELOPMENT.md).

### Phase 0: Bootstrap

| # | Task | Proof |
|---|---|---|
| 0.1 | `git init`; commit `.gitignore` **first** (`.env`, `*.pem`, `node_modules`, `__pycache__`, `.venv`, `backend/media/`) | `git log --stat` shows it in the first commit |
| 0.2 | Add the source PDF and build prompt to `docs/`, if you are happy for them to be in the repo (the PDF is marked confidential) | Owner confirms |
| 0.3 | `docker-compose.yml` with `db` (Postgres 16 + healthcheck), `backend`, `frontend` | `docker compose up --build` starts all three |
| 0.4 | Backend skeleton: app factory, `config.py`, structlog, `/health`, ruff, pytest | `GET /api/v1/health` returns `{"status":"ok","db":"ok"}` |
| 0.5 | Frontend skeleton: Vite + React 18 + TS + Tailwind, design tokens, router | The page loads and shows API health |
| 0.6 | `.env.example` (placeholders only), `Makefile`, `tasks.ps1`, secret-scan pre-commit hook | A commit containing a fake key is refused |
| 0.7 | `docs/DECISIONS.md` seeded from §3 | File exists |

**Exit:** one command brings up the stack and health is green.

### Phase 1: Foundation (Week 1)

| # | Task | Key files | Proof |
|---|---|---|---|
| 1.1 | All models and the first migration, with constraints and indexes | `db/models.py`, `alembic/` | Upgrade, downgrade, upgrade runs cleanly; constraint tests pass |
| 1.2 | Auth: register, login, refresh with rotation and reuse detection, logout | `auth/`, `api/v1/auth.py` | `test_auth_flow.py` |
| 1.3 | RBAC dependencies: `require_admin`, `require_lounge_role` | `auth/rbac.py`, `auth/deps.py` | Parameterised role tests |
| 1.4 | Camelot parser and relations | `ai_dj/camelot.py` | `test_camelot.py` (24 codes, invalid codes, 12↔1 wrap) |
| 1.5 | Catalogue: 15 hero tracks, 45 generated | `data/tracks.json` | Validator confirms the chains and clash cases in [§4.1](#41-seed-chains) |
| 1.6 | Audio generator and BPM check | `scripts/generate_audio.py`, `verify_audio_features.py` | Output saved to `docs/evidence/audio_verification.txt` |
| 1.7 | Idempotent seed: four role accounts, demo lounge, 40 synthetic users, tracks | `scripts/seed.py` | Running twice leaves row counts unchanged |
| 1.8 | REST: tracks, acoustic profile, create/get/join lounge | `api/v1/tracks.py`, `lounges.py` | Contract tests against PRD payloads |
| 1.9 | Frontend: register/login, dashboard shell, create and join lounge | `pages/` | 87 component and client tests; live API smoke test of the same flow |

**Exit:** a user can register, create a lounge and join it by code from a second browser. Tests pass.

#### 4.1 Seed chains

Checked against the §6.2 rules. `t_2001`–`t_2004` are chosen to reproduce the PRD §7.3.3 example exactly.

| Purpose | Tracks (key @ BPM) |
|---|---|
| Chain 1 | 8A@124 (`t_2001`) → 9A@128 (`t_2003`) → 9B@126 → 10B@125 → 10A@122 |
| Chain 2, with wrap-around | 12A@84 → 1A@86 → 1B@82 → 12B@80 |
| Half-time and double-time | 5A@140 → 5A@70 (half) → 6A@72 → 6B@144 (double) |
| Key clash | `t_2002`: 3B@126 against 8A@124 |
| BPM clash | `t_2004`: 8A@140 against 8A@124 (12.9% off) |

With `t_2001` (energy 0.78), sentiment 0.72 and `t_2003` (energy 0.72), the engine must return `bpmDeltaPct: 3.2`, `camelotRelation: "adjacent"`, `energyFit: 0.81`, which is the PRD's example. This is the golden test for the endpoint.

### Phase 2: Real-Time Queue & AI DJ Core (Week 2)

| # | Task | Key files | Proof |
|---|---|---|---|
| 2.1 | Queue state machine (pure): ordering, pins, sparse positions, renumbering, snapshots | `gateway/queue_state_machine.py` | `test_queue_state_machine.py` |
| 2.2 | Room state, registry, per-room lock, `stateVersion` | `gateway/room_state.py` | Multi-room isolation test |
| 2.3 | Connection manager with bounded outbound queues | `gateway/connection_manager.py` | Slow-client test: others are unaffected |
| 2.4 | WS handshake auth, close codes, snapshot on join | `gateway/handlers.py` | 4401/4403/4409 tests; snapshot < 2 s |
| 2.5 | Votes, add, promote, remove → atomic broadcast | `gateway/handlers.py` | 10-client concurrent-vote test |
| 2.6 | Presence, ping/pong, 30 s reconnect resume | `gateway/` | No duplicate `joined` event |
| 2.7 | Host-disconnect state machine | `gateway/room_state.py` | Freeze → promote; freeze with no Co-DJ; return as Co-DJ |
| 2.8 | Playback clock, outro detection, track advance | `gateway/playback_clock.py` | Fake-clock tests |
| 2.9 | Batch writer and write-behind queue | `persistence/batch_writer.py` | 1,000 votes → bounded number of DB writes |
| 2.10 | Segue matcher and ranking | `ai_dj/matcher.py` | Boundary tests and the ≥ 1,000-case compliance test |
| 2.11 | Retrieval, LLM client, transitions, fallback, prefetch | `ai_dj/retrieval.py`, `llm.py`, `transitions.py` | `FakeLLM` tests; timeout → template |
| 2.12 | `POST /lounges/{id}/ai/segue` | `api/v1/ai.py` | Golden test above |
| 2.13 | Lounge console: Now Playing, Next Up, AI feed, WS client | `frontend/src/` | Two tabs stay in sync |

**Exit:** two tabs show the same queue reordering on votes, and the AI DJ advances through a full segue chain with grounded banter.

**As built (2026-12-17).** Every task above is done. The proof is in these places:

| Task | Evidence |
|---|---|
| 2.1, 2.10 | `tests/unit/test_queue_state_machine.py`, `test_matcher.py` (45 tests, including 1,200 random cases checked against an independent exact-fraction checker) |
| 2.2 to 2.7 | `tests/integration/test_gateway_connection.py` (54 tests), `test_gateway_playback.py` (30 tests, includes the host-disconnect machine) |
| 2.8 | `tests/unit/test_playback_clock.py` and the fake-clock playback tests |
| 2.9 | `tests/integration/test_batch_writer.py`: 1,000 events become 20 bulk inserts |
| 2.11 | `test_transitions.py`, `test_llm_client.py` (`FakeLLM`; timeout, refusal, billing and rate-limit cases) |
| 2.12 | `tests/integration/test_ai_segue_api.py`: the golden example from the PRD |
| 2.13 | `frontend/src/room/**` tests (86 new; 173 in all) and `docs/evidence/live_room_check.txt` (three real WebSocket clients, 17/17) |

**Not verified:** a live Claude response (the account has no credit, D-44), and listening to the audio stay in step across two browsers (the drift logic is unit-tested, but nobody has listened to it). Both are listed in the checkpoint report.

### Phase 3: Sentiment, Soundclash, Q&A, Dashboard (Week 3)

| # | Task | Key files | Proof |
|---|---|---|---|
| 3.1 | Message scorer: VADER + slang lexicon | `ai_dj/sentiment.py` | Lexicon, negation and emoji tests |
| 3.2 | 300 labelled messages, fixed 70/30 split, eval script | `data/sentiment_labeled.csv`, `scripts/sentiment_eval.py` | ≥ 85% on test, saved as evidence |
| 3.3 | Rolling aggregator, trend, energy votes, 2 s broadcast | `ai_dj/sentiment.py` | Burst test (AC-2.3) |
| 3.4 | Sentiment → energy fit, with the reason shown in the UI | `ai_dj/matcher.py`, UI | Same candidates, opposite mood → different choice |
| 3.5 | Soundclash: submit, open, vote, tally, tie, resolve, splice | `ai_dj/soundclash.py`, gateway | `test_soundclash.py`, WS battle test |
| 3.6 | Chat: typing, reactions, sanitising, rate limits | `gateway/handlers.py` | XSS payload stored as inert text |
| 3.7 | Grounded Q&A over WS and REST | `ai_dj/qa.py` | Citations are a subset of retrieved ids; no data → LLM not called |
| 3.8 | Moderation: mute, remove, lock, transfer, set Co-DJ | gateway | Role-denial tests |
| 3.9 | Interaction capture from live sessions | gateway → `interactions` | Rows appear after a track completes |
| 3.10 | Recommender: features, train, retrain endpoint and schedule, eval | `recommender/` | Precision@5 with baselines, saved as evidence |
| 3.11 | Analytics from `queue_events`; session summary at end | `api/v1/analytics.py` | Exact reconciliation test (AC-3.2) |
| 3.12 | UI: Soundclash stage, sentiment gauge, Q&A, dashboard, analytics, admin | `frontend/src/` | Walk through every page |

**Exit:** every functional requirement works. Sentiment accuracy and Precision@5 are measured and pasted into the checkpoint.

**Delivered (2026-12-17).** Backend 895 tests and frontend 260 (173 before this phase) pass. Evidence in `docs/evidence/`: `sentiment_eval.txt`, `qa_eval.txt`, `recommender_eval.txt`, `phase3_tests.txt`, `live_social_check.txt` (24/24 over real sockets).

| # | Result |
|---|---|
| 3.1–3.3 | `ai_dj/lexicon.py`, `sentiment.py`; 300 labelled messages (210 dev, 90 test). **Test accuracy 76.7%, below the 85% target (D-53); 83.3% on test and 78.7% on a fresh set after a learned scorer, still below (D-79).** Burst tests: `test_sentiment.py::TestBurst`, `test_gateway_social.py` |
| 3.4 | Sentiment feeds the matcher's energy target; `test_gateway_social.py` shows the same candidates and opposite moods choosing different tracks |
| 3.5 | `ai_dj/soundclash.py`, `gateway/clash.py`; 19 unit and 28 gateway tests (D-56) |
| 3.6 | `gateway/social.py`; chat sanitising, rate limits, typing, reactions allow-list; 27 gateway tests |
| 3.7 | `ai_dj/qa.py`, `gateway/ask.py`, `POST /lounges/{id}/ai/ask`; retrieval re-scored by topic coverage in Phase 4: fresh held-back set 45/50 = 90.0% against 36/50 = 72.0% for the first scoring (D-57, D-66) |
| 3.8 | Mute, remove, lock, transfer host, set Co-DJ, with role-denial tests |
| 3.9 | Interaction capture through the batch writer (D-55) |
| 3.10 | `app/recommender/`; hybrid Precision@5 0.543 [0.480, 0.611], **below the 0.6 target (D-58)**; an oracle on the same split scores 0.571, so no model reaches 0.6 here (D-80); baselines in `recommender_eval.txt` |
| 3.11 | `services/analytics.py`; the stored summary equals a fresh computation (AC-3.2) (D-59) |
| 3.12 | Chat, mood, Soundclash, Ask box, host menu, dashboard taste and suggestions, session summary, admin page (D-60). Component tests and a production build; **not walked through by eye in a browser** |

**Not verified:** a live Claude response (no credit, D-44; re-run on 2026-12-17 still `fallback=billing`), and any real-device listening or visual check of the new pages.

### Phase 4: Hardening, Load Testing & Documentation (Week 4)

| # | Task | Proof |
|---|---|---|
| 4.1 | Close test gaps: ≥ 80% coverage on `ai_dj/` and `gateway/` | Coverage report |
| 4.2 | `scripts/rbac_matrix.py`: every restricted action × 4 roles | 100% match, saved |
| 4.3 | `scripts/load_test.py`: 10 and 50 clients; 5 rooms × 10 | Drift, fan-out and snapshot numbers |
| 4.4 | `scripts/api_latency.py`: 500 requests per endpoint | P50/P95 table |
| 4.5 | Measure live AI transition latency over ≥ 30 calls (uses API credit) | P95, and the share served by the template |
| 4.6 | Security pass: full-history secret scan, CORS, input review | Checklist in [SECURITY.md](SECURITY.md#9-pre-release-checklist) |
| 4.7 | Postman collection with an RBAC-rejection folder | Runs clean |
| 4.8 | Bring all docs in line with the shipped system; write `PERFORMANCE.md`, `TEST_REPORT.md`, `RETROSPECTIVE.md` | Doc review |
| 4.9 | `scripts/demo_chat_burst.py` and a 5-minute demo script in the README | Dry run |
| 4.10 | Clean-clone test: follow only the README on a fresh checkout | System runs and the demo works |
| 4.11 | Record the walkthrough (owner) | EV-1 to EV-4 |

**Delivered (2026-12-17).** Backend 1010 tests and frontend 855 pass (1010 and 855 include the admin cover upload, D-75, 34 and 28 new; 827 includes the cover photographs, D-74, 44 new; 976 after the language model moved to Gemini, D-73, which replaced 49 tests with 29; 783 includes the lounge journey and transitions, D-72, 45 new; 996 includes 11 for deleting a track; 738 and 984 before them; the 738 includes the motion upgrade phases M1 to M7, D-69, and the functionality work, D-71, which added 99; it was 639 before that; it was 275 before them, 263 before the admin track and audio upload forms, D-68, and the backend was 901 before those forms; 896 before the Q&A re-scoring, D-66). Evidence in `docs/evidence/`.

| Task | What exists |
|---|---|
| 4.1 | `coverage.txt`: 95% on `ai_dj` + `gateway`, lowest module 86% |
| 4.2 | `scripts/rbac_matrix.py`: 140/140 cells (132 before the two cover rows, D-75; 128 before the delete-a-track row), signed-out 401s (`rbac_matrix.txt`) |
| 4.3 | `scripts/load_test.py`: 10/10 checks; 50 clients drift P95 2.7 ms, fan-out P95 4.0 ms (`load_test.txt`; one machine, best case, D-61) |
| 4.4 | `scripts/api_latency.py`: worst P95 12.9 ms over 11 endpoints; AI endpoint 20 samples only (`api_latency.txt`) |
| 4.5 | Done on Gemini after Claude was removed (D-73): 6 lounges, median 612 ms, P95 900 ms, 6 of 6 by the model; 30 direct calls, 28 live (`live_llm_gemini.txt`). The earlier template-path run (8 lounges, P95 1.7 ms, `transition_latency.txt`, D-62) is kept as history |
| 4.6 | `security_review.md`: 13/13 items, 0 secrets in 39-commit history, `npm audit` 0, `pip-audit` none; self-review |
| 4.7 | `docs/postman/`: Newman 46 requests, 55 assertions, 0 failed (`postman_run.txt`) |
| 4.8 | `PERFORMANCE.md`, `TEST_REPORT.md`, `RETROSPECTIVE.md`; TESTING, README, AGENTS, SETUP, DECISIONS (D-61 to D-64) brought in line |
| 4.9 | `scripts/demo_chat_burst.py` (`--code` joins an existing lounge) and the README demo; gauge below 0.5 within 8.4 s of the first complaint (`demo_chat_burst.txt`) |
| 4.10 | Clean clone at `9e6a6c4` ran end to end; one port-conflict doc gap fixed (`clean_clone.txt`, D-64) |
| 4.11 | **Owner's task, not done** |

**Not verified at the time of this checkpoint (since addressed on Gemini, D-73, except an independent reading of the lines):** a live Claude response and live-Claude latency, the grounding review of live outputs, a person's walkthrough of the pages (driven by two real headless Chrome windows and screenshot, `visual_check.md`; that pass found and fixed D-67; nobody listened to the audio, which was measured in step to within 11 ms), and macOS/Linux setup. The admin page has no track-creation or audio-upload form (the REST endpoints exist).

**Exit:** the Definition of Done is ticked, or each gap is explained.

---

## 5. Build Order and Dependencies

```mermaid
flowchart LR
    P0[Phase 0<br/>Scaffold] --> M[Models + migration]
    M --> A[Auth + RBAC]
    M --> S[Seed + audio]
    A --> L[Lounge REST]
    L --> G[WS gateway]
    Q[Queue state machine<br/>pure] --> G
    C[Camelot] --> X[Matcher<br/>pure]
    X --> T[Transitions]
    R[Retrieval + LLM] --> T
    R --> QA[Q&A]
    G --> PC[Playback clock]
    T --> PC
    G --> CH[Chat]
    CH --> SE[Sentiment]
    SE --> X
    X --> SC[Soundclash]
    G --> SC
    PC --> I[Interactions]
    I --> REC[Recommender]
    G --> EV[Event log]
    EV --> AN[Analytics]
    REC --> D[Dashboard]
    AN --> D
```

**Critical path:** models → auth → lounge → gateway → playback clock → AI segue. The queue state machine, matcher and sentiment scorer are pure, so they can be built at any time and make good work when something else is blocked.

---

## 6. Requirement Traceability

| Requirement | Tasks | Verified by |
|---|---|---|
| FR-1.1 | 1.8, 1.9, 2.4 | Join, capacity and lock tests |
| FR-1.2 | 2.1, 2.2, 3.5 | `test_queue_state_machine.py` |
| FR-1.3, AC-1.1, KPI-1 | 2.5, 4.3 | Load test drift |
| AC-1.2 | 2.5 | Concurrent-vote test |
| FR-1.4, FR-2.5, AC-2.4 | 3.5 | Battle flow test |
| FR-1.5 | 3.6 | Chat tests |
| FR-1.6, AC-1.3, NFR-R2 | 2.4, 2.6 | Snapshot and reconnect tests |
| FR-1.7 | 3.8 | Moderation tests |
| AC-1.4 | 2.7 | Host-disconnect tests |
| FR-2.1 | 1.5–1.7 | Seed validator |
| FR-2.2, AC-2.3 | 3.1, 3.3 | Burst test |
| KPI-4 | 3.2 | `sentiment_eval.txt` |
| FR-2.3, KPI-2, NFR-P2 | 2.11, 4.5 | Transition tests, live latency |
| AC-2.1, KPI-5 | 2.10 | Randomised compliance test |
| FR-2.4, AC-2.2 | 3.7 | Q&A grounding tests |
| FR-3.1 | 3.12 | Dashboard endpoint test |
| FR-3.2, AC-3.1, KPI-6 | 3.9, 3.10 | `recommender_eval.txt`, retrain test |
| FR-3.3, AC-3.2 | 3.11 | Reconciliation test |
| FR-3.4, AC-3.3 | 1.8, 3.12 | Validation tests |
| NFR-S1–S5 | 1.2, 1.3, 2.4, 3.6, 4.2, 4.6 | RBAC matrix, secret scan |
| NFR-P1, P3, P4, KPI-3 | 4.3, 4.4 | `PERFORMANCE.md` |
| NFR-P5 | 2.2, 4.3 | 5-room load test |
| NFR-R1, R3 | 0.4, 2.5, 2.11 | Log assertions, health endpoints |
| DEL-1 to DEL-8 | 0.1, 1.7, 4.7–4.10 | Final checklist |

---

## 7. Risks

| Risk | Impact | Response |
|---|---|---|
| Queue desync under concurrency | Fails the highest-visibility demo | One lock per room, full-zone snapshots, version gating, and the concurrent-vote test from the first day of Phase 2 |
| LLM slow, down, or no credential | Banter missing in the demo | Prefetch at outro start, 2.5 s timeout, deterministic template fallback. The app works fully without a key |
| Sentiment below 85% | Misses KPI-4 | Extend the lexicon from *dev split* errors only. If still short, report the real figure |
| Precision@5 below 0.6 | Misses KPI-6 | Tune the blend on the validation split only. Never tune the generator to fit the model |
| Server restart loses room state | Live rooms interrupted | Write-behind queue and rehydration on boot. Up to about 1 s of events can be lost; documented |
| Scope is large for one engineer | Late or untested work | Phase gates, and the cut order in §8 |
| Browser blocks audio autoplay | Silent demo | Explicit "Join audio" button |
| Windows line endings break container scripts | Container will not start | `.gitattributes` forces LF on `*.sh` |

---

## 8. Scope-Cut Order

If behind, cut from the top and record each cut in `docs/DECISIONS.md`:

1. Fewer tracks (60 → 30 → 15; 3 in a valid chain is the PRD floor). Below 30, report KPI-6 with a clear caveat.
2. Simpler recommender, still hybrid and still evaluated.
3. Fewer UI animations.
4. Fewer moderation actions.

**Never cut:** tests, segue-rule enforcement, RBAC, measured performance evidence, documentation.

---

## 9. Definition of Done

- [x] Register, login, JWT and refresh work; all four roles are represented and seeded
- [x] A Host creates a lounge, and the invite code or link lets a second session join
- [x] The queue stays in sync under concurrent votes and after reconnect; drift measured < 100 ms (2.7 ms at 50 clients, one machine)
- [x] Chat, typing, reactions, presence and resync work
- [x] Only rule-valid segues (randomised test at 100%); grounded banter with citations; Q&A answers or declines gracefully (grounding tested with `FakeLLM`; no live Claude output was reviewed; Q&A refuses questions with several unmatched words, D-66)
- [ ] Sentiment ≥ 85% on the test split and visibly shifts curation. **Missed: 76.7% (D-53); 83.3% / 78.7% after D-79.** The shift in curation is tested and shown live
- [x] Full Soundclash: submit → open → vote → resolve → splice → announce
- [x] The recommendation rail is personalised and updates after a retrain; Precision@5 reported with baselines (0.543, **below the 0.6 target**, D-58; the ceiling on this data is 0.571, D-80)
- [x] Dashboard, analytics (reconciled) and admin upload work on real data (seeded synthetic data; pages screenshot in headless Chrome, not walked through by a person)
- [x] RBAC enforced on REST and WS; matrix saved as evidence
- [x] All tests pass
- [x] Performance measured and recorded against targets (KPI-2 on the template path only, D-62)
- [x] Documentation complete; a clean clone works from the README alone (with the port note added after the test, D-64)
- [x] No secrets anywhere in Git history; commit history is incremental

### Documents produced during the build

These are evidence or logs, so they are written when there is something real to put in them.

| File | Phase |
|---|---|
| `docs/DECISIONS.md` | 0, then continuously |
| `docs/PERFORMANCE.md`, `docs/TEST_REPORT.md`, `docs/RETROSPECTIVE.md` | 4 |
| `docs/evidence/*` | 1–4, as scripts run |
| `docs/postman/ai-dj-studio.postman_collection.json` | 4 |
