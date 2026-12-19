# Phase 2: automated scans and triage

Date: 2026-12-19 · Commit scanned: `c148c60` (clean tree apart from the audit documents) · Machine: Windows 11, Docker Desktop, tools in isolated scopes (host venv in the scratchpad, official Docker images, a temporary npm install that was not saved to `package.json`).

Redaction: gitleaks ran with `--redact`; trivy skipped `.env`; `.env` values were never printed. A check of every file under `docs/` found no secret value from `.env` and no provider-key pattern.

## Tools and versions

| Tool | Version | Scope |
|---|---|---|
| gitleaks | v8.30.1 | all history (120 commits, 2.62 MB) and the working tree |
| git (cross-check) | built-in | every commit searched for provider key shapes and credential assignments |
| bandit | 1.9.4 | `backend/app` (8,014 lines) |
| ruff `--select S` | ruff 0.17.8 | `backend/app` |
| semgrep | 1.189.0, 262 rules, metrics off | packs python, fastapi, react, typescript, secrets, jwt; 313 git-tracked files |
| eslint + eslint-plugin-security | v9.39.5, plugin 4.2.1 | `frontend/src` without tests |
| pip-audit | 2.10.1 | 68 installed backend packages (frozen from the container) |
| npm audit | npm bundled with Node | `frontend/package-lock.json`, production and all |
| hadolint | 2.17.0 | both Dockerfiles |
| trivy | 0.77.0 | filesystem (vuln, secret, misconfig), config (Dockerfiles and compose), both built images |

Not run: OWASP ZAP (optional in the brief; Phase 4 covers the dynamic side with the pytest and script tests).

## Raw output

`docs/evidence/security/`: `gitleaks_history.json`, `gitleaks_worktree.json`, `bandit.txt`, `ruff_security.txt`, `semgrep.json`, `semgrep_run.log`, `eslint_security.txt`, `pip_audit.txt`, `npm_audit.txt`, `hadolint.txt`, `trivy_fs.txt`, `trivy_config.txt`, `trivy_image_backend.txt`, `trivy_image_frontend.txt`, `routes_dump.txt`.

## Results and triage

| Tool | Raw results | True positive | False positive | Duplicate | Notes |
|---|---|---|---|---|---|
| gitleaks, history | 2 | 0 | 2 | 0 | Both are the string `Fourteen-Chars-9` typed into a password-strength unit test (`AuthMotion.test.tsx`, `helpers.test.tsx`, commit `b6c36d2`) |
| gitleaks, working tree | 19 | 0 | 11 | 2 | 6 are in `.env` (expected: untracked and git-ignored, `git ls-files` lists only `.env.example`); 11 are test vectors inside third-party packages in `backend/.venv` (numpy, pyjwt, sqlalchemy, git-ignored); 2 repeat the history hits |
| git cross-check, key shapes | 1 shape in 108 commits | 0 | 1 | 0 | `sk-ant-fake-for-test-1234567890` in `backend/tests/unit/test_config.py`, a fake fixture removed with the Claude client (`ab80c95`). No real Gemini, Anthropic, Groq or OpenRouter key shape anywhere in history |
| git cross-check, credential assignments | 8 file and name pairs | 0 | 8 | 0 | `.env.example` placeholders (`change-me*`), a test-only `JWT_SECRET` in `tests/conftest.py`, and an env reference in `docker-compose.yml` |
| pip-audit | 0 of 68 packages | 0 | 0 | 0 | No known vulnerabilities |
| npm audit | 0 | 0 | 0 | 0 | 9 production and 14 development packages, production and full audit both clean |
| bandit | 16 | 0 | 15 | 1 | 13 x B101 (`assert` used to narrow `Optional` types or state an invariant; none guards a permission), 2 x B311 (`random` in the synthetic-data and evaluation scripts, not security use), 1 x B608 (same line as the semgrep hit) |
| ruff S | 13 | 0 | 13 | 0 | All S101, the same asserts as bandit |
| semgrep | 1 | 0 | 0 | 1 | `avoid-sqlalchemy-text` at `services/tracks.py:171`: an f-string whose identifiers (`id`, `tracks`, `t_`) are literal arguments at the only two call sites, so no user input reaches it. Kept as an Info note because the helper would be unsafe if a later caller passed user data |
| eslint-plugin-security | 31 warnings, 0 errors | 0 | 31 | 0 | All `detect-object-injection`: bracket access on plain objects keyed by server-issued ids (track ids, message ids, client message ids). No `__proto__` path was seen and assigning a primitive to `__proto__` is ignored. Info |
| hadolint | 0 | 0 | 0 | 0 | Both Dockerfiles clean at the default level |
| trivy fs, vulnerabilities | 0 | 0 | 0 | 0 | `package-lock.json` clean; no Python lock file exists to scan (see P2-3) |
| trivy fs, secrets | 0 | 0 | 0 | 0 | `.env` skipped on purpose |
| trivy fs and config, misconfiguration | 4 | 4 | 0 | 0 | See P2-1 and P2-5; the compose file has no trivy check |
| trivy image, backend | 44 fixable, medium or high | see P2-2 | 0 | 0 | Debian 13.8: 39 (28 medium, 11 high), `pip` 25.0.1: 5 medium |
| trivy image, frontend | 43 + 28 + 31 fixable | see P2-2 | 0 | 0 | Debian 12.15: 43 (25 medium, 18 high); two Node and Go sections inside the image's own tooling (`tar`, `glob`, `minimatch`, Go `x/text` and stdlib): 6 medium and 22 high, 11 medium and 20 high |

