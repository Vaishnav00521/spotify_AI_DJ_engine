# Database

PostgreSQL 16, accessed through SQLAlchemy 2 (async) and asyncpg, migrated with Alembic. This implements PRD §7.2.2 plus the additions marked ➕.

**Status:** matches the shipped migration `0001_initial_schema` (checked 2026-12-17: all 15 tables are in both, and every migration column is described here). No migration was added after the first one. Column types and constraints were compared by table and column name, not line by line.

---

## 1. ER diagram

```mermaid
erDiagram
    users ||--o{ refresh_tokens : has
    users ||--o{ dj_lounges : hosts
    users ||--o{ lounge_participants : joins
    users ||--o{ interactions : generates
    tracks ||--o{ track_timeline_events : describes
    tracks ||--o{ queue_entries : "queued as"
    tracks ||--o{ interactions : "played in"
    dj_lounges ||--o{ lounge_participants : contains
    dj_lounges ||--o{ queue_entries : orders
    dj_lounges ||--o{ soundclash_battles : stages
    dj_lounges ||--o{ chat_messages : records
    dj_lounges ||--o{ queue_events : logs
    dj_lounges ||--o| session_summaries : "summarised by"
    queue_entries ||--o{ queue_votes : receives
    soundclash_battles ||--|{ soundclash_candidates : between
    soundclash_battles ||--o{ soundclash_votes : receives
    soundclash_candidates ||--o{ soundclash_votes : "voted for"

    users {
        uuid id PK
        text email UK
        text password_hash
        text display_name
        text role
        jsonb preferences
        timestamptz created_at
    }
    tracks {
        text id PK
        text title
        text artist
        int duration_seconds
        numeric bpm
        text camelot_key
        numeric energy
        numeric valence
    }
    dj_lounges {
        text id PK
        uuid host_user_id FK
        text invite_code UK
        text status
        text current_track_id FK
        int bpm_tolerance_pct
    }
    queue_entries {
        uuid id PK
        text lounge_id FK
        text track_id FK
        int position
        int vote_count
        bool pinned
        text status
    }
    queue_events {
        uuid id PK
        text lounge_id FK
        text type
        jsonb payload
        bigint state_version
        bigint ts
    }
    soundclash_battles {
        uuid id PK
        text lounge_id FK
        text status
        timestamptz closes_at
        text winning_track_id FK
    }
```

The diagram shows key columns only. Full definitions follow.

---

## 2. Conventions

- IDs: UUID by default. Tracks (`t_2001`), timeline events (`evt_5541`) and lounges (`lg_77120`) use readable text IDs, as in the PRD. The API treats every ID as an opaque string.
- Times are `TIMESTAMPTZ` in UTC. `queue_events.ts` is milliseconds since the epoch, matching the WebSocket envelope.
- Enumerations are `TEXT` with a `CHECK`, which is easier to migrate than a Postgres `ENUM`.
- Acoustic values are `NUMERIC`, so boundary checks such as exactly ±8% use exact decimal arithmetic and not floating point.

---

## 3. Tables

### Identity

**`users`**

| Column | Type | Constraints |
|---|---|---|
| id | UUID | PK |
| email | TEXT | NOT NULL, unique on `lower(email)` |
| password_hash | TEXT | NOT NULL |
| display_name | TEXT | NOT NULL, 1–40 characters |
| role | TEXT | CHECK in (`listener`,`co_dj`,`host`,`admin`), default `listener` |
| preferences | JSONB | default `{}` |
| created_at | TIMESTAMPTZ | default `now()` |

`role` accepts the PRD's four values, but only `admin` has meaning outside a lounge. Host and Co-DJ come from `lounge_participants` (D-03).

**`refresh_tokens`** ➕

| Column | Type | Constraints |
|---|---|---|
| id | UUID | PK |
| user_id | UUID | FK users, ON DELETE CASCADE |
| family_id | UUID | NOT NULL. All tokens descended from one login |
| token_hash | TEXT | UNIQUE. SHA-256; the raw token is never stored |
| expires_at | TIMESTAMPTZ | NOT NULL |
| revoked_at | TIMESTAMPTZ | NULL |
| replaced_by | UUID | NULL, FK refresh_tokens |
| created_at | TIMESTAMPTZ | NOT NULL, default now() |

**`password_reset_tokens`** ➕ (migration 0003, D-78)

| Column | Type | Constraints |
|---|---|---|
| id | UUID | PK |
| user_id | UUID | FK users, ON DELETE CASCADE |
| token_hash | TEXT | UNIQUE. SHA-256; the raw token is never stored |
| expires_at | TIMESTAMPTZ | NOT NULL. 60 minutes after issue |
| used_at | TIMESTAMPTZ | NULL. Set when redeemed or cancelled by a newer token |
| issued_by | UUID | NULL, FK users, ON DELETE SET NULL. The admin; NULL when issued from the command line |
| created_at | TIMESTAMPTZ | NOT NULL, default now() |

### Catalogue

**`tracks`**

