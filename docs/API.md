# API Reference

Every REST endpoint and WebSocket event, with example payloads.

**Status:** this is the contract to build against. Once Phase 1 exists, the live OpenAPI page is at `http://localhost:8000/docs`; if the two differ, fix whichever is wrong in the same commit.

**Contents:** [1 Conventions](#1-conventions) · [2 Auth](#2-auth) · [3 Users](#3-users) · [4 Tracks](#4-tracks) · [5 Admin](#5-admin) · [6 Lounges](#6-lounges) · [7 AI DJ](#7-ai-dj) · [8 Recommendations & analytics](#8-recommendations--analytics) · [9 Health](#9-health) · [10 WebSocket](#10-websocket-protocol)

---

## 1. Conventions

- Base URL: `http://localhost:8000/api/v1`
- JSON bodies use `camelCase`. Times are ISO 8601 UTC in REST and epoch milliseconds in WebSocket envelopes.
- Auth: `Authorization: Bearer <accessToken>`
- Responses may gain fields over time. Clients should ignore unknown ones.

**Roles:** `listener < co_dj < host < admin`. Below, "participant" means anyone who has joined the lounge and has not been removed. Admin passes every lounge check.

### Errors

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Some fields are invalid.",
    "details": { "fields": { "acoustic.camelotKey": "'13B' is not a valid Camelot key. Use 1A-12A or 1B-12B" } }
  }
}
```

`details.fields` maps a field name to one message. Nested fields use a dotted path (`acoustic.bpm`). Request bodies are strict: a string where a number is expected is rejected, not converted.

| HTTP | Codes |
|---|---|
| 400 | `BAD_REQUEST` |
| 401 | `UNAUTHENTICATED`, `TOKEN_EXPIRED`, `REFRESH_REUSED` |
| 403 | `FORBIDDEN`, `NOT_A_PARTICIPANT`, `REMOVED_FROM_LOUNGE`, `LOUNGE_LOCKED` |
| 404 | `NOT_FOUND` |
| 409 | `EMAIL_TAKEN`, `LOUNGE_FULL`, `LOUNGE_ENDED`, `INVALID_STATE` |
| 413 | `FILE_TOO_LARGE` |
| 422 | `VALIDATION_ERROR` |
| 429 | `RATE_LIMITED` (with a `Retry-After` header) |

---

## 2. Auth

### `POST /auth/register` (public)

```json
{ "email": "listener@example.com", "password": "a-long-password", "displayName": "Robin" }
```

**201** returns the same body as login. New accounts are always `listener`; a `role` field in the request is rejected with 422. Passwords are at least 10 characters and at most 72 bytes.

### `POST /auth/login` (public)

Form-encoded `username` (the email) and `password`, as in the OAuth2 password flow.

```json
{
  "accessToken": "eyJhbGciOi...",
  "tokenType": "bearer",
  "expiresIn": 900,
  "user": { "id": "0b0e...", "email": "listener@example.com", "displayName": "Robin", "role": "listener" }
}
```

Also sets the `refresh_token` cookie: `HttpOnly; SameSite=Strict; Path=/api/v1/auth; Max-Age=604800` (plus `Secure` over HTTPS). Wrong email and wrong password give the same 401.

### `POST /auth/refresh` (cookie)

No body. **200** returns a new access token and replaces the cookie. Presenting an already-used token returns 401 `REFRESH_REUSED` and revokes every token from that login.

### `POST /auth/logout` (cookie)

**204**. Revokes the token family and clears the cookie.

### `POST /auth/password-reset` (public, D-78)

```json
{ "token": "<from the reset link>", "newPassword": "a-new-passphrase" }
```

**204** on success: the password changes, every refresh token of that account is revoked (every session ends) and the cookie is cleared. The caller is not signed in; they sign in with the new password. An unknown, used, replaced or expired token is `400 INVALID_RESET_TOKEN` with the same message each time. The new password follows the registration rules (422 otherwise). Limited to 10 attempts per address per 15 minutes (`429 RATE_LIMITED`). A cross-site `Origin` is `403`.

---

## 3. Users

### `GET /users/me` (listener+)

```json
{ "id": "0b0e...", "email": "listener@example.com", "displayName": "Robin", "role": "listener", "createdAt": "2026-09-18T10:00:00Z" }
```

### `GET /users/me/dashboard` (listener+)

```json
{
  "activeLounges": [
    { "loungeId": "lg_77120", "vibeProfile": "High-Energy EDM", "loungeRole": "host", "participantCount": 12 }
  ],
  "pastLounges": [
    { "loungeId": "lg_77001", "vibeProfile": "Lo-Fi Chill", "loungeRole": "listener", "startedAt": "2026-09-17T19:00:00Z", "endedAt": "2026-09-17T20:12:00Z" }
  ],
  "tasteProfile": {
    "sampleSize": 34,
    "bpmRange": { "min": 118, "median": 124, "max": 130 },
    "topKeys": [ { "camelotKey": "8A", "share": 0.31 }, { "camelotKey": "9A", "share": 0.18 } ],
    "avgEnergy": 0.74,
    "avgValence": 0.61
  }
}
```

`tasteProfile` is `null` until the user has at least one interaction.

---

## 4. Tracks

### `GET /tracks` (listener+)

Query: `q`, `bpmMin`, `bpmMax`, `key` (repeatable), `energyMin`, `energyMax`, `limit` (default 50, max 100), `cursor`.

```json
{
  "items": [
    { "trackId": "t_2001", "title": "Night Drive", "artist": "Nova Circuit", "durationSeconds": 214,
      "audioAssetUrl": "/media/tracks/t_2001.ogg",
      "acoustic": { "bpm": 124, "camelotKey": "8A", "energy": 0.78, "valence": 0.65 } }
  ],
  "nextCursor": null
}
```

### `GET /tracks/{trackId}` (listener+)

One item in the same shape, plus `artistBio`.

### `GET /tracks/{trackId}/acoustic-profile` (listener+) — **mandatory, PRD §7.3.2**

```json
{
  "trackId": "t_2001",
  "title": "Night Drive",
  "artist": "Nova Circuit",
  "acoustic": { "bpm": 124, "camelotKey": "8A", "energy": 0.78, "valence": 0.65 },
  "timeline": [
    { "id": "evt_5541", "ts": 12, "type": "sample_credit", "text": "Vocal chop sampled from a 1981 soul record." }
  ]
}
```

`timeline[].id` is an addition to the PRD shape, so that `sourceEvents` citations can be looked up (D-17).

### `GET /tracks/{trackId}/compatible` (listener+) (D-71)

Tracks that may follow this one by the same rules the AI DJ uses: tempo within `tolerancePct` (1 to 8, default 8; also half-time and double-time) and a Camelot key that is identical, adjacent or relative. It calls the matcher's own functions, never a copy of the rules. Query: `tolerancePct` (1 to 8; anything else is 422), `limit` (1 to 50, default 20). Sorted with the same key first, then the smallest tempo difference.

```json
{
  "tolerancePct": 8,
  "items": [
    { "trackId": "t_2003", "title": "Afterglow Run", "artist": "Nova Circuit", "durationSeconds": 128,
      "audioAssetUrl": null, "acoustic": { "bpm": 128, "camelotKey": "9A", "energy": 0.72, "valence": 0.6 },
      "bpmDeltaPct": 3.2, "bpmRelation": "same", "keyRelation": "adjacent" }
  ]
}
```

### `PUT /tracks/{trackId}/like`, `DELETE /tracks/{trackId}/like` (listener+) (D-71)

Like or unlike a track outside a lounge. Returns `{ "trackId": "t_2001", "liked": true }`. Both are safe to repeat. A like is written as an `interactions` row with no lounge (the recommender's own input); unliking clears the flag on the person's liked rows for that track. 404 for an unknown track. A running lounge is not told; the lounge's own like button is separate and is written when the room flushes.

### `GET /users/me/likes` (listener+) (D-71)

`{ "items": [ ...track items... ] }`: the tracks the person has liked, most recent first, at most 200.

### `PATCH /users/me` (listener+) (D-71)

Body `{ "displayName": "Robin" }`, the only field. Markup is stripped and the name is 1 to 40 characters. Any other field (`role`, `email`) is a 422. Returns the user as `GET /users/me` does.

---

## 5. Admin

All require the global `admin` role. Others get 403.

| Endpoint | Purpose | Success |
|---|---|---|
| `POST /admin/tracks` | Create a track with its profile | 201 |
| `PUT /admin/tracks/{id}/acoustic-profile` | Replace BPM, key, energy, valence | 200 |
| `POST /admin/tracks/{id}/timeline` | Add a metadata entry | 201 |
| `POST /admin/tracks/{id}/audio` | Upload audio (multipart field `file`) | 200 |
| `POST /admin/tracks/{id}/cover` | Upload a cover image (multipart field `file`) | 200 |
| `DELETE /admin/tracks/{id}/cover` | Remove the uploaded cover | 204 |
| `DELETE /admin/tracks/{id}` | Delete a track that no lounge has used (see below) | 200 |
| `POST /admin/recommender/retrain` | Start training | 202 |
| `POST /admin/password-resets` | Body `{ "email" }`. Create a one-time reset link for that account (D-78) | 201 |

**Password reset link.** `POST /admin/password-resets` answers `201 {"token", "expiresAt", "path"}`, where `path` is `/reset-password#token=<token>` (the token is in the fragment so it never reaches a server log). The token is shown once, works once and expires after 60 minutes; creating a new one cancels the older ones for that account. An email with no account is `404`. The action is logged with the admin's id and the account's id, never the token.

