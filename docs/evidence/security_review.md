# Security pass: pre-release checklist (SECURITY.md section 9)

Date: 2026-12-17 17:02 · Commit: 24e9298 (+ uncommitted scripts) · Reviewer: the assistant that wrote the code, so this is a self-review, not an independent one.

| # | Item | Result | How it was checked |
|---|---|---|---|
| 1 | RBAC matrix matches section 2 | **Pass, 124/124** | `rbac_matrix.txt`: 31 actions x 4 roles over real sockets and REST; signed-out requests to the 10 REST routes all return 401 |
| 2 | Every route has auth or is public on purpose | **Pass** | `test_route_audit_and_rbac.py` (`test_every_route_is_authenticated_or_explicitly_public`, `test_the_public_list_has_no_stale_entries`, `test_no_token_means_401`) |
| 3 | Every inbound WS event is in the permission map | **Pass** | `test_every_client_event_has_a_permission_entry_and_a_payload_model`; the matrix run also exercised 21 events |
| 4 | Full-history secret scan | **Pass** | 39 commits scanned with `git log --all -p`. The Anthropic key and the JWT secret from `.env` appear 0 times (exact-value search). Pattern hits are only: a fake key in a config test, the `change-me` placeholder in `.env.example`, and the scan commands written in docs and the pre-commit hook |
| 5 | `.env` untracked, `.env.example` placeholders only | **Pass** | `git ls-files` lists only `.env.example`; `git check-ignore` confirms `.env` is ignored by `.gitignore` line 2 |
| 6 | Weak or placeholder `JWT_SECRET` refused at start | **Pass** | `test_config.py::test_short_jwt_secret_is_refused`, `test_placeholder_jwt_secret_is_refused` |
| 7 | `<script>` in chat, names and questions is inert | **Pass for chat, questions and track titles** | `test_gateway_social.py` (chat), `test_ai_ask.py` (question), `test_tracks_and_admin.py` (title). The React UI renders all text as text. Display names are cleaned by `sanitize_line` on the server. Not tested: a browser actually rendering a hostile display name |
| 8 | No `dangerouslySetInnerHTML` in the frontend | **Pass** | `architecture.test.ts` scans every source file |
| 9 | Refresh reuse revokes the family | **Pass** | `test_reusing_an_old_refresh_token_revokes_the_whole_family` |
| 10 | CORS and WebSocket Origin checks reject other origins | **Pass** | `test_cors_allows_only_the_frontend_origin`, `test_cookie_endpoints_refuse_a_foreign_origin`, `test_a_page_on_another_origin_is_refused` |
| 11 | INFO logs hold no tokens, passwords, prompts or chat bodies | **Pass on this run** | Ran `live_social_check` (chat, questions, three logins) and searched the 34 log lines it produced for the chat text, the questions, `eyJ` (JWT prefix), `Bearer`, `password`, `sk-ant` and the seed host password: 0 matches each. The WebSocket access line contains the random `sessionId`, which is not a credential |
| 12 | `pip-audit` and `npm audit` reviewed | **Pass** | `npm audit`: 0 vulnerabilities. `pip-audit` on the 76 pinned packages from `pip freeze` in the backend container (run from a throwaway container so it is not a project dependency, with `--no-deps`): no known vulnerabilities |
| 13 | Seed passwords documented as development-only | **Pass** | `docs/SETUP.md` line 70 |

## Not covered

- No independent reviewer, no penetration test, no fuzzing beyond the unit and integration tests.
- The key pasted into the first message of this project is in the git-ignored `.env` only. It was shared in chat, so it should be rotated when the project is finished.
- The audit tools check known advisories only.