| Column | Type | Constraints |
|---|---|---|
| id | TEXT | PK |
| title, artist | TEXT | NOT NULL |
| duration_seconds | INT | CHECK > 0 |
| audio_asset_url | TEXT | NULL until audio is uploaded |
| cover_asset_url | TEXT | NULL until a cover is uploaded (migration `0002`); holds the address with its `?v=` version |
| bpm | NUMERIC(5,2) | CHECK > 0 AND ≤ 300 |
| camelot_key | TEXT | CHECK `~ '^(1[0-2]\|[1-9])[AB]$'` |
| energy, valence | NUMERIC(3,2) | CHECK BETWEEN 0 AND 1 |
| artist_bio | TEXT | default `''` |

**`track_timeline_events`**

| Column | Type | Constraints |
|---|---|---|
| id | TEXT | PK |
| track_id | TEXT | FK tracks, ON DELETE CASCADE |
| ts_seconds | INT | CHECK ≥ 0 |
| event_type | TEXT | CHECK in (`sample_credit`,`trivia`,`glossary`,`artist_bio`) |
| payload | JSONB | `{"text": "..."}`, NOT NULL |

### Lounges

**`dj_lounges`**

| Column | Type | Constraints |
|---|---|---|
| id | TEXT | PK |
| host_user_id | UUID | FK users. The *current* host |
| invite_code | TEXT | UNIQUE. `SP-` plus 6 characters for new lounges (4 for lounges made before D-76, which stay valid), excluding 0, O, 1 and I |
| vibe_profile | TEXT | NOT NULL |
| seed_track_id ➕ | TEXT | FK tracks |
| current_track_id | TEXT | FK tracks, NULL |
| status | TEXT | CHECK in (`scheduled`,`live`,`ended`) |
| max_participants | INT | CHECK 2–50 |
| bpm_tolerance_pct | INT | CHECK 1–8, default 8 (D-04) |
| soundclash_enabled | BOOL | default true |
| ai_verbosity | TEXT | CHECK in (`quiet`,`normal`,`chatty`) |
| segue_approval_required ➕ | BOOL | default false |
| locked ➕ | BOOL | default false |
| created_at, started_at, ended_at | TIMESTAMPTZ | CHECK `ended_at >= started_at` |

**`lounge_participants`** ➕: PK (`lounge_id`, `user_id`); `lounge_role` CHECK in (`listener`,`co_dj`,`host`); `muted`, `removed` BOOL; `joined_at`, `left_at`. A partial unique index allows one host per lounge.

### Queue

**`queue_entries`**

| Column | Type | Constraints |
|---|---|---|
| id | UUID | PK |
| lounge_id | TEXT | FK dj_lounges, ON DELETE CASCADE |
| track_id | TEXT | FK tracks |
| position | INT | NOT NULL, sparse |
| vote_count | INT | CHECK ≥ 0 |
| pinned ➕ | BOOL | default false |
| source ➕ | TEXT | CHECK in (`user`,`ai`,`battle`) |
| added_by_user_id | UUID | FK users, NULL when added by the AI |
| status | TEXT | CHECK in (`queued`,`played`,`removed`) |

A partial unique index keeps a track from being queued twice in the same lounge.

**`queue_votes`** ➕: PK (`queue_entry_id`, `user_id`), so one vote per user per entry.

### Soundclash

**`soundclash_battles`**: `id` PK; `lounge_id` FK; `opened_by` CHECK in (`host`,`co_dj`,`ai`); `opened_at`; `closes_at`; `status` CHECK in (`open`,`resolved`); `winning_track_id` FK NULL; `tie_broken_by` NULL. A partial unique index allows one open battle per lounge, and a CHECK requires a winner once resolved.

**`soundclash_candidates`**: `id` PK; `battle_id` FK; `track_id` FK; `submitted_by_user_id` FK NULL; `vote_count`. UNIQUE (`battle_id`, `track_id`) and UNIQUE (`battle_id`, `id`). The 2–4 limit is enforced in application code.

**`soundclash_votes`** ➕: PK (`battle_id`, `user_id`), so one changeable vote per user. A composite FK (`battle_id`, `candidate_id`) guarantees the candidate belongs to that battle.

### Logs and analytics

**`chat_messages`**: `id` PK; `lounge_id` FK; `user_id` FK NULL for AI/system; `msg_type` CHECK in (`chat`,`ai_answer`,`system`,`dj_announcement`); `body` (sanitised); `sentiment_score` CHECK −1..1, NULL for non-chat; `sentiment_bucket`; `source_events` ➕ TEXT[]; `ts_seconds`; `created_at`.

**`queue_events`**: append-only.

| Column | Type | Notes |
|---|---|---|
| id | UUID | PK, created in the app so a retried flush cannot duplicate rows |
| lounge_id | TEXT | FK |
| user_id | UUID | NULL for system actions |
| type | TEXT | See below |
| payload | JSONB | Event-specific |
| state_version | BIGINT | Version after the event |
| ts | BIGINT | Epoch ms |
| created_at | TIMESTAMPTZ | Time of flush |

