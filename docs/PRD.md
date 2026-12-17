# Product Requirements Document: AI DJ Studio

**Collaborative Live Queue Curation & Sentiment-Aware Audio Engine**

| | |
|---|---|
| Source | Internship PRD v1.0, "Approved for Intern Assignment", last updated September 2026 (21 pages, marked *Confidential: Internal Intern Program Use*) |
| Track | Track A, Full-Stack |
| Stack | Option C: React + FastAPI + native WebSockets + PostgreSQL |
| Duration | 4 weeks, 1 engineer |
| Difficulty | Advanced |

**About this file.** This is the PRD in Markdown. Section numbers match the source PDF, so a reference such as "PRD §6.2" means the same thing in both. Three things were added:

- Requirement IDs (`FR-`, `AC-`, `NFR-`, `KPI-`), so that code, tests and the plan can point at a single line.
- Notes marked **Build note**, where this project has made a choice the PRD left open. Each links to a decision in [IMPLEMENTATION.md](IMPLEMENTATION.md#3-decision-register).
- The Java and MERN guidance in §8 and §9 is shortened, because those stacks were not chosen.

If this file and the PDF ever disagree, the PDF wins.

---

## 1. Executive Summary & Objectives

### 1.1 Problem statement

Shared playlists are collaborative in name only. Adding a track is a one-time action with no context. The queue does not adapt to how the room feels, does not respect harmonic or tempo compatibility between consecutive tracks, and has none of the narrative energy of a real DJ set.

- With no acoustic awareness, a high-energy track is routinely followed by something jarring and off-tempo.
- With no sentiment awareness, nobody knows the energy is dropping until people leave.
- With no narrative layer, the queue never explains why one track leads into another.

This project builds a real-time, AI-orchestrated "DJ Lounge": a collaborative listening room where an AI DJ ingests each track's acoustic features (BPM, key, energy/valence), aggregates live sentiment from chat, curates and re-orders the queue, generates short transition "banter", and resolves crowd-submitted Soundclash battles.

### 1.2 Vision

A production-shaped prototype in which the queue is a live, continuously reordered data structure rather than a static playlist, and the AI DJ's decisions (segue choice, transition script, battle outcome) are **explainable and grounded** in acoustic and sentiment data.

### 1.3 Success metrics

| ID | KPI | Definition | Target |
|---|---|---|---|
| KPI-1 | Queue state sync drift | Maximum delay between a queue-mutating event (reorder, vote, battle resolution) and it showing identically on all connected clients | < 100 ms, normal network |
| KPI-2 | AI DJ transition latency | Time from a track reaching its outro window to the rendered transition script and segue decision | < 3 s (P95) |
| KPI-3 | Room capacity | Participants one lounge is designed to support | 50 concurrent |
| KPI-4 | Sentiment accuracy | % of chat messages correctly bucketed (positive / neutral / negative) against a manually labelled test set | ≥ 85% |
| KPI-5 | Harmonic match validity | % of AI-selected segues that satisfy the BPM and key rules in §6.2 | 100% (hard constraint) |
| KPI-6 | Recommendation relevance | Precision@5 against a held-out interaction set | ≥ 0.6 |

---

## 2. What Is Being Built

One working, end-to-end system, not a mockup or a set of disconnected demos. A reviewer must be able to open the app, create a lounge, join from a second session, watch the queue reorder as votes and Soundclash submissions arrive, see the AI DJ generate a transition as one track ends, and see the sentiment engine react to a shift in chat tone, all on a real database and API.

Components:

- **DJ console / dashboard client:** Now Playing, Next Up, Soundclash stage, chat with a visible sentiment indicator, AI DJ banter feed.
- **REST API:** authentication, track catalogue and acoustic data, lounge management, recommendations, analytics.
- **WebSocket queue & state gateway:** keeps queue, chat, presence and sentiment in sync for every participant.
- **AI DJ Engine:** RAG-grounded track lore and Q&A, acoustic matching for segues, and a live sentiment aggregator that influences curation.
- **Database:** users, tracks with acoustic features, lounges, queue and chat events, interaction data.
- **Recommendation engine:** trained on interaction data generated through use and testing.
- **Admin interface:** upload and validate acoustic profiles without editing raw files.

Audio and acoustic data are sourced by the engineer. Royalty-free tracks, local samples or own recordings are all fine. Features may be authored by hand or extracted with an open-source library.

---

## 3. Learning Outcomes

Defensible, practical understanding of:

1. A continuously mutating real-time state machine (a vote-reordered, concurrently edited queue).
2. Acoustic matching (BPM windows, Camelot wheel) as deterministic, testable logic.
3. A live sentiment pipeline that feeds a downstream curation decision.
4. RAG grounded in structured metadata, with explainable and non-hallucinatory output.
5. Modelling the domain in both relational and document form, including a frequently reordered collection.
6. JWT auth and four-tier RBAC across HTTP and WebSocket.
7. A hybrid recommender (content-based + collaborative filtering).
8. Keeping high-frequency mutations in memory so the database is not the bottleneck.
9. Delivering a non-trivial project solo, on a fixed timeline, with weekly checkpoints.

---

## 4. Scope and Boundaries

### 4.1 In scope

- A single-operator build: one engineer, one deployment, for testing and demonstration.
- A private, self-hosted or local environment.
- Real-time, collaborative queue sync (reordering, voting, Soundclash) for one or more concurrent lounges.
- An AI DJ Engine grounded in self-authored data for **at least three** test tracks forming at least one valid segue chain.
- A working sentiment aggregator that feeds curation, and a working recommender trained on self-generated interactions.
- Four roles (Listener, Co-DJ, Host, Admin) enforced server-side.
- Automated tests for the queue state machine, matching rules, sentiment scoring and access control.
- Documentation sufficient for a first-time reader to run the system unaided.

### 4.2 Out of scope

- Real DSP, waveform rendering or audio crossfading. Transitions are simulated at the metadata and scheduling level.
- CDN streaming and DRM. Local file serving is enough.
- Multi-tenant or production-scale concurrency.
- Any integration with real Spotify (or any other company's) infrastructure, accounts, catalogue or user data.
- Generating new audio. The AI DJ curates, writes text and answers questions; it never synthesises music.
- Licensed commercial music.
- A native mobile app. A responsive web client is enough.
- Building an LLM or an audio-analysis model from scratch.

> If unsure whether something is in scope, choose the smallest version that satisfies the §6 acceptance criteria, get one end-to-end slice working, then expand. Document deliberate scope decisions and the reasoning.

> **Build note.** The seed script synthesises placeholder click-and-drone audio as *test data*, because no licensed music may be used. It is an offline developer script. The AI DJ has no access to it and still never generates audio.

### 4.3 Track options

| Track | What changes |
|---|---|
| **A: Full-Stack (chosen)** | Complete client: DJ console, live queue and Soundclash view, chat with sentiment, banter feed |
| B: Backend-Only | No UI. The same backend depth is proved through integration tests, an HTTP collection and scripted WebSocket clients |

The choice must be stated in the README. Sections 6, 7, 9 and 10 apply in full to both.

---

## 5. Personas & Core Journeys

### 5.1 Host / Head DJ

Creates and owns a lounge. Sets the vibe profile (for example "High-Energy EDM" or "Lo-Fi Chill"), configures queue rules (BPM tolerance, Soundclash on/off), approves or overrides AI recommendations, and controls settings and moderation.

1. Logs in, selects a starting track and a vibe profile.
2. Creates a lounge and configures queue rules, AI verbosity and whether Soundclash is enabled.
3. Shares an invite link or code.
4. Starts playback. Queue rules and manual overrides drive the authoritative queue alongside the AI DJ.
5. Can approve or reject a suggested segue, promote a track, or resolve a tied Soundclash vote.
6. Ends the session. The system persists a session summary and analytics snapshot.

### 5.2 Listener / Party Guest

Joins by link or code, chats (which feeds sentiment), submits tracks to Soundclash, votes on energy shifts and battles, and asks the AI DJ about a track.

7. Opens an invite link and authenticates.
8. Joins; the client syncs to the current queue and playback position.
9. Chats and reacts, contributing to room sentiment.
10. Submits a track to Soundclash and/or votes on an active battle.
11. Asks a natural-language question ("where's this sample from?") and gets a grounded answer without leaving the room.
12. Leaves at any time; can rejoin and resynchronise automatically.

### 5.3 The AI DJ System

A service-level actor, not a human. It:

- ingests each track's acoustic vector plus a pre-indexed metadata timeline (sample credits, artist/producer info, trivia) for the current track and the candidates behind it;
- aggregates a rolling sentiment score and factors it into curation (higher energy when the mood is positive, a pull-back when chat signals fatigue);
- selects the next segue with the §6.2 rules and writes a short, grounded transition line explaining the choice;
- resolves Soundclash battles, applies the winner at the correct moment, and announces the result.

---

## 6. Functional Requirements

### 6.1 Epic 1: Real-Time Collaborative Queue & Lounge War Room (25%)

**Goal:** every participant sees the same Now Playing / Next Up / Soundclash Stage state at the same time, and every vote or submission shows for the whole room within a tight tolerance.

| ID | Feature |
|---|---|
| FR-1.1 | Room creation, invite link/code generation, and a join flow with capacity limits |
| FR-1.2 | Authoritative queue state machine with three zones: **Now Playing**, **Next Up** (ordered), **Soundclash Stage** (an active battle between 2+ candidates) |
| FR-1.3 | Vote-driven reordering: listeners upvote, the server re-sorts, and the new order is broadcast atomically. No client ever sees a partially applied reorder |
| FR-1.4 | Soundclash: any listener can submit a track to challenge the current Next Up slot; the Host or AI DJ opens a timed battle; listeners vote; the winner is spliced in at the correct position |
| FR-1.5 | Real-time chat with typing indicators, emoji reactions and persisted history per session |
| FR-1.6 | Presence, connection-quality indicator, and reconnect/resync handling |
| FR-1.7 | Host moderation: mute, remove, lock room, transfer Host/Co-DJ role |

| ID | Acceptance criterion |
|---|---|
| AC-1.1 | A reorder (vote or Soundclash) shows identically on all clients within 100 ms on a local network |
| AC-1.2 | Two simultaneous votes on different tracks never leave the server and any client disagreeing on final order; verified with a concurrent-vote test |
| AC-1.3 | A participant joining mid-session receives the full state (Now Playing, Next Up, active Soundclash) within 2 s of connecting |
| AC-1.4 | If the Host disconnects, the room enters a clearly indicated "host disconnected" state and either promotes a Co-DJ/new host or freezes queue mutation until reconnection. Deterministic and tested |

### 6.2 Epic 2: Live AI DJ & Acoustic Sentiment Engine (30%)

**Goal:** explainable, rule-grounded curation that combines acoustic compatibility, crowd sentiment and grounded track knowledge.

#### Acoustic matching rules (hard constraints)

Every track has BPM, Key (24-key Camelot notation such as 8A or 8B) and Energy/Valence (0.0–1.0). A candidate is a **valid segue only if it satisfies both rules**:

- **BPM compatibility.** Within ±8% of the current BPM (120 accepts 110.4–129.6), **or** a clean half-time/double-time multiple (×0.5 or ×2) within the same ±8%.
- **Harmonic key compatibility.** One of: (a) the identical key; (b) the adjacent number on the same letter (8A → 7A or 9A); (c) the same number with the opposite letter (8A → 8B). Anything else is a clash and disqualifies the candidate.
- **Ranking valid candidates:** 50% harmonic closeness, 30% energy-curve fit against the sentiment trend, 20% recency (a track played in the last N tracks is deprioritised).

| ID | Feature |
|---|---|
| FR-2.1 | Acoustic-feature ingestion: a per-track profile plus a metadata timeline (sample credits, artist bios, trivia) for RAG |
| FR-2.2 | Live sentiment aggregator: a rolling window that buckets chat into positive/neutral/negative and produces one room score, updated continuously |
| FR-2.3 | RAG-grounded transition script: near the outro window, select the best valid segue and write a short line grounded in that track's metadata |
| FR-2.4 | Conversational RAG Q&A about the current or recently played tracks; answers cite the metadata entries used |
| FR-2.5 | Soundclash resolution: a timed vote between 2–4 candidates, live tallies, winner applied, result announced through generated banter |

| ID | Acceptance criterion |
|---|---|
| AC-2.1 | Every AI-selected segue satisfies the BPM and Camelot rules; an automated test asserts 100% compliance over at least 20 simulated decisions |
| AC-2.2 | A RAG answer cites, in its payload, the metadata entries it used and does not fabricate facts absent from that track's metadata |
| AC-2.3 | The sentiment score visibly changes within one aggregation window of an obvious shift in chat tone |
| AC-2.4 | A Soundclash result is applied identically and simultaneously to all clients, and the winner is spliced into the correct position |

### 6.3 Epic 3: User Dashboard & Co-Listening Analytics (10%)

**Goal:** a home base showing lounge history, acoustic taste profile and personalised recommendations.

| ID | Feature |
|---|---|
| FR-3.1 | Dashboard: lounges attended/hosted, acoustic taste profile (BPM range, preferred keys and energy), quick-rejoin for active rooms |
| FR-3.2 | Hybrid recommender (acoustic similarity + co-listening patterns) producing a ranked "Recommended for You" rail |
| FR-3.3 | Session analytics per past lounge: duration, peak concurrent participants, battles held, AI questions asked, sentiment timeline graph |
| FR-3.4 | Admin acoustic-feature management: upload BPM/key/energy and the metadata timeline through an authenticated interface |

| ID | Acceptance criterion |
|---|---|
| AC-3.1 | The rail updates when new interaction data is recorded, without a full retrain-and-redeploy (an offline/batch retrain job is acceptable) |
| AC-3.2 | Analytics, including the sentiment timeline, reconcile exactly with the event log for at least one fully verified session |
| AC-3.3 | Upload validates BPM (positive number), Camelot key (one of the 24 codes) and energy/valence (0.0–1.0), and rejects invalid input with a clear message |

---

## 7. System Architecture & Data Modelling

### 7.1 Conceptual architecture

Five cooperating layers: **Client** → **Application API** (REST) and **Queue & State Gateway** (WebSocket) → **AI DJ Engine** (matcher, sentiment, RAG generator, Soundclash resolver) → **Persistence** (primary datastore + object storage for audio). See [ARCHITECTURE.md](ARCHITECTURE.md) for how this is realised.

### 7.2 Database schema

Six core entities: User, Track (with acoustic profile), DJ Lounge, QueueEvent, ChatMessage, Interaction. The PRD gives a MongoDB reference (§7.2.1) and a PostgreSQL reference (§7.2.2). This project uses PostgreSQL. Learning outcome 5 asks for both models, so [DATABASE.md](DATABASE.md) covers the document mapping as well.

PostgreSQL reference (§7.2.2):

| Table | Key columns | Notes |
|---|---|---|
| `users` | id PK, email UNIQUE, password_hash, display_name, role | role ∈ {listener, co_dj, host, admin} |
| `tracks` | id PK, title, artist, duration_seconds, audio_asset_url, bpm, camelot_key, energy, valence | Acoustic columns indexed |
| `track_timeline_events` | id PK, track_id FK, ts_seconds, event_type, payload JSONB | event_type ∈ {sample_credit, trivia, glossary} |
| `dj_lounges` | id PK, host_user_id FK, vibe_profile, current_track_id FK, status, bpm_tolerance_pct, soundclash_enabled, ai_verbosity, created_at, ended_at | status ∈ {scheduled, live, ended} |
| `queue_entries` | id PK, lounge_id FK, track_id FK, position INT, vote_count, added_by_user_id FK | Ordered by position, reassigned atomically |
| `soundclash_battles` | id PK, lounge_id FK, opened_at, closes_at, status, winning_track_id FK | status ∈ {open, resolved} |
| `soundclash_candidates` | id PK, battle_id FK, track_id FK, submitted_by_user_id FK, vote_count | 2..4 per battle |
| `chat_messages` | id PK, lounge_id FK, user_id FK nullable, msg_type, body, sentiment_score, ts_seconds, created_at | msg_type ∈ {chat, ai_answer, system, dj_announcement} |
| `interactions` | id PK, user_id FK, track_id FK, played_seconds, completed, liked, created_at | Feeds the recommender |

Design guidance: store `position` as a **sparse integer** (increments of 1000) so one reorder touches only the moved row.

### 7.3 API specifications

Route naming is free, except that three endpoints are **mandatory**. Full contracts are in [API.md](API.md).

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/lounges` (§7.3.1) | Create a lounge |
| `GET /api/v1/tracks/{trackId}/acoustic-profile` (§7.3.2) | Acoustic vector and RAG timeline |
| `POST /api/v1/lounges/{id}/ai/segue` (§7.3.3) | Next-segue decision and transition script |

WebSocket (§7.3.4): one namespaced connection per lounge and one envelope, `{ "event", "loungeId", "payload", "ts" }`. Core events: `lounge.queue.update`, `lounge.presence.update`, `lounge.chat.message`, `lounge.sentiment.score`, `lounge.soundclash.open`, `lounge.soundclash.resolved`, `lounge.ai.dj_announcement`, `lounge.sync.ping` / `lounge.sync.pong`.

---

## 8. Technology Stack

Choose exactly one option and build the whole system on it.

| Layer | Option A: Java | Option B: MERN | **Option C: Python (chosen)** |
|---|---|---|---|
| Frontend | React | React | **React** |
| Backend | Spring Boot | Express.js | **FastAPI** (or Django) |
| Real-time | Spring WebFlux | Socket.io | **Native FastAPI WebSockets** |
| Database | PostgreSQL or MongoDB | MongoDB | **PostgreSQL** (or MongoDB) |
| Data access | JPA/Hibernate | Mongoose | **SQLAlchemy / asyncpg** |
| Auth | Spring Security + JWT | Custom + JWT | **OAuth2/JWT via FastAPI security utils** |
| Testing | JUnit / Mockito | Jest / Supertest | **Pytest** |

**8.1 Shared tools:** Git with a remote; Postman or equivalent, kept in the repo; Docker Compose (recommended); any hosted or local LLM capable of grounded generation, documented with the reason for choosing it ([INTEGRATIONS.md](INTEGRATIONS.md)).

---

## 9. Implementation Guidance

### 9.3 Option C: Python

- FastAPI with Pydantic models mirroring the §7.3 payloads; SQLAlchemy for persistence.
- Native WebSockets with an in-memory `ConnectionManager` keyed by `loungeId`.
- Async background tasks for sentiment ticks, so scoring does not block the event loop.
- The AI DJ Engine as its own module with clear boundaries (`match_segue`, `score_sentiment`, `generate_transition`, `resolve_battle`), unit-testable without a socket.
- Async database drivers throughout the WebSocket path.

### 9.4 Managing live queue state without DB bottlenecks

- Keep queue order, Soundclash state and rolling sentiment **in memory per room**. Persist `queue_events` and `chat_messages` as an append-only log, and write the session summary only when a lounge ends. **Never write on every vote or sentiment tick.**
- Batch high-frequency writes every 1–2 s or every N events, whichever comes first.
- Keep the Queue & State Gateway and the AI DJ Engine logically separate, even in one process.

---

## 10. Non-Functional Requirements

### 10.1 Security

| ID | Requirement |
|---|---|
| NFR-S1 | Authenticated endpoints require a valid JWT; tokens live ≤ 1 hour and have a refresh flow |
| NFR-S2 | Four-role RBAC. Admin-only (acoustic management) and Host/Co-DJ-only (queue override, battle resolution) actions are rejected **server-side** |
| NFR-S3 | WebSockets authenticate at handshake with the same JWT and are re-validated on room-sensitive actions |
| NFR-S4 | All input (chat, AI questions, uploads) is validated and sanitised server-side against injection and stored XSS |
| NFR-S5 | Secrets come from environment variables and are never committed |

### 10.2 Scalability & performance

| ID | Dimension | Target |
|---|---|---|
| NFR-P1 | API latency, P95, non-AI | < 200 ms |
| NFR-P2 | AI transition latency, P95 | < 3 s |
| NFR-P3 | Queue sync drift | < 100 ms between clients |
| NFR-P4 | WebSocket fan-out per room | < 500 ms from server receipt to last client, up to design capacity |
| NFR-P5 | Concurrent rooms | No single-room assumption anywhere |

### 10.3 Reliability & observability

| ID | Requirement |
|---|---|
| NFR-R1 | Structured logs for every queue mutation and AI request/response (no sensitive fields), with a correlation ID per lounge session |
| NFR-R2 | A client that reconnects within a short window resumes with current state, keeps chat context, and triggers no duplicate join event |
| NFR-R3 | Health checks for the API layer and the gateway |

---

## 11. Four-Week Delivery Plan

| Week | Focus | Checkpoint |
|---|---|---|
| 1 | Foundation | Repo scaffolded; auth and RBAC schema working; catalogue seeded and schema migrated; core REST APIs functional |
| 2 | Real-time queue & AI DJ | Gateway live with Now Playing/Next Up, votes, presence, reconnect; matcher unit-tested; grounded transitions for one full segue chain |
| 3 | Sentiment, Soundclash, dashboard | Sentiment influences curation; Soundclash works end to end; recommender serves a rail; dashboard and admin upload complete |
| 4 | Hardening & docs | Automated tests; load test with concurrent votes; security pass; final docs; recorded walkthrough |

**11.2 Daily workflow:** read the requirement before coding; build vertically; test each feature immediately; commit working increments; end each day by noting what is done, what is blocked and what is next.

The detailed plan is in [IMPLEMENTATION.md](IMPLEMENTATION.md).

---

## 12. Required Deliverables & Evidence

### 12.1 Deliverables

| ID | Deliverable |
|---|---|
| DEL-1 | Git repository with a clear, incremental history |
| DEL-2 | README with setup and run instructions for the chosen stack and track |
| DEL-3 | Architecture overview reflecting what was actually built |
| DEL-4 | Full API reference: every REST endpoint and WebSocket event, with example payloads |
| DEL-5 | Database schema or ER diagram matching the shipped system |
| DEL-6 | Seed data or generator: at least three profiled tracks covering a valid segue chain |
| DEL-7 | Automated test suite: queue state machine, matching rules, sentiment, RBAC |
| DEL-8 | Short retrospective: built, descoped and why, what next |

### 12.2 Evidence

| ID | Evidence |
|---|---|
| EV-1 | Recording or script output of two or more sessions in one lounge with the queue reordering live |
| EV-2 | Demo of one full AI segue: match reasoning, transition script, grounded Q&A |
| EV-3 | Demo of one full Soundclash battle: opened, voted, resolved |
| EV-4 | Sentiment responding to a deliberate shift in tone (before/after score) |
| EV-5 | Test run report, including the acoustic-rule tests |
| EV-6 | Measured sync drift, API latency and AI latency against §10.2 |
| EV-7 | Server-side RBAC across all four roles (for example a rejected Listener request) |

---

## 13. Definition of Done

- [ ] Registration, login and JWT auth are functional, with all four roles represented
- [ ] A Host can create a lounge and share a working invite link/code
- [ ] The queue stays in sync within the target drift, including under concurrent votes
- [ ] Chat, presence and reconnect all work
- [ ] The AI DJ selects only rule-valid segues, generates grounded scripts and answers grounded questions
- [ ] Sentiment visibly influences curation and is accurate on the test set
- [ ] At least one full Soundclash battle works end to end (submit, vote, resolve, splice)
- [ ] The recommender serves a ranked, personalised rail from generated interaction data
- [ ] The dashboard and admin upload work against real backend data
- [ ] RBAC is enforced server-side for all restricted actions
- [ ] Automated tests exist for the queue, matching, sentiment and access control
- [ ] Performance numbers are measured and recorded against §10.2
- [ ] Documentation is sufficient for another engineer to run the system from scratch

### 13.1 Final submission checklist

- [ ] Repository with incremental history
- [ ] README
- [ ] Architecture overview
- [ ] API reference
- [ ] Schema / ER diagram
- [ ] Test report, including acoustic-rule compliance
- [ ] Recorded walkthrough or live demo: multi-participant session, one AI segue with Q&A, one Soundclash battle
- [ ] Retrospective

### 13.2 Working guidelines

- Scaffold first, then build incrementally against §6.
- Prioritise one working slice (auth → create lounge → join → basic queue sync) before matching and sentiment.
- Document any deviation and its reasoning.
- Treat performance targets as things to measure and report.
- Never hardcode secrets.

---

## 14. Assumptions & Constraints

### 14.1 Safe assumptions

- No licensed music is needed.
- Acoustic features may be authored by hand or extracted, as long as they are realistic and consistent.
- Three profiled tracks in one valid chain are enough to prove the engine; more strengthens the submission.
- "AI" can mean any hosted LLM API or local open-source model.
- Concurrency targets describe design intent. A smaller, honestly reported test (5–10 clients) is acceptable if nothing hard-codes a lower ceiling.
- Everything, including the database, may run on one machine.

### 14.2 Hard constraints

- Exactly one stack. No mixing of backend frameworks.
- The AI DJ never generates audio; it only curates, sequences and writes grounded text.
- Every AI-selected segue satisfies the §6.2 rules, **enforced in code**.
- Secrets are never committed, in any commit, at any point in history. **Zero tolerance.**
- The four-week timeline is fixed. If behind, cut scope rather than testing or documentation.

---

## 15. Evaluation Rubric

### 15.1 What evaluators look for

- Does it actually work end to end, live?
- Does the queue stay in sync under concurrent votes, including after a reconnect?
- Is every AI segue rule-compliant, enforced in code and covered by a test?
- Is AI output grounded, citing real entries, and does it decline or hedge gracefully with no data?
- Does sentiment respond measurably and correctly to a real shift in tone?
- Is access control enforced on the server across all four roles?
- Is the schema sensible, with real keys, constraints and an efficient approach to reordering?
- Are the performance numbers real measurements?
- Could a first-time reader run the system and reproduce one full demo path unaided?
- Are deviations documented with sound reasoning?

### 15.2 Weighting

| Area | Weight |
|---|---|
| Real-time queue & lounge (Epic 1) | 25% |
| AI DJ & acoustic/sentiment engine (Epic 2) | 30% |
| Dashboard, recommendations & analytics (Epic 3) | 10% |
| Architecture, data modelling & API design | 15% |
| Security, testing & performance evidence | 15% |
| Documentation & communication | 5% |