**Delete track.** `DELETE /admin/tracks/{id}` answers `200 {"trackId": "...", "removedInteractions": 3}`: the track, its notes, its likes and plays, and its audio file are removed, the catalogue is refreshed and the recommender retrains. A track that any lounge has used, as its starting track, in a queue or in a Soundclash, or that a running room holds in memory, answers `409 TRACK_IN_USE` with the lounge count in the message, because deleting it would rewrite that lounge's history. An unknown id answers `404`.

**Create track**

```json
{
  "title": "Glass Harbour", "artist": "Nova Circuit", "durationSeconds": 128,
  "acoustic": { "bpm": 126, "camelotKey": "9B", "energy": 0.7, "valence": 0.6 },
  "artistBio": "A fictional duo invented for this project."
}
```

**Acoustic profile:** `{ "bpm": 126, "camelotKey": "9B", "energy": 0.7, "valence": 0.6 }`

| Field | Rule | Example message |
|---|---|---|
| `bpm` | > 0 and ≤ 300 | `bpm must be greater than 0` |
| `camelotKey` | One of the 24 codes, upper case | `'8C' is not a valid Camelot key. Use 1A-12A or 1B-12B` |
| `energy`, `valence` | 0.0–1.0 | `energy must be between 0.0 and 1.0` |