| Type | Payload |
|---|---|
| `session` ➕ | `{action: "start"\|"end"}` |
| `join`, `leave` | `{participantCount}` |
| `vote` | `{entryId, trackId, on}` |
| `reorder` | `{reason: "add"\|"promote"\|"remove", trackId}` |
| `segue` | `{fromTrackId, toTrackId, selectionSource, matchReason, approvedBy, generator}` |
| `battleOpened`, `battleVote`, `battleResolved` | `{battleId, ...}` |
| `chat`, `reaction` ➕ | `{messageId, bucket}` |
| `energyVote` ➕ | `{direction}` |
| `sentimentTick` | `{rollingScore, sampleSize, trend}` |
| `aiQuestion` | `{questionId, confidence}` |
| `hostStatus`, `moderation` | `{state}` / `{action, targetUserId}` |

`selectionSource` ∈ `ai`, `host_pin`, `host_override`, `battle`. KPI-5 is measured on `ai`.

**`session_summaries`** ➕: `lounge_id` PK/FK; `duration_seconds`; `peak_concurrent`; `battles_held`; `ai_questions`; `tracks_played`; `avg_sentiment`; `sentiment_timeline` JSONB.

**`interactions`**: `id` PK; `user_id` FK; `track_id` FK; `lounge_id` ➕ FK NULL (NULL for synthetic data); `played_seconds` CHECK ≥ 0; `completed`; `liked`; `co_listened_with` ➕ UUID[]; `created_at`.

---

## 4. Indexes

| Index | Serves |
|---|---|
| `tracks (camelot_key, bpm)` | Catalogue segue search: up to four keys, then a BPM range |
| `track_timeline_events (track_id, ts_seconds)` | Acoustic profile |
| `queue_entries (lounge_id, position) WHERE status='queued'` | Loading a queue |
| `queue_entries UNIQUE (lounge_id, track_id) WHERE status='queued'` | No duplicates |
| `queue_events (lounge_id, ts)` | Analytics and timeline |
| `chat_messages (lounge_id, created_at DESC)` | History paging |
| `interactions (user_id, created_at DESC)`, `(track_id)` | Taste profile, training |
| `lounge_participants (user_id)` | Dashboard history |
| `lounge_participants UNIQUE (lounge_id) WHERE lounge_role='host'` | One host |
| `soundclash_battles UNIQUE (lounge_id) WHERE status='open'` | One open battle |
| `refresh_tokens (user_id)`, `(family_id)` | Revocation |

---

## 5. Reordering efficiently

Votes do **not** change `position`. Order is computed from votes, with `position` as the tie-break, so a vote changes only one row's `vote_count`.

`position` changes only for explicit moves, and is sparse:

```
append:            last + 1000
between A and B:   (A + B) // 2
gap (B - A) < 2:   renumber this lounge to 1000, 2000, 3000 … in one transaction
```

Example: between 1000 and 2000, entries land at 1500, 1250, 1125 and so on. About ten consecutive inserts at the same spot use up the gap; then one renumber touches only that lounge.

---

## 6. Write strategy

The live queue is in memory. These rows are a durable copy ([ARCHITECTURE.md](ARCHITECTURE.md#6-persistence)).

- Event log, chat and votes: bulk insert every 1 s or 50 events, `ON CONFLICT DO NOTHING` on the app-generated ID.
- Queue rows: one upsert per changed room per flush, however many votes occurred.
- Session summary: computed from `queue_events` after a final flush, in the same transaction that sets `status='ended'`.

### Reconciliation

Each analytics figure has one definition, computed from the log:

| Figure | Definition |
|---|---|
| Duration | `session end ts − session start ts` |
| Peak concurrent | Maximum `participantCount` over `join`/`leave` |
| Battles held | Count of `battleResolved` |
| AI questions | Count of `aiQuestion` |
| Tracks played | Count of `segue` + 1 for the seed track |
| Sentiment timeline | `sentimentTick` rows ordered by `ts` |

---

## 7. Migrations and seeding

- One Alembic revision per change; never edit a revision that has been applied elsewhere.
- Always read an autogenerated revision: Alembic misses CHECK and partial-index changes.
- CI runs upgrade → downgrade → upgrade.
- `scripts/seed.py` uses upserts on stable IDs, so it is safe to run repeatedly.

---

## 8. Document-model equivalent

Learning outcome 5 asks how the domain maps to a document store. MongoDB is **not** used here; this is the comparison.

| Relational | MongoDB (PRD §7.2.1) | Trade-off |
|---|---|---|
| `tracks` + `track_timeline_events` | Timeline embedded in the track | Embedding fits well: always read together, small, rarely updated |
| `queue_entries` with sparse `position` | `queue: [trackId]` array in the lounge | The array makes a reorder one atomic write, but rewrites the array and needs a separate place for votes |
| `queue_votes` with a composite PK | `$addToSet` of user IDs per entry | Postgres enforces one vote by constraint; Mongo relies on the operator |
| `queue_events` | Separate append-only collection | Equivalent. Embedding would grow the lounge document without limit |
| Foreign keys | Application-level references | Postgres rejects orphans; Mongo needs application code |

PostgreSQL was chosen because several rules here are natural constraints (one vote per user, one open battle, one host, valid keys), and analytics are aggregate queries over a log.
