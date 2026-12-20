# Feature Development

Part A is how to build a feature here. Part B is the exact behaviour of each feature: the rules the code and tests must match. Order of work is in [IMPLEMENTATION.md](IMPLEMENTATION.md).

**Status:** specification. Decision IDs (`D-xx`) refer to the [decision register](IMPLEMENTATION.md#3-decision-register).

---

# Part A: Workflow

## 1. From requirement to commit

1. **Read** the requirement in [PRD.md](PRD.md) and its section in Part B.
2. **Write the rule as a pure function** in `ai_dj/` or `gateway/queue_state_machine.py`, with unit tests. No sockets or database yet.
3. **Connect it**: Pydantic schema → route or event handler → permission entry → event-log entry.
4. **Test the connection** with a REST or WebSocket test, including a role that must be refused.
5. **Build the UI**, then check it with two browser sessions.
6. **Update docs** in the same commit: `API.md` for contracts, `DATABASE.md` for schema, `DECISIONS.md` for deviations.
7. **Commit.**

### Done means

- [ ] Tests were run and pass
- [ ] Permission enforced on the server and tested with a refused role
- [ ] Input validated; text sanitised
- [ ] Queue changes go through the room lock, raise `stateVersion` and log an event
- [ ] No database or network call while holding the lock
- [ ] Failure path handled, not just the success path
- [ ] Docs updated

## 2. Git

- Branches: `feat/queue-votes`, `fix/reconnect-duplicate`, `docs/api`.
- Conventional Commits: `feat(queue): apply votes atomically`, `test(matcher): cover half-time boundary`.
- Small, working commits. The history is graded, and one large commit fails that criterion.
- Scan for secrets before each commit ([SECURITY.md](SECURITY.md#6-secrets)).

## 3. Recipes

**New WebSocket event:** constant in `events.py` → payload model in `schemas/` → entry in `EVENT_PERMISSIONS` → handler → allowed and refused tests → TypeScript type in `frontend/src/ws/` → row in `API.md` §10.

**New REST endpoint:** schemas → route with an auth dependency → contract test → row in the RBAC matrix → `API.md` → Postman request.

**Schema change:** edit `models.py` → `alembic revision --autogenerate` → **read the generated file** → test upgrade and downgrade → `DATABASE.md`.

---

# Part B: Feature Specifications

## 4. Segue matching (FR-2.3, AC-2.1, KPI-5)

`match_segue(current, candidates, sentiment, trend, history, tolerance_pct) -> SegueDecision`

### 4.1 Hard rules

Both must hold. Nothing can override them for an AI choice.

**BPM**

```
t = tolerance_pct / 100
valid if any m in {1, 0.5, 2}:  |cand − cur·m| ≤ cur·m·t
bpmDeltaPct = 100 · |cand − cur·m| / (cur·m)      for the best m, 1 decimal place
bpmRelation = same | half_time | double_time
```

For 120 BPM at 8%: 110.4–129.6, 55.2–64.8 and 220.8–259.2.

- Use `Decimal`. With floats, a value exactly on the boundary can be misjudged.
- Compare the **unrounded** value with the tolerance. 8.04% rounds to 8.0 but is invalid.
- The rule is **not symmetric**: 120 → 110.4 is valid, but 110.4 → 120 is not (8.7%). Always measure from the current track.

**Camelot key**

| Relation | Condition | Example from 8A |
|---|---|---|
| `identical` | Same number and letter | 8A |
| `adjacent` | Same letter, number ±1, wrapping 12 ↔ 1 | 7A, 9A |
| `relative` | Same number, other letter | 8B |
| `clash` | Anything else | Rejected |

### 4.2 Ranking

`score = 0.5·H + 0.3·E + 0.2·R`, for valid candidates only.

| Term | Formula |
|---|---|
| H, harmonic | identical 1.0, relative 0.85, adjacent 0.75 |
| E, energy fit | `target = clamp(cur.energy + 0.30·(2S − 1) + 0.10·trend, 0, 1)`; `E = 1 − \|cand.energy − target\|` |
| R, recency | `min(1, tracks_since_last_played / N)`, N = 5; 1.0 if never played in this lounge |

Ties: higher H, then smaller `bpmDeltaPct`, then lower track ID.

**Worked example** (the PRD's): current 8A, 124 BPM, energy 0.78; S = 0.72; trend 0. Target = 0.78 + 0.30 × 0.44 = **0.912**.

| Candidate | BPM Δ | Relation | H | E | R | Score |
|---|---|---|---|---|---|---|
| 9A, 128 BPM, energy 0.72 | 3.2% | adjacent | 0.75 | 0.808 | 1 | **0.817** |
| 3B, 126 BPM | 1.6% | clash | | | | rejected |
| 8A, 140 BPM | 12.9% | identical | | | | rejected |

### 4.3 Choosing what plays next (D-05)

1. Unplayed **battle winner**.
2. **Pinned** entry. If it breaks a rule it still plays, because a person chose it, but is logged as `host_override` and flagged in the UI.
3. AI: best valid track in the **top 5** of Next Up.
4. AI: best valid track in the rest of Next Up.
5. AI: best valid track in the catalogue, excluding the last 5 played.
6. Nothing valid: post `NO_VALID_SEGUE` and wait for the Host or Co-DJ. Never relax the rules.

**Approval mode:** the choice is shown as pending. Reject excludes that track and picks the next best. With no answer by track end it is approved automatically (D-09).

---

## 5. Queue (Epic 1)

- **Order:** battle winner, then pinned, then votes (high to low), then position (low to high).
- **Votes:** one per user per entry, toggled.
- **Add:** position is last + 1000. A track already queued is refused.
- **Promote:** pins to the top. Pinning another entry replaces the pin.
- **After a track plays:** entry becomes `played` and its votes are discarded.
- **Every change** follows the [mutation pipeline](ARCHITECTURE.md#31-mutation-pipeline).
- **Sparse positions:** see [DATABASE.md](DATABASE.md#5-reordering-efficiently).

### Presence and reconnecting

- `sessionId` is stored in `sessionStorage`, so two tabs are two sessions. A user with several tabs counts once, and `left` is sent when the last one goes.
- A dropped session is held for 30 s before `left` is broadcast.
- Connection quality, from ping round trip: good < 100 ms, fair < 300 ms, otherwise poor. "Lost" after 15 s without a ping.

### Host disconnection (AC-1.4)

| Time | State | User-initiated queue changes | Votes | Playback, AI, running battle |
|---|---|---|---|---|
| 0–30 s | `host_disconnected` | Refused | Counted, order held | Continue |
| > 30 s, Co-DJ present | `promoted` | Normal under the new Host | Applied | Continue |
| > 30 s, no Co-DJ | `frozen` | Refused until the Host returns | Counted, order held | Continue |

No new battle can open during the first or last state.

---

## 6. Soundclash (FR-1.4, FR-2.5, AC-2.4)

```mermaid
stateDiagram-v2
    [*] --> Collecting: first challenger submitted
    Collecting --> Open: host or co-DJ opens, or AI with 2+ challengers
    Open --> Resolved: time up or force-resolve, clear winner
    Open --> Tie: time up, votes level
    Tie --> Resolved: host decides within 10 s, else AI
    Resolved --> [*]: winner at position 1, announced
```

- **Candidates:** 2 to 4. The current Next Up #1 joins automatically **if it fits** Now Playing (D-07); otherwise two challengers are needed. With more than three challengers waiting, the earliest are used.
- **Eligibility:** challengers must pass the §4.1 rules. Refusals say why. Checked at submission and again at opening, because the track may have changed.
- **One pending submission per user.** A new one replaces the old.
- **Timing:** 45 s by default, 15 s minimum. It must end at least 10 s before the outro, leaving time for a tie-break (D-06).
- **Votes:** one per user, changeable. Tallies are broadcast at most 4 times per second.
- **No votes at all** counts as a tie.
- **AI tie-break:** highest segue score against Now Playing.
- **Force-resolve** by a Co-DJ while votes are level goes straight to the AI tie-break.
- **Result:** the winner moves to Next Up #1, above any pin, in **one** state version. If it was already queued, that entry moves rather than being duplicated. Losing challengers are dropped; a losing incumbent stays in the queue.
- Then a banter line announces it, with the same template fallback as segues.

---

## 7. Sentiment (FR-2.2, AC-2.3, KPI-4)

`score_sentiment(text) -> (compound ∈ [−1, 1], bucket)`

- VADER plus a music-slang lexicon: "banger", "fire", "sick", "go off", 🔥 are positive; "mid", "boring", "skip", "dead", "sleepy", 😴 are negative.
- **As built (D-79):** the lexicon score is one input to a logistic regression on word and character n-grams, trained on the `dev` and `train` rows only. `compound` is P(positive) − P(negative) and the bucket is the most probable class. The ±0.25 thresholds below are kept in `bucket_for` but the shipped bucket does not use them.
- Buckets: positive ≥ 0.25, negative ≤ −0.25, otherwise neutral. Adjust thresholds **on the dev split only**.

**Room score**

```
weight  = 0.5 ^ (age_seconds / 20)          messages from the last 60 s
S       = 0.5 + 0.5 · weighted_mean(compound)      0.5 when empty
```

- Emoji reactions count as messages at half weight.
- **Energy votes** shift `S` by ±0.05 each while in the window, one active vote per user, at most ±0.20 in total, so a few people cannot dominate.
- `S` is clamped to 0–1 and broadcast every 2 s with the trend (D-19).
- AI and system messages are not scored.

**Visible influence.** The UI states the effect, for example "Crowd energy rising → favouring higher-energy tracks". A test proves that the same candidates with opposite moods produce different choices.

**Burst test.** From a positive steady state (`S` > 0.65, one message every 5 s), 15 negative messages must bring `S` below 0.4 within one window. The maths gives about 0.75 → 0.35. In a much busier room (one message every 2.5 s) the same burst gives about 0.43, so the test must fix the message rate.

**Dataset.** `data/sentiment_labeled.csv` has 300 messages, 100 per class, each with a fixed `split` column (70% dev, 30% test). Labels drafted by an assistant must be **reviewed and corrected by the developer**, and the README must say so.

---

## 8. Grounded AI text (FR-2.3, FR-2.4, AC-2.2)

### Transition

1. At the start of the outro window, `match_segue` picks the track.
2. Gather the next track's notes and bio, plus the match figures.
3. Call the model ([request](INTEGRATIONS.md#13-request-shape)), or build the template line.
4. Keep only source IDs that were supplied.
5. Cache by (lounge, current track, next track); a changed choice makes a new key.
6. Broadcast the line with its reasoning and sources.

Verbosity: `quiet` announces battles and problems only; `normal` is one line per transition, up to 25 words; `chatty` allows up to 40.

### Q&A

1. Sanitise; limit to 300 characters.
2. Retrieve the top 3 notes from the current track and the last three played.
3. Nothing above the threshold → polite "no data" answer, **without calling the model**.
4. Otherwise call the model with the notes and the question inside `<question>` tags.
5. Remove unknown source IDs. If none remain, return the "no data" answer.
6. Broadcast to the room, store it with its sources, and log `aiQuestion`.

---

## 9. Recommender (FR-3.2, AC-3.1, KPI-6)

| Part | Definition |
|---|---|
| Content vector | `[bpm_norm, energy, valence, sin(2πk/12), cos(2πk/12), mode]`, k = Camelot number, mode A = 0, B = 1 |
| Implicit rating | `0.5·min(1, played/duration) + 1.0·completed + 2.0·liked` |
| Collaborative | Item–item cosine on the user × item matrix, boosted by `co_listened_with` |
| Hybrid | `α·CF + (1 − α)·content`, each scaled to 0–1 per user; α from grid search on validation |
| Cold start | Content only below 3 interactions; popular tracks with none |
| Exclusions | Tracks the user has completed or liked |

**Interactions from live rooms:** when a track ends, each person present for at least 5 s gets a row with seconds played, completed (≥ 80%), liked, and who else was there.

**Synthetic data:** 40 users across 5 taste groups, with at least 20% off-taste plays and random skips. Groups are defined by *genre-like labels assigned when authoring tracks*, not by the model's own features, so the test is not circular. Document the method in `DECISIONS.md`.

**Evaluation:** hold out 5 positive items per user with at least 10 positives. Report Precision@5 for hybrid, content-only, CF-only, **popularity and random** (D-14). If random is close to the target, the result means little, so say so.

**Retraining:** Admin button or every 10 minutes, off the event loop, swapped in without a restart.

---

## 10. Dashboard and analytics (FR-3.1, FR-3.3, AC-3.2)

- **Taste profile:** from interactions weighted by rating: BPM range (10th–90th percentile), top keys, mean energy and valence. Uses real and synthetic rows alike.
- **Session analytics:** computed only from `queue_events`, using the [definitions](DATABASE.md#reconciliation). The stored summary is a cache and must equal a fresh calculation.

---

## 11. Admin catalogue (FR-2.1, FR-3.4, AC-3.3)

- Create and edit profiles, add notes, upload audio. Rules and messages are in [API.md](API.md#5-admin).
- Changing a track that is in a live room takes effect the next time it is queued. The current decision is not recalculated.

---

## 12. Seed catalogue

| Set | Count | Notes |
|---|---|---|
| Hero tracks | 15 | Hand-written. Contain the [chains and clash cases](IMPLEMENTATION.md#41-seed-chains), with 3–6 notes and a bio each |
| Generated tracks | 45 | Built by a seeded script from templates, with at least 3 notes each |

- Length 90–150 s so demos are quick. `t_2001` is 214 s, so the PRD's example request (`currentTs: 198`) falls in its outro.
- All artists and facts are fictional.
- Accounts: `admin@`, `host@`, `codj@` and `listener@example.com`, with development passwords from the environment. `host@` and `codj@` hold those roles in the seeded demo lounge.