All failing fields are reported together in one 422.

**Timeline entry:** `{ "ts": 45, "type": "trivia", "text": "The hi-hat pattern was recorded on a kitchen table." }` → returns the entry with its new `id`.

**Audio:** multipart field `file`; WAV, OGG or MP3 up to 25 MB (exactly 25 MB is accepted). The type is read from the first bytes of the file, never from its name or the declared content type. The server picks the stored name (`{trackId}.{ogg|wav|mp3}`) and a new upload removes the track's earlier file of another type. Returns `{ "audioAssetUrl": "/media/tracks/t_2061.ogg" }`. Errors: 404 for an unknown track; 411 `LENGTH_REQUIRED` when the request has no `Content-Length`; 413 `FILE_TOO_LARGE` (decided from the header before the body is read); 422 with `fields.file` for an empty file or one that is not WAV, OGG or MP3. The caller is checked as an admin before the body is read, so a signed-out or non-admin caller is refused at once. Connected rooms learn the new URL on their next update (the catalogue is refreshed).

**Cover:** multipart field `file`; PNG, JPEG or WebP up to 5 MB (exactly 5 MB is accepted). The type is read from the first bytes of the file, never from its name or the declared content type, so a GIF, an SVG (which can carry script) or a renamed audio file is refused. The server picks the stored name (`{trackId}.{png|jpg|webp}`) and a new upload removes the track's earlier file of another type. Returns `{ "coverAssetUrl": "/media/covers/t_2063.webp?v=e381a7497e" }`; the `v` value is the first 10 hex digits of the SHA-256 of the file, so a replaced cover has a new address and no browser or cache keeps the old picture. Errors: 404 for an unknown track; 411 `LENGTH_REQUIRED`; 413 `FILE_TOO_LARGE`; 422 with `fields.file` for an empty file or one that is not PNG, JPEG or WebP. `DELETE /admin/tracks/{id}/cover` clears the address and deletes the file; it answers `204` even when the track had no cover, and `404` for an unknown track. `coverAssetUrl` is `null` for a track with no upload, and then the app uses its built-in photograph for that id if there is one, or generated art. It appears on every track shape (`GET /tracks`, `GET /tracks/{id}`, liked tracks, compatible tracks) and as `coverUrl` in the track details of a room snapshot and its updates. Connected rooms learn the new address on their next update (the catalogue is refreshed). Deleting a track deletes its cover file too.

