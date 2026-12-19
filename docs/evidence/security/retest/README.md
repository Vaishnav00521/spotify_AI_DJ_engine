# Phase 7 re-test evidence

Date: 2026-12-19 · Code under test: commit `2200d4e` plus the uncommitted Dockerfile pins (numeric `USER`, `pip==26.3.1`, `npm@12.2.3`) · Machine: VAISHNAV_005, Windows 11, Docker Desktop. Baseline outputs from Phase 2 and Phase 4 are one folder up. The results are summarised in [SECURITY_AUDIT.md](../../../SECURITY_AUDIT.md) section 12.

| File | Command | Notes |
|---|---|---|
| `bandit.txt` | `bandit -r backend/app` (host) | 8,246 lines scanned |
| `ruff_security.txt` | `ruff check --select S app` (backend container) | |
| `semgrep.json`, `semgrep_run.log` | `semgrep scan --metrics=off --config p/python --config p/fastapi --config p/react --config p/typescript --config p/secrets --config p/jwt backend frontend scripts docker docker-compose.yml` (excluding `node_modules`, `.venv`, `.env`) | `semgrep/semgrep` image, 262 rules, 291 files |
| `eslint_security.txt` | `eslint --no-config-lookup -c <eslint-plugin-security recommended> frontend/src` | tests excluded, as in Phase 2 |
| `pip_audit.txt` | `pip-audit -r backend/requirements.lock --no-deps --disable-pip` | 68 pinned packages |
| `npm_audit.txt` | `npm audit --prefix frontend` | |
| `hadolint.txt` | `hadolint backend/Dockerfile frontend/Dockerfile` | empty file means no finding |
| `trivy_config.txt` | `trivy config` on a copy of both Dockerfiles and `docker-compose.yml` | |
| `trivy_fs.txt` | `trivy fs --scanners vuln,secret,misconfig` on a copy of the Git-tracked files | `.env` is not tracked, so it was not copied |
| `trivy_image_backend.txt`, `trivy_image_frontend.txt` | `trivy image --severity MEDIUM,HIGH,CRITICAL --ignore-unfixed --scanners vuln` on the rebuilt images | |
| `gitleaks_history.*` | `gitleaks git <repo> --redact` | 124 commits; author email blanked |
| `gitleaks_worktree.*` | `gitleaks dir <repo> --redact` | includes the git-ignored `.env` and `.venv`, values redacted; author email blanked |
| `ws_abuse.txt` | `python scripts/security/ws_abuse.py` | header inside the file |
| `http_probe.txt` | `python scripts/security/http_probe.py` | header inside the file |
| `pytest_full.txt` | `pytest -q` in the backend container | header inside the file |

No real secret value appears in any file in this folder; the check compared every value in `.env` and in the isolated instance's environment against all files under `docs/`.
