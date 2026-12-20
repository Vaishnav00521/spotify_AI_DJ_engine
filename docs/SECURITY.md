# Authentication & Security

How AI DJ Studio identifies users, decides what they may do, and protects data. Covers PRD §10.1 (NFR-S1 to S5).

**Status:** specification, implemented and reviewed in Phase 4. The checklist result, the full-history secret scan and the dependency audits are in `docs/evidence/security_review.md`; the permission matrix result is in `docs/evidence/rbac_matrix.txt`. The review was done by the authors of the code, not independently.

---

## 1. Token model

| | Access token | Refresh token |
|---|---|---|
| Format | JWT, HS256 | 256-bit random string |
| Lifetime | 15 minutes | 7 days, rotated on each use |
| Held by the client | In memory only | `HttpOnly; SameSite=Strict; Path=/api/v1/auth` cookie |
| Held by the server | Not stored | SHA-256 hash |
| Claims | `sub`, `role`, `jti`, `iat`, `exp` | None |

Verification pins the algorithm (`algorithms=["HS256"]`) and requires `exp`, `iat`, `sub` and `jti`. `JWT_SECRET` must be at least 32 bytes; the app refuses to start otherwise, or if it still has the `.env.example` placeholder value.

### Refresh and reuse detection

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API
    participant D as Database

    B->>A: POST /auth/refresh (cookie R1)
    A->>D: find hash(R1), lock the row
    alt R1 is valid and unused
        A->>D: revoke R1, store R2 in the same family
        A-->>B: new access token, cookie R2
    else R1 was already used
        A->>D: revoke the whole family
        A-->>B: 401 REFRESH_REUSED
    end
```

Replaying a used token means it was probably stolen, so every session from that login ends. Two tabs refreshing at once would look the same, so the client allows only one refresh at a time across tabs, using the Web Locks API.

### Passwords

- bcrypt through `pwdlib`, run in a worker thread so hashing does not stall live rooms.
- 10 characters minimum, 72 UTF-8 bytes maximum (bcrypt's limit). Longer input is rejected, never truncated.
- Login does the same work, and returns the same error, whether or not the email exists.

---

## 2. Roles

`listener < co_dj < host < admin`

Host and Co-DJ apply **to one lounge**. Admin is global.

```
effective_role(user, lounge) =
    admin                      if users.role == 'admin'
    lounge_participants.role   if an active participant
    none                       otherwise