**Retrain:** returns `202 { "status": "started" }`, or `202 { "status": "already_running" }` when a run is in progress (D-58).

---

## 6. Lounges

### `POST /lounges` (listener+, creator becomes host) — **mandatory, PRD §7.3.1**

```json
{
  "seedTrackId": "t_2001",
  "vibeProfile": "High-Energy EDM",
  "maxParticipants": 40,
  "bpmTolerancePct": 8,
  "soundclashEnabled": true,
  "aiVerbosity": "normal"
}
```

Optional addition: `"segueApprovalRequired": false`. Limits: `maxParticipants` 2–50; `bpmTolerancePct` 1–8; `aiVerbosity` one of `quiet`, `normal`, `chatty`.

**201**

```json
{
  "loungeId": "lg_77120",
  "inviteCode": "SP-9X2L",
  "status": "scheduled",
  "hostUserId": "u_501",
  "createdAt": "2026-09-18T10:15:00Z"
}
```

| Endpoint | Role | Notes |
|---|---|---|
| `GET /lounges/{id}` | participant | Settings, status, `loungeRole` of the caller |
| `POST /lounges/join` | listener+ | Body `{ "inviteCode": "SP-9X2L" }` → `{ "loungeId", "loungeRole", "status" }`. Errors: 404, `LOUNGE_FULL`, `LOUNGE_LOCKED`, `LOUNGE_ENDED`, `REMOVED_FROM_LOUNGE` |
| `POST /lounges/{id}/start` | host | `scheduled` → `live`; the seed track starts and the server's playback clock begins. Returns `{ "status": "live" }`; 409 `INVALID_STATE` if it is not `scheduled` |
| `POST /lounges/{id}/end` | host | `live` → `ended`; closes sockets with 4410. Phase 2 returns `{ "status": "ended" }`; the session summary arrives in Phase 3. Anything but `live` is 409 `INVALID_STATE` |
| `PATCH /lounges/{id}/settings` | host | Any of `vibeProfile`, `maxParticipants`, `bpmTolerancePct`, `soundclashEnabled`, `aiVerbosity`, `segueApprovalRequired`. Saved first, then applied to the running room under its lock and broadcast as `lounge.settings.update` (D-71); a lounge that is not running just saves them |
| `GET /lounges/{id}/queue` | participant | Same shape as `lounge.queue.update`, with `reason: "sync"` |
| `GET /lounges/{id}/chat?before=<messageId>&limit=50` | participant | Newest first |

Invite links have the form `http://localhost:5173/join/SP-9X2L`.

---

## 7. AI DJ

### `POST /lounges/{id}/ai/segue` (co_dj+) — **mandatory, PRD §7.3.3**

Returns a decision. It does **not** change the queue or playback (D-23).

```json
{
  "currentTrackId": "t_2001",
  "currentTs": 198,
  "candidateTrackIds": ["t_2002", "t_2003", "t_2004"],
  "currentSentimentScore": 0.72
}
```

**200**