Totals: 160 raw results from the code and secret scanners, 0 real secrets, 0 vulnerable application dependencies (Python or npm), 0 exploitable code patterns. The only true positives are about the build and the deployment.

## True positives carried to Phase 5 (pre-findings)

| Ref | What | Evidence | Indicative severity |
|---|---|---|---|
| P2-1 | Both images run as root: no `USER` instruction | trivy DS-0002 on `backend/Dockerfile` and `frontend/Dockerfile`; confirms the Phase 0 lead | Low (development images; matters if reused for production) |
| P2-2 | The built images carry fixable OS and tooling CVEs because they were not rebuilt on current base images; none is in a package the application imports | trivy image counts above; `pip-audit` and `npm audit` clean for the application's own dependencies | Low |
| P2-3 | Python dependencies are floors only (`>=`) in `pyproject.toml` and there is no lock file, so builds are not reproducible and `pip-audit` cannot run on a pinned list; `docs/TESTING.md` says `pip-audit` runs "against the pinned requirements" | no `requirements*.txt`, `uv.lock` or `poetry.lock` in `backend/`; frozen list had to be taken from the container | Low |
| P2-4 | `.env` holds a second copy of the Gemini key as `FREE_LLM_API_KEY` that no code reads, and compose passes the whole file into the backend container, so the duplicate is in the container environment | `.env` line names (values not shown); `env` names inside the container | Info |
| P2-5 | No `HEALTHCHECK` in either Dockerfile | trivy DS-0026 | Info |
| P2-6 | `_next_number` builds SQL with an f-string around caller-supplied identifiers | bandit B608, semgrep, `services/tracks.py:168` | Info (not exploitable today) |
| P2-7 | `assert` is used for runtime invariants in the gateway and the AI service; Python's `-O` flag would drop them | bandit B101 (13) | Info |

## Coverage of the Phase 0 leads

Still open for Phase 3 (a scanner cannot answer them): the WebSocket query token and URL logging, unlimited WebSocket events, REST `ai/ask` limiter, rate-limit key and proxy headers, security headers and CSP, `/docs` exposure, the `/media` mount, the superuser database role, mass assignment, IDOR, vote integrity, race conditions, prompt injection, LLM cost bound, invite-code brute force.

## Positive observations from the scans

- No secret has ever been committed in 120 commits; `.env` was never tracked.
- No vulnerable Python or npm dependency (68 and 23 packages).
- No `subprocess`, `eval`, `exec`, `pickle` or unsafe YAML in the backend; no `dangerouslySetInnerHTML` or `innerHTML` in the frontend.
- Every use of SQLAlchemy `text()` in the backend takes a constant string (health check, column defaults, one index expression), except `_next_number`, whose identifiers are literals at both call sites. Checked with grep on 2026-12-19.
