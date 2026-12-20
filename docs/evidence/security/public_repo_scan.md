# Public repository scan

Date: 2026-12-20. The repository was found to be public. Scope: all 162 commits on `main` and the tracked files at `805d7c8`. No secret value appears in this file.

| Check | Method | Result |
|---|---|---|
| Secret scanner over every commit | gitleaks (docker image, `--redact`, `--log-opts=--all`), 161 commits, 3.9 MB | 2 findings, both `password = "..."` fixtures in `frontend/src/pages/AuthMotion.test.tsx` and `frontend/src/pages/auth/helpers.test.tsx`; test passwords, not credentials |
| Provider key shapes in history | `git log --all -G` for Anthropic, Google, GitHub, Slack, AWS key shapes and PEM private keys | Only `sk-ant-fake...` test fixtures (6 occurrences). No other shape |
| Database URLs with passwords in history | regex over `git log --all -p`, passwords masked | Placeholders and test values only (`nobody`, `aidj`, `${POSTGRES_USER}` forms); none equals a value in `.env` |
| Real values from the local `.env` | Every secret-like entry (14, including URL passwords) searched as an exact string in all history and all tracked files | Matches only `VITE_API_URL` and `VITE_WS_URL`, which are `localhost` addresses, not secrets |
| Files that should never be committed | `git log --all --name-only` | `.env`, `AGENTS.md`, `.claude` and key files were never committed; only `.env.example` and `.env.production.example` |
| Third-party personal data | email pattern over tracked files | None (only `example` and test addresses) |
| Local machine details | grep for user directories, machine names, LAN addresses | A Windows user directory in 3 evidence files; replaced with `<repo>`. Still present in older commits |
| Third-party branding | grep | The word appears only in 3 frontend tests that check it is absent from the UI; the screenshots PDF filename carried it and was renamed |

## Open items and what was decided

1. `docs/PRD.md` is a Markdown copy of a source document marked "Confidential: Internal Intern Program Use", in every commit since the early history. Decision (D-83): keep it, at the owner's choice.
2. Every commit carries the author's personal email address in its metadata. Decision: rewrite history to the GitHub no-reply form; prepared in a scratch clone, not pushed.
3. The PDF rename and the path scrub change the current files; older commits keep the old names and paths until the rewritten history replaces them.
4. `docs/security/HARDENING_BACKLOG.md` lists known open weaknesses (INF-08, INF-09 and others) in public. Accepted for now; revisit before a deployment goes live.
5. No `LICENSE` file existed. Added: MIT.