```json
{
  "selectedTrackId": "t_2003",
  "matchReason": { "bpmDeltaPct": 3.2, "camelotRelation": "adjacent", "energyFit": 0.81, "bpmRelation": "same", "score": 0.82 },
  "transitionScript": "Keeping the energy up: one step round the wheel and barely a nudge in tempo.",
  "sourceEvents": ["evt_5561"],
  "generatedAt": "2026-09-18T10:24:47Z",
  "generator": "llm",
  "latencyMs": 840,
  "noValidSegue": false,
  "searchScope": "candidates",
  "rejectedCandidates": [
    { "trackId": "t_2002", "reason": "KEY_CLASH", "detail": "8A to 3B is not compatible" },
    { "trackId": "t_2004", "reason": "BPM_OUT_OF_RANGE", "detail": "140 BPM is 12.9% from 124" }
  ]
}
```

- The first five fields and the first three `matchReason` fields are the PRD shape. The rest are additions for explainability.
- `searchScope` is `candidates`, `next_up` or `catalogue`, showing how far the search had to widen.
- The sentiment trend comes from the live room, or is 0 if the lounge is not live.
- With no valid track: `selectedTrackId`, `matchReason` and `transitionScript` are `null`, and `noValidSegue` is `true`.

### `POST /lounges/{id}/ai/ask` (participant)

```json
{ "question": "Where's this sample from?" }
```

**200**, grounded:

```json
{
  "questionId": "q_311",
  "answer": "The vocal chop comes from a 1981 soul record.",
  "sourceEvents": ["evt_5541"],
  "confidence": "grounded",
  "generator": "llm"
}
```

**200**, nothing relevant:

```json
{
  "questionId": "q_312",
  "answer": "I don't have anything on that in this track's notes. Ask me about the sample or the artist!",
  "sourceEvents": [],
  "confidence": "no_data",
  "generator": "template"
}
```

`confidence` is `grounded`, `partial` or `no_data`. Questions are 1–300 characters and limited to 5 per minute per user.

---

## 8. Recommendations & analytics

### `GET /recommendations/me?limit=10` (listener+)

```json
{
  "modelVersion": "2026-09-18T09:50:00Z",
  "strategy": "hybrid",
  "items": [
    { "trackId": "t_2014", "title": "Low Tide", "artist": "Marrow & Pine", "score": 0.83,
      "reason": { "type": "similar_to", "text": "Similar tempo and key to Night Drive" } }
  ]
}
```

`strategy` is `hybrid`, or `content_only` for users with fewer than 3 interactions. `reason.type` is `similar_to`, `co_listeners` or `popular`.

### `GET /analytics/lounges/{id}` (participant, host or admin)

```json
{
  "loungeId": "lg_77001",
  "status": "ended",
  "durationSeconds": 4320,
  "peakConcurrent": 14,
  "battlesHeld": 2,
  "aiQuestions": 7,
  "tracksPlayed": 36,
  "avgSentiment": 0.63,
  "sentimentTimeline": [ { "ts": 1690000002000, "score": 0.5, "sampleSize": 0 } ]
}
```

