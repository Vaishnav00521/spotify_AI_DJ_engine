# Hardening backlog

What remains after the security audit of AI DJ Studio (audited at `c148c60`, fixed in D-76, re-tested in Phase 7; see [SECURITY_AUDIT.md](../SECURITY_AUDIT.md) section 12). None of these items is a Critical, High or Medium finding. Each one is either an accepted trade-off, a residual the fixes could not remove, or a check that was out of reach.

Priority: **P1** do before any deployment beyond localhost; **P2** worth doing soon; **P3** nice to have.

## 1. Outside the repository (owner action)

| Priority | Item | Why |
|---|---|---|
| P1 | Revoke the Anthropic key that was pasted into chat early in the project | It is not in the repository or history, but it left the machine and stays valid until revoked |
| P1 | Confirm the GitHub repository is private | The history is clean of secrets, but the project is graded work |
| P3 | Delete the unused `FREE_LLM_API_KEY` line in `.env` (INF-14) | Nothing reads it and it is no longer passed to the container; a second copy of a key is one more place to leak it |

## 2. Residuals found by the re-test

| Priority | Item | Evidence | Suggested fix |
|---|---|---|---|
| P2 | A token sent in a WebSocket URL is still written to Uvicorn's access log, although the server now refuses it (4401). Only a client that ignores the protocol would do this; the shipped frontend never does | `retest/ws_abuse.txt` (the line is redacted) | Run Uvicorn with `--no-access-log` and rely on the structured request log, or add a log filter that drops query strings |
| P2 | Image scan: the frontend image still carries the npm CLI's own `tar`, `glob` and `minimatch` (28 fixable) and the TypeScript native compiler binary built with an older Go standard library (31 fixable) | `retest/trivy_image_frontend.txt` | These are development tools in a development image and are not reachable from a request. Rebuild when npm and `@typescript/native` ship updates, or serve a static production build from a minimal image |
| P3 | Image scan: the backend image reports `setuptools 70.3.0` (one High, one Medium). It is the copy vendored inside pip and listed in pip's bill of materials, not an installed package; `import setuptools` fails in the image | `retest/trivy_image_backend.txt` | Clears when pip updates its vendored copy; nothing to do in the project |
| P3 | Base images are pinned by tag, not by digest | `backend/Dockerfile`, `frontend/Dockerfile` | Pin `@sha256:` digests and let a bot propose updates |
| P3 | **Fixed in D-81.** In the development build, opening a lounge sometimes shows "This tab was replaced by a newer connection". React StrictMode mounts the room client twice; both sockets share a session id, and if the first join finishes last on the server, the live socket is the one replaced. Production builds do not double-mount. Reliability, not security | Seen while taking screenshots on 2026-12-19; backend log shows two joins with one session id within milliseconds | Defer the first `open()` by a tick and cancel it in `stop()`, or have the server keep the socket whose handshake arrived last |

## 3. Accepted trade-offs

| Item | Reason |
|---|---|
| Registration says "email already registered" (part of SEC-006) | A sign-up form has to say so; 5 registrations per hour per address bound enumeration |
| Four-character invite codes still work (SEC-007) | Existing lounges keep their codes; new codes have 6 characters and failed joins are limited per address |
| Model compliance with the SEC-004 fix is "Needs review" | `<` and `>` are stripped so the delimiter cannot be closed, but no live model call was made (fake model only) |

## 4. Informational notes still open

From section 6 of the report. INF-15 (no healthcheck) was closed by the SEC-010 fix; INF-14 is in section 1.

| Priority | Ref | Item |
|---|---|---|
| P2 | INF-17 | Behind a proxy on another host, start Uvicorn with `--forwarded-allow-ips` set to that proxy, or every caller shares one rate-limit key. Vercel plus Render: handled in the application with `EDGE_SHARED_SECRET` and `TRUSTED_PROXY_HOPS` (D-82), unverified on the real platforms until the first deploy |
| P2 | INF-09 | REST role checks ignore `left_at`; a member who left keeps read access until removed |
| P2 | INF-08 | Refresh tokens slide for 7 days with no absolute session limit |
| P2 | INF-12 | No account deletion or data export |
| P3 | INF-01 | Names and chat can hold bidirectional or zero-width characters (visual spoofing; React renders text only) |
| P3 | INF-02 | `/health/gateway` is public (counters only) |
| P3 | INF-03 | Uploads are checked by their first bytes only; `nosniff` and fixed content types keep the rest inert |
| P3 | INF-04 | `_next_number` builds SQL with an f-string; both callers pass literals |
| P3 | INF-05 | 13 `assert` statements vanish under `python -O` |
| P3 | INF-06 | The model client retries once without `response_format` after a 400 |
| P3 | INF-07 | Close reasons reveal whether a lounge exists or has ended |
| P3 | INF-10 | Likes need no listening (affects only the liker's own recommendations) |
| P3 | INF-11 | Ten simultaneous start calls give 3 successes; no row lock (host only, no damage seen) |
| P3 | INF-13 | Timeline notes have no count limit and can hold newlines (admin only) |
| P3 | INF-16 | `iat` is not checked against the future and there is no `nbf` |

## 5. Checks not done

| Item | Why |
|---|---|
| OWASP ZAP baseline | Not run in this audit |
| Live model behaviour against the prompt-injection set | Fake model only, by your instruction |
| Headed browsers, phones, Safari and Firefox | Only headless Chrome was driven |
| A production-like deployment (TLS, reverse proxy, secure cookies on) | None exists; the settings are in place (`APP_ENV`, `COOKIE_SECURE`, HSTS when cookies are secure) but were exercised only by tests |