```

Giving someone a global `host` role would make them Host of every room, so that value grants nothing outside a lounge (D-03). No endpoint can set `users.role`; the admin account comes from the seed script.

### Permission matrix

| Action | Listener | Co-DJ | Host | Admin |
|---|:-:|:-:|:-:|:-:|
| Chat, react, vote, energy vote, ask the AI | ✓ | ✓ | ✓ | ✓ |
| Submit to and vote in Soundclash | ✓ | ✓ | ✓ | ✓ |
| Add, promote, remove queue entries | ✗ | ✓ | ✓ | ✓ |
| Open or force-resolve a battle | ✗ | ✓ | ✓ | ✓ |
| Approve or reject a segue; `POST /ai/segue` | ✗ | ✓ | ✓ | ✓ |
| Break a Soundclash tie | ✗ | ✗ | ✓ | ✓ |
| Mute, remove, lock, transfer Host, set Co-DJ | ✗ | ✗ | ✓ | ✓ |
| Start, end, change settings | ✗ | ✗ | ✓ | ✓ |
| Track admin (create, edit, upload audio, **upload or remove a cover**, **delete**), retrain the recommender | ✗ | ✗ | ✗ | ✓ |
| View another lounge's analytics | ✗ | ✗ | ✗ | ✓ |

This table is the expected result for `scripts/rbac_matrix.py`.

**Routes added in D-71 need a sign-in and nothing more**, because each acts only on the caller's own data or on public catalogue facts: like and unlike a track, list my likes, change my own display name (nothing else about the account can be changed through it), and list tracks compatible with a track. They are in the 401 list of `tests/integration/test_route_audit_and_rbac.py`, which fails if any route is missing from it. The matrix stays at 128 cells because it covers actions that depend on a role. Applying changed lounge settings to a running room stays host-only (the REST route is host-only, and the room is changed only after it has accepted the change).

Extra rules: the Host cannot remove or mute themselves, nobody can remove an admin, and Host can only be transferred to a current participant.

---

## 3. Enforcement

**REST:** FastAPI dependencies on every route: `get_current_user`, `require_admin`, `require_lounge_role("co_dj")`. A test lists all routes and fails if one has neither an auth dependency nor an entry in the public list.

**WebSocket:** one permission map in `gateway/handlers.py` covers every inbound event. An event missing from the map is refused.

```python
EVENT_PERMISSIONS: dict[str, Role] = {
    "lounge.queue.vote": Role.LISTENER,
    "lounge.queue.promote": Role.CO_DJ,
    "lounge.soundclash.force_resolve": Role.CO_DJ,
    "lounge.mod.remove": Role.HOST,
    # ... every event in API.md section 10.4
}
```

For each event the server checks, in order: token not expired → still a participant → role high enough → not muted (chat) → rate limit → payload valid → room not frozen. The role is read from live room state, not from the token, so a demotion takes effect at once. When a token expires mid-session, the client sends `lounge.auth.refresh` with a new one (D-11).

**Handshake:** the token is checked before any room data is sent. On failure the server accepts and immediately closes with a 44xx code, because closing earlier hides the reason from browsers (D-10). The `Origin` header must match the configured frontend, since browsers do not apply CORS to WebSockets. Tools that send no `Origin` are allowed; they still need a valid token.

The UI hides controls a user cannot use. That is convenience, never protection.

---

## 4. Input handling

| Input | Validation | Sanitising |
|---|---|---|
| Chat | 1–500 characters | `nh3.clean(text, tags=set())`, then entities are decoded back to plain text, trimmed, control characters removed |
| AI question | 1–300 characters | Same |
| Display name, vibe | 1–40 / 1–60 characters | Same |
| Acoustic profile | Ranges and the 24 key codes, in Pydantic **and** database CHECKs | Not applicable |
| Audio upload | 25 MB limit, type checked from content, server-generated filename | Served with a fixed audio content type and `nosniff` |
| Cover upload | 5 MB limit, PNG, JPEG or WebP checked from content (SVG and GIF are refused), server-generated filename | Served with a fixed image content type and `nosniff`; the page shows it in an `<img>` or a CSS background, never as a document |
| Emoji reaction | Must be in a fixed list | Not applicable |
| IDs | Pattern check | Not applicable |

- **XSS:** React escapes text. `dangerouslySetInnerHTML` is banned by a lint rule. Sanitising strips markup on the server as a second layer. `nh3` escapes `&` as `&amp;`, so the result is decoded again with `html.unescape`; otherwise "R&B" would be stored as `R&amp;B` and shown literally. Decoding is safe because React escapes on output.
- **SQL injection:** queries go through SQLAlchemy with bound parameters; raw SQL strings are not used.
- Unknown request fields are rejected (`extra="forbid"`).
- WebSocket messages over 16 KB are refused.

---

## 5. LLM safety

Chat and questions are untrusted text that may try to steer the model.

- User text is placed inside `<question>` tags and the system prompt says to treat it as data. `<` and `>` in user text are escaped, so it cannot close the tag.
- The model has no tools, no database access and no ability to act. The worst case is a bad sentence.
- Output must match a schema. Source IDs not supplied by the server are removed.
- Output is sanitised and length-limited like any other text before it is stored or broadcast.
- No personal data is sent: only track metadata, match figures and the question. No names, emails or user IDs.
- Chat used for sentiment is scored locally and never leaves the server.
- The provider is a third party. On a free tier it may use what it receives to improve its products, so a listener's question text can leave the system and be kept there. Use a paid key, or no key (templates), where that is not acceptable (D-73).

Prompt injection cannot be fully prevented. These measures limit what a successful attempt can do.

---

## 6. Secrets

| Rule | How |
|---|---|
| `.gitignore` is the first commit | Phase 0, task 0.1 |
| Secrets only in the environment | `config.py` reads them with pydantic-settings as `SecretStr` |
| `.env.example` has placeholders only | Reviewed in the checklist |
| Commits are scanned | Pre-commit hook on staged changes |
| History is scanned | Before every push and in Phase 4 |

```bash
git diff --cached | grep -iE "sk-ant|secret|password="     # staged changes
git log -p --all | grep -iE "sk-ant-|JWT_SECRET=.{8,}"     # full history
```

The first command also matches harmless lines such as variable names. Read the matches and stop if any contains a real value.

**If a secret is committed:** revoke it first, then rewrite history. A secret that reached a remote must be treated as public, whatever is done to the history.

---

## 7. Transport, CORS and rate limits

- CORS allows only `FRONTEND_ORIGIN`, with credentials. Never `*`.
- Cookie endpoints also check `Origin`, as CSRF defence beyond `SameSite=Strict`.
- Locally, traffic is plain HTTP. Any networked deployment needs HTTPS/WSS and `COOKIE_SECURE=true`.

| Target | Limit | Keyed by |
|---|---|---|
| Login | 10 per 15 min | IP + email |
| Register | 5 per hour | IP |
| Join by code | 10 per min | User |
| Chat | 5 per 5 s | User |
| Votes | 10 per 5 s | User |
| AI questions | 5 per min | User |

Invite codes have about a million combinations (32⁴), so the join limit is what prevents guessing. Limits are held in memory, which is sufficient for one worker.

---

## 8. Threats considered

| Threat | Defence | Residual risk |
|---|---|---|
| Stolen access token | 15-minute life, memory only | Usable until it expires |
| Stolen refresh token | HttpOnly, rotation, reuse detection | Works until the real user next refreshes |
| Forgotten or guessed password reset | There is no email, so an admin (or the operator on the server) creates a one-time link: 256-bit token, only its SHA-256 stored, 60-minute life, single use, a newer link cancels older ones, redeeming ends every session of the account, 10 attempts per address per 15 minutes, token in the URL fragment | Anyone who holds a live link can set that password, so it must be passed privately. An admin can reset another admin (logged) |
| Role escalation | Server checks on every route and event; matrix test | Low |
| Vote stuffing | One vote per user, database key | One person can register several accounts |
| Stored XSS in chat | Sanitise on input, escape on output | Low |
| Prompt injection | Section 5 | Odd wording is possible; actions are not |
| Invite guessing | 6-character codes, per-account and per-address limits, lock, removal | Low |
| Slow or flooding client | Bounded queues, 32 KiB frames, per-connection message and ping limits, 5 sockets per account | No protection against large-scale DoS (out of scope) |
| Leaked `?token=` in logs | The token is accepted only in the subprotocol; a query token is refused | Low |
| Spending on the model | Per-user, per-lounge and daily call budgets; templates when spent | A small, bounded number of calls |
| Database compromise through the API | The API connects as a role that cannot create or drop anything | A bug could still read and write rows |

---

## 9. Pre-release checklist

- [ ] `scripts/rbac_matrix.py` matches §2 at 100%; output saved to `docs/evidence/rbac_matrix.txt`
- [ ] Every route has an auth dependency or is on the public list
- [ ] Every inbound WebSocket event is in the permission map
- [ ] Full-history secret scan is clean
- [ ] `.env` is untracked; `.env.example` has placeholders only
- [ ] App refuses to start with a weak or placeholder `JWT_SECRET`
- [ ] `<script>` in chat, names and questions is stored and shown as harmless text
- [ ] No `dangerouslySetInnerHTML` in `frontend/src`
- [ ] Refresh reuse revokes the family
- [ ] CORS and WebSocket `Origin` checks reject other origins
- [ ] `APP_ENV=production`, an https `FRONTEND_ORIGIN`, `APP_DB_PASSWORD` set, and the API connected as `aidj_app`, not the owner
- [ ] `pytest -m security` passes in full (D-76)
- [ ] INFO logs contain no tokens, passwords, prompts or chat bodies
- [ ] `pip-audit` and `npm audit` reviewed
- [ ] Seed passwords are documented as development-only