Computed from `queue_events` ([definitions](DATABASE.md#reconciliation)). For a live lounge, figures can lag by up to about 1 s.

---

## 9. Health

| Endpoint | Example |
|---|---|
| `GET` or `HEAD /health/live` | `{ "status": "ok" }`; never touches the database (D-86); used as the Render health check |
| `GET` or `HEAD /health` | `{ "status": "ok", "db": "ok" }`; 503 if the database is unreachable |
| `GET /health/gateway` | Public (D-42), counts only: `{ "status": "ok", "activeRooms": 2, "sockets": 11, "lastTickAgeMs": 140, "eventBufferDepth": 3, "slowClosed": 0 }` |

---

## 10. WebSocket Protocol

### 10.1 Connecting

`ws://localhost:8000/ws/lounges/{loungeId}?sessionId=<uuid>`

```ts
new WebSocket(url, ["bearer", accessToken]); // the server replies with subprotocol "bearer"
```

The access token is accepted only in the subprotocol. A `?token=` query string is refused with 4401 (D-76), because URLs end up in logs.

| Close code | Meaning | Client should |
|---|---|---|
| 4401 | Token missing, invalid or expired | Refresh, then reconnect |
| 4403 | Not a participant, removed, or lounge locked | Stop and show the reason |
| 4409 | Lounge is full | Stop |
| 4410 | Lounge has ended | Show analytics |
| 4429 | This account has too many open connections; the oldest was closed | Do not reconnect that tab automatically |
| 1009 | A frame was larger than 32 KiB | Do not send it again |
| 1013 | Client too slow, or server restarting | Reconnect with backoff |

Reconnecting with the same `sessionId` within 30 s resumes silently, with no second `joined` event.

### 10.2 Envelope

```json
{ "event": "lounge.queue.vote", "loungeId": "lg_77120", "payload": { "entryId": "qe_91" }, "ts": 1690000000123, "clientMsgId": "c-42" }
```

`clientMsgId` appears only on client messages. The server answers each with `lounge.ack` or `lounge.error`. Repeating an ID within the session is acknowledged but not applied again.

### 10.3 Server → client

➕ marks additions to the PRD's event list.

| Event | Payload |
|---|---|
| `lounge.state.snapshot` ➕ | Full state, see below |
| `lounge.queue.update` | `{ "queue": [{ "entryId", "trackId", "position", "voteCount", "pinned", "compatible" }], "nowPlaying": { … }, "reason", "stateVersion" }` |
| `lounge.nowplaying.update` ➕ | `{ "trackId": "t_2003", "startedAt": 1690000100000, "durationSeconds": 128, "currentTs": 0, "phase": "playing", "stateVersion": 119 }`. `phase` is `playing`, `outro` (last 20 s) or `awaiting_selection` (nothing valid fits; D-47) |
| `lounge.presence.update` | `{ "participantId", "displayName", "action": "joined", "participantCount": 12, "connectionQuality": "good", "loungeRole": "listener", "muted": false }`. `action` is `joined`, `left`, `quality`, `role`, `muted`, `unmuted` or `removed` |
| `lounge.chat.message` | `{ "messageId", "type": "chat", "userId", "displayName", "body", "sentimentBucket": "positive", "tsSeconds": 42, "sentAt", "reactions": {} }` |
| `lounge.chat.typing` ➕ | `{ "userId", "displayName", "isTyping": true }` |
| `lounge.chat.reaction` ➕ | `{ "messageId", "emoji": "🔥", "count": 4, "userId", "on": true }` (`count` is 0 when the last one is removed) |
| `lounge.sentiment.score` | `{ "rollingScore": 0.72, "windowSeconds": 60, "sampleSize": 18, "trend": 0.2 }` |
| `lounge.soundclash.pending` ➕ | `{ "challengers": [{ "trackId", "submittedBy", "displayName" }] }` (empty once a battle ends) |
| `lounge.soundclash.open` | `{ "battleId", "openedBy": "ai" \| "host" \| "co_dj", "durationSeconds": 45, "closesAt": 1690000145000, "candidates": [{ "trackId", "submittedBy", "displayName" }], "tallies": { "t_2003": 0, "t_2005": 0 } }` |
| `lounge.soundclash.tally` ➕ | `{ "battleId", "tallies": { "t_2003": 5, "t_2005": 3 }, "totalVotes": 8 }` (at most 4 per second) |
| `lounge.soundclash.tie` ➕ | `{ "battleId": "b_7", "tiedTrackIds": ["t_2003", "t_2005"], "decideBy": 1690000155000 }` |
| `lounge.soundclash.resolved` | `{ "battleId", "winnerTrackId": "t_2003", "entryId", "tallies", "totalVotes", "tieBrokenBy": null \| "host" \| "ai" }` (D-54) |
| `lounge.segue.pending` ➕ | `{ "selectedTrackId", "selectionSource", "matchReason": { … }, "transitionScript", "generator", "approved", "needsApproval", "autoApprovesAt" }` |
| `lounge.ai.dj_announcement` | `{ "text", "relatedTrackId", "sourceEvents": ["evt_5561"], "generator": "llm" \| "template", "matchReason": { … }, "selectionSource": "ai", "ts" }`. `selectionSource` is `ai`, `host_pin`, `host_override` or `battle`. In `quiet` mode it goes to the snapshot feed only, not the socket |
| `lounge.ai.answer` ➕ | `{ "questionId", "askedBy", "askedByName", "question", "answer", "sourceEvents", "confidence", "generator", "latencyMs", "ts" }`. Answers are also kept in the snapshot's `chat` as `type: "ai_answer"` |
| `lounge.host.status` ➕ | `{ "state": "host_disconnected", "graceEndsAt": 1690000030000 }` or `{ "state": "promoted", "newHostId" }` |
| `lounge.settings.update` ➕ | Changed settings, including `locked` |
| `lounge.system.message` ➕ | `{ "code": "NO_VALID_SEGUE", "text" }` |
| `lounge.ack` ➕ | `{ "clientMsgId": "c-42" }`, plus `voted` and `entryId` for a vote, or `duplicate: true` when the id was already applied (acknowledged, not applied twice) |
| `lounge.error` ➕ | `{ "clientMsgId": "c-42", "code": "FORBIDDEN", "message" }` |
| `lounge.sync.pong` | `{ "clientSentAt", "serverReceivedAt" }` |

**Track details on updates (D-67).** An update that names a track (`trackId`, `selectedTrackId`, `relatedTrackId`, `winnerTrackId`, `candidates`, `tiedTrackIds`, and so on) may carry an optional `tracks` map in the same shape as the snapshot's, so a client that connected before the track existed can show its title and play its audio. It is attached for every such event except a `lounge.queue.update` with `reason: "vote"`, which stays small because a vote only reorders tracks already shown. The REST `GET /lounges/{id}/queue` never carries it. A client merges the map into what it knows and never removes a track.

`reason` in `lounge.queue.update` is one of `vote`, `segue`, `battle` (PRD) or `add`, `promote`, `remove`, `unfreeze`. `state` in `lounge.host.status` is `connected`, `host_disconnected`, `frozen` or `promoted`.

**Snapshot:**

```json
{
  "stateVersion": 118,
  "status": "live",
  "serverTime": 1690000047200,
  "nowPlaying": { "trackId": "t_2001", "startedAt": 1690000000000, "durationSeconds": 214, "currentTs": 47.2, "phase": "playing", "stateVersion": 118 },
  "segue": { "selectedTrackId": "t_2003", "selectionSource": "ai", "matchReason": { "bpmDeltaPct": 3.2, "camelotRelation": "adjacent", "energyFit": 0.81, "bpmRelation": "same tempo", "score": 0.82 }, "transitionScript": "…", "generator": "llm", "approved": true, "needsApproval": false, "autoApprovesAt": null },
  "aiFeed": [ { "text": "…", "relatedTrackId": "t_2003", "sourceEvents": ["evt_5561"], "generator": "llm", "matchReason": null, "selectionSource": "ai", "ts": 1690000000000 } ],
  "queue": [ { "entryId": "qe_91", "trackId": "t_2003", "position": 1000, "voteCount": 3, "pinned": false, "compatible": true } ],
  "soundclash": { "status": "open", "battleId": "b_7", "candidateTrackIds": ["t_2003", "t_2005"], "closesAt": 1690000145000, "tallies": { "t_2003": 5, "t_2005": 3 }, "myVote": "t_2003", "challengers": [] },
  "sentiment": { "rollingScore": 0.72, "windowSeconds": 60, "sampleSize": 18, "trend": 0.2 },
  "participants": [ { "userId": "u_501", "displayName": "Robin", "loungeRole": "host", "muted": false, "connectionQuality": "good" } ],
  "chat": [],
  "myVotes": ["qe_91"],
  "myEnergyVote": null,
  "myLikes": [],
  "settings": { "soundclashEnabled": true, "segueApprovalRequired": false, "locked": false, "aiVerbosity": "normal", "bpmTolerancePct": 8 },
  "host": { "state": "connected", "hostId": "u_501" },
  "tracks": { "t_2001": { "title": "Night Drive", "artist": "Nova Circuit", "durationSeconds": 214, "audioUrl": "/media/audio/t_2001.ogg", "acoustic": { "bpm": 124, "camelotKey": "8A", "energy": 0.78, "valence": 0.65 } } }
}
```

**Client rule:** apply queue state only if `stateVersion` is greater than the one already held, and replace the whole zone. A snapshot always replaces everything (the server may have restarted with a lower version). `serverTime` and the ping/pong exchange give the client its clock offset; `startedAt` and the offset give the playback position, and the client seeks only when its audio is more than 0.75 s away.

**Snapshot fields added in Phase 3:** `soundclash` is `null` with no battle and no waiting challengers, `{ "status": "collecting", "challengers": [...] }` while challengers wait, and the object above while open or tied (`status: "tie"` adds `tiedTrackIds` and `decideBy`). `chat` holds the newest 50 messages, oldest first, each with its reaction counts; older ones come from `GET /lounges/{id}/chat`. `myEnergyVote` and `myLikes` restore this person's own choices after a reconnect. Every Phase 3 event has an entry in `EVENT_PERMISSIONS` (D-54).

### 10.4 Client → server

| Event | Role | Payload |
|---|---|---|
| `lounge.sync.ping` | participant | `{ "clientSentAt": 1690000000123, "rttMs": 42 }` (`rttMs` optional: the last round trip, which sets the connection quality: under 100 ms good, under 300 fair, else poor) |
| `lounge.auth.refresh` ➕ | participant | `{ "accessToken" }`, which must be for the same user |
| `lounge.chat.send` | participant, not muted | `{ "body" }`, 1–500 characters |
| `lounge.chat.typing` | participant, not muted | `{ "isTyping": true }` |
| `lounge.chat.react` | participant | `{ "messageId", "emoji" }` |
| `lounge.energy.vote` | participant | `{ "direction": "up" }` or `"down"` |
| `lounge.queue.vote` | participant | `{ "entryId" }` (toggles) |
| `lounge.queue.add` | co_dj+ | `{ "trackId" }` |
| `lounge.queue.promote` | co_dj+ | `{ "entryId" }` |
| `lounge.queue.remove` | co_dj+ | `{ "entryId" }` |
| `lounge.track.like` ➕ | participant | `{ "trackId", "liked": true }` |
| `lounge.soundclash.submit` | participant | `{ "trackId" }` |
| `lounge.soundclash.vote` | participant | `{ "battleId", "trackId" }` (changeable) |
| `lounge.soundclash.open` | co_dj+ | `{ "durationSeconds": 45 }` |
| `lounge.soundclash.force_resolve` | co_dj+ | `{ "battleId" }` |
| `lounge.soundclash.tiebreak` | host | `{ "battleId", "trackId" }` |
| `lounge.segue.approve` | co_dj+ | `{ "selectedTrackId" }` |
| `lounge.segue.reject` | co_dj+ | `{ "selectedTrackId" }` |
| `lounge.ai.ask` | participant | `{ "question" }` |
| `lounge.mod.mute` | host | `{ "userId", "muted": true }` |
| `lounge.mod.remove` | host | `{ "userId" }` |
| `lounge.mod.lock` | host | `{ "locked": true }` |
| `lounge.mod.transfer_host` | host | `{ "userId" }` |
| `lounge.mod.set_co_dj` | host | `{ "userId", "isCoDj": true }` |

### 10.5 WebSocket error codes

| Code | Meaning |
|---|---|
| `INVALID_PAYLOAD` | Failed validation |
| `UNKNOWN_EVENT` | Event name not recognised |
| `TOKEN_EXPIRED` | Send `lounge.auth.refresh`, then retry |
| `FORBIDDEN` | Role too low |
| `MUTED` | Muted by the Host |
| `RATE_LIMITED` | Chat: 5 per 5 s. Votes: 10 per 5 s. Pings: 6 per 10 s. Every event together: 100 per 10 s per connection |
| `ROOM_FROZEN` | Host disconnected; queue changes paused |
| `ALREADY_QUEUED` | Track is already in Next Up |
| `SEGUE_INCOMPATIBLE` | Soundclash entry breaks a rule; `message` says which |
| `SOUNDCLASH_DISABLED`, `BATTLE_ACTIVE`, `BATTLE_CLOSED`, `NOT_ENOUGH_CANDIDATES`, `TOO_CLOSE_TO_OUTRO` | Battle state errors |
| `STALE` | The segue or battle being acted on is no longer current |
