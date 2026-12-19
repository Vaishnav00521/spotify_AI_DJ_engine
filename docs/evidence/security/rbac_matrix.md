# RBAC matrix

Command: pytest tests/security/test_rbac_matrix.py (in-process gateway and API, test database)
Result: 3 tests passed, 0 mismatches against the independently written expected table
Date: 2026-12-19
Commit: c148c60 (working tree plus the uncommitted audit files)
Machine: VAISHNAV_005, Windows 11, Docker Desktop; backend container
Target: isolated instance on 127.0.0.1:8001 inside the backend container, database ai_dj_security_test
LLM: FakeLLM only, no live model call
Secrets: redacted to the last four characters; the test database URL is replaced by a placeholder

## REST routes (six callers)

| Route | Needs | anonymous | outsider | listener | co_dj | host | admin |
|---|---|---|---|---|---|---|---|
| `GET /health` | public | allow 200 | allow 200 | allow 200 | allow 200 | allow 200 | allow 200 |
| `GET /health/gateway` | public | allow 200 | allow 200 | allow 200 | allow 200 | allow 200 | allow 200 |
| `GET /users/me` | user | deny 401 | allow 200 | allow 200 | allow 200 | allow 200 | allow 200 |
| `PATCH /users/me` | user | deny 401 | allow 422 | allow 422 | allow 422 | allow 422 | allow 422 |
| `GET /users/me/likes` | user | deny 401 | allow 200 | allow 200 | allow 200 | allow 200 | allow 200 |
| `GET /users/me/dashboard` | user | deny 401 | allow 200 | allow 200 | allow 200 | allow 200 | allow 200 |
| `GET /recommendations/me` | user | deny 401 | allow 200 | allow 200 | allow 200 | allow 200 | allow 200 |
| `GET /tracks` | user | deny 401 | allow 200 | allow 200 | allow 200 | allow 200 | allow 200 |
| `GET /tracks/{T}` | user | deny 401 | allow 200 | allow 200 | allow 200 | allow 200 | allow 200 |
| `GET /tracks/{T}/compatible` | user | deny 401 | allow 200 | allow 200 | allow 200 | allow 200 | allow 200 |
| `GET /tracks/{T}/acoustic-profile` | user | deny 401 | allow 200 | allow 200 | allow 200 | allow 200 | allow 200 |
| `PUT /tracks/{T}/like` | user | deny 401 | allow 200 | allow 200 | allow 200 | allow 200 | allow 200 |
| `DELETE /tracks/{T}/like` | user | deny 401 | allow 200 | allow 200 | allow 200 | allow 200 | allow 200 |
| `POST /lounges` | user | deny 401 | allow 422 | allow 422 | allow 422 | allow 422 | allow 422 |
| `POST /lounges/join` | user | deny 401 | allow 422 | allow 422 | allow 422 | allow 422 | allow 422 |
| `GET /lounges/{L}` | member | deny 401 | deny 403 | allow 200 | allow 200 | allow 200 | allow 200 |
| `GET /lounges/{L}/queue` | member | deny 401 | deny 403 | allow 200 | allow 200 | allow 200 | allow 200 |
| `GET /lounges/{L}/chat` | member | deny 401 | deny 403 | allow 200 | allow 200 | allow 200 | allow 200 |
| `GET /analytics/lounges/{L}` | member | deny 401 | deny 403 | allow 200 | allow 200 | allow 200 | allow 200 |
| `POST /lounges/{L}/ai/ask` | member | deny 401 | deny 403 | allow 422 | allow 422 | allow 422 | allow 422 |
| `POST /lounges/{L}/ai/segue` | co_dj | deny 401 | deny 403 | deny 403 | allow 422 | allow 422 | allow 422 |
| `PATCH /lounges/{L}/settings` | host | deny 401 | deny 403 | deny 403 | deny 403 | allow 422 | allow 422 |
| `POST /lounges/{L}/start` | host | deny 401 | deny 403 | deny 403 | deny 403 | allow 200 | allow 409 |
| `POST /lounges/{L}/end` | host | deny 401 | deny 403 | deny 403 | deny 403 | allow 409 | allow 409 |
| `POST /admin/tracks` | admin | deny 401 | deny 403 | deny 403 | deny 403 | deny 403 | allow 422 |
| `DELETE /admin/tracks/{T}` | admin | deny 401 | deny 403 | deny 403 | deny 403 | deny 403 | allow 409 |
| `PUT /admin/tracks/{T}/acoustic-profile` | admin | deny 401 | deny 403 | deny 403 | deny 403 | deny 403 | allow 422 |
| `POST /admin/tracks/{T}/timeline` | admin | deny 401 | deny 403 | deny 403 | deny 403 | deny 403 | allow 422 |
| `POST /admin/tracks/{T}/audio` | admin | deny 401 | deny 403 | deny 403 | deny 403 | deny 403 | allow 422 |
| `POST /admin/tracks/{T}/cover` | admin | deny 401 | deny 403 | deny 403 | deny 403 | deny 403 | allow 422 |
| `DELETE /admin/tracks/{T}/cover` | admin | deny 401 | deny 403 | deny 403 | deny 403 | deny 403 | allow 204 |
| `POST /admin/recommender/retrain` | admin | deny 401 | deny 403 | deny 403 | deny 403 | deny 403 | allow 202 |

## WebSocket events and handshakes

| Event | Needs | listener | co_dj | host | admin |
|---|---|---|---|---|---|
| `lounge.sync.ping` | listener | allow | allow | allow | allow |
| `lounge.auth.refresh` | listener | allow | allow | allow | allow |
| `lounge.queue.vote` | listener | allow | allow | allow | allow |
| `lounge.queue.add` | co_dj | deny | allow | allow | allow |
| `lounge.queue.promote` | co_dj | deny | allow | allow | allow |
| `lounge.queue.remove` | co_dj | deny | allow | allow | allow |
| `lounge.segue.approve` | co_dj | deny | allow | allow | allow |
| `lounge.segue.reject` | co_dj | deny | allow | allow | allow |
| `lounge.chat.send` | listener | allow | allow | allow | allow |
| `lounge.chat.typing` | listener | allow | allow | allow | allow |
| `lounge.chat.react` | listener | allow | allow | allow | allow |
| `lounge.energy.vote` | listener | allow | allow | allow | allow |
| `lounge.track.like` | listener | allow | allow | allow | allow |
| `lounge.soundclash.submit` | listener | allow | allow | allow | allow |
| `lounge.soundclash.vote` | listener | allow | allow | allow | allow |
| `lounge.soundclash.open` | co_dj | deny | allow | allow | allow |
| `lounge.soundclash.force_resolve` | co_dj | deny | allow | allow | allow |
| `lounge.soundclash.tiebreak` | host | deny | deny | allow | allow |
| `lounge.ai.ask` | listener | allow | allow | allow | allow |
| `lounge.mod.mute` | host | deny | deny | allow | allow |
| `lounge.mod.remove` | host | deny | deny | allow | not probed (would change the host) |
| `lounge.mod.lock` | host | deny | deny | allow | allow |
| `lounge.mod.transfer_host` | host | deny | deny | allow | not probed (would change the host) |
| `lounge.mod.set_co_dj` | host | deny | deny | allow | allow |

| Handshake | Result |
|---|---|
| authenticated, not a member | closed (4403, 'You have not joined this lounge') |
| no token | closed (4401, 'Missing token') |
| malformed token | closed (4401, 'Invalid or expired token') |

