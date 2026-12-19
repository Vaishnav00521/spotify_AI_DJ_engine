# Architecture

How AI DJ Studio is put together, and why. This extends PRD §7. Decision IDs (`D-xx`) refer to the [decision register](IMPLEMENTATION.md#3-decision-register).

**Status:** reconciled with the code on 2026-12-17 (module tables in sections 7 and 8 and the layout in section 12 now name what exists). The design itself held; the differences were file names, listed in D-65. Sequence and concurrency descriptions were re-read against `gateway/service.py` and match.

---

## 1. System overview

```mermaid
flowchart TB
    subgraph Client["Browser: React 18 + TypeScript"]
        UI[Pages & components]
        ST[zustand room store]
        WSC[WS client wrapper]
        API[REST client]
        UI --> ST
        WSC --> ST
        UI --> API
    end

    subgraph Backend["FastAPI: one process, one worker"]
        REST["api/v1<br/>REST layer"]
        GW["gateway/<br/>Queue & State Gateway"]
        AI["ai_dj/<br/>AI DJ Engine (pure)"]
        REC["recommender/"]
        BW["persistence/<br/>batch writer"]
        REST --> GW
        REST --> AI
        GW --> AI
        GW --> BW
        REST --> REC
    end

    API -->|HTTP JSON| REST
    WSC <-->|WebSocket| GW
    BW -->|bulk insert| DB[(PostgreSQL 16)]
    REST --> DB
    REC --> DB
    AI -->|HTTPS| CL[Language model API]
    REST -->|/media| FS[(Local audio files)]
```

| Layer (PRD §7.1) | Module | Responsibility |
|---|---|---|
| Client | `frontend/` | Rendering, optimistic votes, audio sync, reconnecting |
| Application API | `backend/app/api/` | Auth, catalogue, lounges, recommendations, analytics, admin |
| Queue & State Gateway | `backend/app/gateway/` | Live room state, sockets, playback clock, permissions per event |
| AI DJ Engine | `backend/app/ai_dj/` | Matching, sentiment, retrieval, text generation, battle resolution |
| Persistence | `backend/app/db/`, `persistence/` | Models, batched event log, write-behind queue rows |

### Dependency rule

```
api ──► gateway ──► ai_dj
 └───────────────────►┘
```

`ai_dj` never imports from `gateway` or `api`. Its functions are pure, or take dependencies such as the LLM client as parameters, so they can be tested without a socket or database. A test in CI checks this by scanning imports. The four public boundaries from PRD §9.3 are `match_segue`, `score_sentiment`, `generate_transition` and `resolve_battle`.

---

## 2. Key principles

1. **The server is authoritative.** Clients send intentions and render snapshots. They never compute queue order.
2. **Live state is in memory.** The database receives a batched log and is never on the path of a vote.
3. **Whole zones, not patches.** Every queue update carries the full zone and a version number, so a half-applied reorder cannot be rendered.
4. **Rules are code.** A segue that breaks the BPM or key rules cannot be returned by the matcher. The LLM is only asked to *describe* a choice already made.
5. **The room never depends on the LLM.** Every generated line has a deterministic fallback.

---

## 3. Room state and concurrency

Each live lounge has one `RoomState` in a `RoomRegistry`, keyed by lounge ID. Nothing assumes a single room (NFR-P5).

| Field | Contents |
|---|---|
| `lock` | `asyncio.Lock`, one per room |
| `state_version` | Integer, increases with every visible change |
| `now_playing` | Track, start time (monotonic and wall clock), phase |
| `next_up` | Entries with votes, pin, position, source |
| `battle` | Zero or one active Soundclash, plus pending challengers |
| `participants` | User → role, muted, sessions, joined time, connection quality |
| `sentiment` | `RollingSentimentAggregator` |
| `host_status` | `connected`, `host_disconnected` (with deadline) or `frozen` |
| `recent_tracks` | Last N track IDs, for recency and Q&A context |

### 3.1 Mutation pipeline

Every queue change follows the same steps:

```mermaid
sequenceDiagram
    participant C as Client A
    participant H as WS handler
    participant R as RoomState (lock)
    participant B as Batch writer
    participant Q as Outbound queues
    participant All as All clients

    C->>H: lounge.queue.vote {entryId, clientMsgId}
    H->>H: validate payload, rate limit, check role
    H->>R: acquire lock
    R->>R: apply change, re-sort
    R->>R: stateVersion += 1, build immutable snapshot
    R->>B: append event (memory only)
    R->>Q: put snapshot on every connection queue
    H->>R: release lock
    H-->>C: lounge.ack {clientMsgId}
    Q-->>All: lounge.queue.update {queue, stateVersion}
    Note over All: apply only if stateVersion is newer
```

Two simultaneous votes are serialised by the lock. Both clients end on the later version, and that version contains both votes (AC-1.2).

**No network or database I/O happens under the lock** (D-12). "Broadcast" inside the lock means placing the message on each connection's bounded queue. A writer task per socket sends it. If a client falls too far behind, its queue overflows, that socket is closed with code 1013, and the client reconnects and resyncs. Other clients are unaffected. LLM calls also run outside the lock.

### 3.2 Ordering of Next Up

Sort key: battle winner first, then `pinned`, then `vote_count` descending, then `position` ascending.

---

## 4. Playback and the segue lifecycle

The server owns the clock. A per-room loop ticks every 500 ms. Clients receive `startedAt` and `currentTs`, estimate their clock offset from ping/pong, and interpolate.

```mermaid
stateDiagram-v2
    [*] --> Scheduled: lounge created
    Scheduled --> Playing: host starts
    Playing --> Outro: last 20 s
    Outro --> Pending: approval required
    Outro --> Ready: approval not required
    Pending --> Ready: approved, or track end
    Pending --> Pending: rejected, next best chosen
    Ready --> Playing: track ends, advance
    Outro --> AwaitingSelection: no valid segue
    AwaitingSelection --> Playing: host or co-DJ picks
    Playing --> Ended: host ends
    Ended --> [*]
```

```mermaid
sequenceDiagram
    participant T as Tick loop
    participant M as match_segue
    participant G as generate_transition
    participant L as Language model API
    participant R as Room

    T->>T: currentTs enters the outro window
    T->>M: current, candidates, sentiment, trend
    M-->>T: selection, match reason, rejected list
    T->>G: tracks, reason, metadata (outside lock)
    G->>L: structured output request, 2.5 s timeout
    alt valid response
        L-->>G: script + source ids
    else timeout, error, refusal, invalid
        G-->>G: build template line
    end
    G-->>T: script, sourceEvents, generator, latencyMs
    T->>R: lounge.ai.dj_announcement (or lounge.segue.pending)
    T->>R: at track end: advance, broadcast queue + now playing
```

**Who plays next** (D-05): battle winner → pinned entry → best valid track in the top 5 of Next Up → rest of Next Up → catalogue, excluding the last 5 played. The result is stored with a `selectionSource`, so the 100% compliance KPI can be measured on AI-selected segues, separately from `host_override`.

**Stability.** Once the choice is made, later votes do not change it. A Host promote, remove or reject does, and triggers a new decision.

---

## 5. Host disconnection

```mermaid
stateDiagram-v2
    Connected --> Grace: host socket drops
    Grace --> Connected: host back within 30 s
    Grace --> Promoted: 30 s passed, co-DJ present
    Grace --> Frozen: 30 s passed, no co-DJ
    Frozen --> Connected: host returns
    Frozen --> Promoted: a co-DJ joins
    Promoted --> Connected: new host active
```

- **Grace and Frozen:** user-initiated queue changes are refused with `ROOM_FROZEN`. Votes are counted and applied when the freeze ends. Playback, AI segues and the timed close of a running battle continue (D-08).
- **Promotion** picks the Co-DJ with the longest current connection; ties go to the lower user ID. Same inputs, same result.
- A returning original Host rejoins as Co-DJ if someone was promoted (D-24).

---

## 6. Persistence

| Data | Written when |
|---|---|
| `queue_events`, `chat_messages`, votes | Buffered; flushed every 1 s or 50 events in one bulk insert |
| `queue_entries`, battle rows | Write-behind: rooms marked dirty are saved once per flush (D-13) |
| `session_summaries` | Once, when the lounge ends, after a final flush |
| Auth, tracks, lounge creation | Immediately, in a normal request transaction |
| `interactions` | When a track ends, through the batch writer |

**Failure behaviour.** If a flush fails, events stay buffered and are retried with backoff; the buffer is bounded and logs an error if it fills. If the process dies, up to about 1 s of events is lost. On boot, lounges still marked `live` are rebuilt from `queue_entries` and `dj_lounges`, the current track restarts from its beginning, and sentiment starts at 0.5. On normal shutdown, the writer flushes before exit.

---

## 7. AI DJ Engine

| Module | Public function | Pure? |
|---|---|---|
| `camelot.py` | `parse_key`, `relation` | Yes |
| `matcher.py` | `match_segue(current, candidates, sentiment, trend, history, tolerance)` | Yes |
| `selection.py` | `choose_next(...)`: who plays next (host pick, battle winner, AI pick) | Yes |
| `sentiment.py`, `lexicon.py` | `score_sentiment(text)`, `SentimentWindow` | Yes (clock injected) |
| `retrieval.py` | `transition_notes(...)`, `bio_note(...)`: which notes the DJ line may cite | Yes |
| `transitions.py` | `generate_transition(..., llm)` | LLM injected |
| `qa.py` | `retrieve(question, ...)` and `answer_question(..., llm)` | Retrieval pure; answer has the LLM injected |
| `soundclash.py` | `eligibility`, `plan_duration`, `choose_candidates`, `decide`, `ai_tiebreak`, `banter` | Yes |
| `llm.py` | `LLMClient` protocol, `OpenAICompatClient`, `build_client` | I/O boundary |

**Grounding is enforced in four layers:** retrieval limits what the model sees; the prompt allows only supplied facts; the output schema requires source IDs; the server removes any ID that was not supplied. For questions with no relevant metadata, the model is not called at all.

Grounding limits what the model *should* say but cannot prove every sentence is supported. The evaluation in [TESTING.md](TESTING.md#6-ai-quality-checks) therefore includes a manual read of live outputs.

---

## 8. Recommender

Offline batch model, served from memory.

```mermaid
flowchart LR
    I[(interactions)] --> T[service.py trains Model]
    TR[(tracks)] --> T
    T -->|atomic swap| S[in-memory model]
    S --> E[GET /recommendations/me]
    ADM[Admin retrain] --> T
    SCH[Every 10 min] --> T
```

Training runs in a worker thread, so it does not block the event loop that serves live rooms. The new model replaces the old one in a single assignment, so no redeploy is needed (AC-3.1).

---

## 9. Frontend architecture

| Concern | Approach |
|---|---|
| Room state | One zustand store, written only by the WS client. Queue updates are ignored unless `stateVersion` is newer |
| Reconnecting | Exponential backoff with jitter, 0.5 s doubling to 15 s, half to full of each step. Same `sessionId` from `sessionStorage`. Close codes 4403, 4409, 4410 and 4000 stop; 4401 refreshes the token once, then reconnects or reports signed out |
| Optimistic UI | Votes only. Rolled back on `lounge.error` for the same `clientMsgId` |
| Auth | Access token in memory; silent refresh by cookie; new token sent on the open socket (D-11) |
| Audio | `<audio>` seeks to the interpolated server position when drift exceeds 750 ms. The clock offset is the one from the lowest-delay of the last five ping/pong exchanges. Sound starts from a "Join audio" button because browsers refuse autoplay |
| Files | `src/room/protocol.ts` (typed, runtime-checked events), `store.ts` (the only state, writer functions used by `client.ts` alone; a test enforces it), `client.ts` (socket, reconnect, acks as promises), `sync.ts`, `useSyncedAudio.ts`, `ui/*` (panels) |

See [DESIGN.md](DESIGN.md) for screens and visual design.

---

## 10. Observability

JSON logs through structlog. Every queue mutation logs `correlation_id` (`loungeId:sessionStart`), event type, actor ID, old and new `state_version`, and duration. Every AI call logs model, latency, generator, token counts and outcome. Prompts, chat bodies, tokens and passwords are never logged at INFO.

| Endpoint | Reports |
|---|---|
| `GET /api/v1/health` | Process up, database reachable |
| `GET /api/v1/health/gateway` | Active rooms, sockets, age of last tick, batch-buffer depth |

---

## 11. Limits and scaling path

**Single worker.** Room state lives in one process, so Uvicorn must run with exactly one worker. A second worker would hold its own copy of each room, and users would see different queues. The app refuses to start if `WEB_CONCURRENCY` is above 1.

To scale beyond that: route each lounge to a fixed instance by lounge ID, then move fan-out to a broker such as Redis. The separation of `gateway` and `ai_dj` lets the AI engine become its own service without changing its interface. None of this is in scope.

---

## 12. Repository layout

```
├── README.md  docker-compose.yml  Makefile  tasks.ps1  .env.example
├── docs/
├── backend/
│   ├── app/
│   │   ├── main.py  config.py
│   │   ├── api/           ws.py (the WebSocket route); v1/: auth users tracks lounges ai recommendations analytics admin health
│   │   ├── auth/          tokens passwords rbac deps ratelimit
│   │   ├── services/      auth lounges tracks ai analytics (REST logic)
│   │   ├── gateway/       service connection_manager room_state queue_state_machine playback_clock clock locking
│   │   │                  handlers events snapshots social clash ask catalogue
│   │   ├── ai_dj/         camelot matcher selection sentiment lexicon retrieval llm prompts transitions qa soundclash
│   │   ├── recommender/   features model service taste synthetic evaluate
│   │   ├── persistence/   batch_writer
│   │   ├── db/            session models
│   │   ├── schemas/       Pydantic request/response models
│   │   ├── security/      sanitize
│   │   ├── domain/        ids
│   │   └── observability/ logging
│   ├── alembic/  data/  scripts/
│   └── tests/             unit/ integration/ (WebSocket tests are in integration/)
└── frontend/src/          api/ room/ (client store protocol sync ui/) pages/ components/ state/
```
