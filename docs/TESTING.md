# Testing & QA

What is tested, how, and what counts as proof.

**Status:** built and run through Phase 4. Results are in [TEST_REPORT.md](TEST_REPORT.md) and [PERFORMANCE.md](PERFORMANCE.md), with raw output in `docs/evidence/`. The manual QA checklist in section 9 has not been walked through by a person.

---

## 1. Principles

1. **Test each feature straight after building it.** A task is not done until its tests have been run and pass.
2. **Test rules as pure functions.** Most logic needs no socket or database.
3. **Control time and randomness.** Inject the clock, seed every generator, never `sleep()` to wait for something.
4. **Never invent evidence.** Every figure in the docs comes from a script that was run, with its command and raw output saved.
5. **Report misses.** If a target is not met, give the real number and the reason.

---

## 2. Layers

| Layer | Location | Uses | Covers |
|---|---|---|---|
| Unit | `backend/tests/unit/` | Nothing external | Rules, scoring, state machine |
| Integration | `backend/tests/integration/` | Real PostgreSQL | REST, auth, constraints, analytics |
| WebSocket | `backend/tests/ws/` | Real app and sockets | Sync, presence, battles, permissions |
| Frontend | `frontend/src/**/*.test.tsx` | vitest, Testing Library | Store logic, key components |
| Evaluation | `backend/scripts/*_eval.py` | Datasets | Sentiment, recommender |
| Load | `backend/scripts/load_test.py` | Running system | Drift, fan-out, latency |

```bash
pytest                                             # all backend tests
pytest tests/unit -q                               # fast loop
pytest --cov=app/ai_dj --cov=app/gateway --cov-report=term-missing
pytest -m live_llm                                 # real API, costs a little, opt-in
npm test                                           # in frontend/
```

Target: **≥ 80% coverage** on `ai_dj/` and `gateway/`. Integration tests use PostgreSQL rather than SQLite, because the schema relies on partial indexes, JSONB and regex checks.

---

## 3. Unit tests

**`test_camelot.py`**
- All 24 codes parse. `0A`, `13B`, `8C`, `8a` and `""` are rejected.
- Every relation type, including the 12 ↔ 1 wrap in both letters.

**`test_matcher.py`**
- Exactly ±8% passes and just outside fails, for same, half and double time.
- A 2% tolerance rejects what 8% accepts. Asymmetry: 120 → 110.4 passes, 110.4 → 120 fails.
- The worked example gives 3.2, `adjacent`, 0.81.
- Ranking weights, recency penalty, tie-break order, and no valid candidate.
- Candidate order does not affect the result.
- **Randomised compliance:** at least 1,000 seeded scenarios. Every selected track is checked by a **separately written** rule checker inside the test, so a bug in the matcher cannot hide itself. Assert 100%, and assert that a reasonable share of scenarios did select something, so the test cannot pass by never choosing.

**`test_queue_state_machine.py`**
- Order by votes, pin above votes, battle winner above pin.
- Append, insert between, and renumber when the gap closes.
- `stateVersion` always increases.
- Next-track precedence, steps 1 to 6.
- Host states: freeze → promote the longest-connected Co-DJ; freeze with no Co-DJ; held votes applied afterwards; original Host returns as Co-DJ.

**`test_sentiment.py`**
- Slang, emoji, negation ("not bad"), repeated letters, capitals.
- Bucket edges at ±0.25. Empty room is 0.5. Weight halves at 20 s; messages expire at 60 s.
- Energy votes: one per user, ±0.20 limit.
- **Burst test** (AC-2.3): one positive message every 5 s until `S` > 0.65, then 15 negative; `S` < 0.4 within 60 s.

**`test_transitions_qa.py`** (with `FakeLLM`)
- Unknown source IDs are removed.
- No relevant notes → the model is **not called**.
- Timeout, rate limit, server error, refusal, cut-off and invalid JSON each give the template.
- A question containing `</question>` cannot close the tag.

**`test_soundclash.py`**
- 1 candidate refused, 2–4 accepted, 5th not included.
- Ineligible challenger refused with the reason; ineligible incumbent left out.
- Changing a vote does not count twice. Tie → Host, then AI after 10 s. Zero votes.
- Time limit respects the outro.

**`test_recommender.py`**
- Cold start, exclusions, and new interactions changing the rail after a retrain.

**`test_architecture.py`**
- `ai_dj/` imports nothing from `gateway/` or `api/`.

---

## 4. Integration tests

- **Auth:** register, login, refresh rotation, reuse revokes the family, logout, expired token, `role` in registration refused.
- **Contracts:** the three mandatory endpoints return the PRD §7.3 fields with the same names and types.
- **Admin validation:** each bad field gives a clear 422; several bad fields are all reported.
- **RBAC:** every restricted endpoint × 4 roles, generated from the permission matrix.
- **Route audit:** every route has an auth dependency or is listed as public.
- **Analytics:** a scripted session is compared with figures calculated independently from `queue_events`. They must match exactly.
- **Batch writer:** 1,000 votes cause a bounded number of writes; a failed flush is retried without duplicates.
- **Migrations:** upgrade → downgrade → upgrade.

---

## 5. WebSocket tests

| Test | Pass condition |
|---|---|
| Handshake | 4401, 4403, 4409 as documented |
| **Concurrent votes** | 10 clients vote on different tracks at once. Every client's final order equals the server's, at the same `stateVersion` |
| Late joiner | Full snapshot within 2 s |
| Reconnect | Same `sessionId` within 30 s: state restored, no second `joined` |
| Battle | Every client receives the same result and the same queue in one version |
| Permissions | Listener `force_resolve` and `promote` get `FORBIDDEN`; state unchanged |
| Demotion | A demoted Co-DJ loses rights at once, with the same token |
| Token expiry | Sensitive action refused, then works after `lounge.auth.refresh` |
| Slow client | One client stops reading; the others stay on time |
| Room isolation | Events in one lounge never reach another |
| XSS | `<script>` in chat arrives as harmless text |

---

## 6. AI quality checks

| Check | Command | Target | Evidence |
|---|---|---|---|
| Sentiment accuracy | `python -m scripts.sentiment_eval` | ≥ 85% on the test split | `sentiment_eval.txt` |
| Recommender | `python -m scripts.recommender_eval` | Precision@5 ≥ 0.6, with baselines | `recommender_eval.txt` |
| Q&A retrieval | `python -m scripts.qa_eval --split test2` | None set; report the figure (the `test` split was read four times; use `test2`) | `qa_eval.txt` |
| Live room, Phase 2 | `python -m scripts.live_room_check` | All checks pass | `live_room_check.txt` |
| Live room, Phase 3 | `python -m scripts.live_social_check` | All checks pass | `live_social_check.txt` |
| Mood response | `python -m scripts.demo_chat_burst [--code SP-XXXX]` | Gauge below 0.5 within the PRD window | `demo_chat_burst.txt` |
| Live model call | `python -m scripts.live_llm_check 30` | Real lines from the configured provider (needs `LLM_API_KEY`) | `live_llm_gemini.txt` |
| Seed audio | `python -m scripts.verify_audio_features` | ±3% of authored BPM | `audio_verification.txt` |
| Grounding | Manual read of ≥ 30 live outputs against the notes | 0 invented facts | `grounding_review.md` |

**Rules for honest evaluation**

- Tune on dev or validation data only. Look at the test split once settings are final.
- With 90 test messages, an 85% score is uncertain by about ±7 points. Report the count with the percentage.
- Report per-class precision and recall and the confusion matrix, not just accuracy.
- Report Precision@5 next to random and popularity baselines.

---

## 7. Performance

| Metric | Target | Script |
|---|---|---|
| Queue sync drift | < 100 ms | `load_test.py` |
| Fan-out at 50 clients | < 500 ms | `load_test.py` |
| Late-join snapshot | < 2 s | `load_test.py` |
| API P95, non-AI | < 200 ms | `api_latency.py` |
| AI transition P95 | < 3 s | `transition_latency.py` (template path until there is API credit) |

**How drift is measured:** every client notes when it receives each `stateVersion`. Drift for that version is the latest time minus the earliest. All clients run in one process, so they share a clock.

**Runs:** 10 clients in one room; 50 clients in one room; 5 rooms × 10 clients. Each includes simultaneous votes, a chat burst and a battle.

**Report:** P50, P95 and maximum; machine and client count; whether clients and server shared a machine (they will, so this is a best case for the network); and for AI latency, the share of lines that came from the template.

---

## 8. Security tests

`python -m scripts.rbac_matrix` runs 35 restricted REST and WebSocket actions as all four roles (140 cells) and compares with the [permission matrix](SECURITY.md#permission-matrix). It must match 100%. It also checks that signed-out requests to 14 REST routes get 401. Then complete the [pre-release checklist](SECURITY.md#9-pre-release-checklist); the result is in `docs/evidence/security_review.md`.

`backend/tests/security/` holds the audit's exploit and negative tests (166, marked `security`; `pytest -m security`): the access matrix for every REST route and WebSocket event, token forgery, cross-lounge access, upload abuse, WebSocket abuse, prompt-injection cases against the fake model, and one test per finding SEC-001 to SEC-014. `scripts/security/ws_abuse.py` and `scripts/security/http_probe.py` repeat the live attacks against an isolated instance; the audit and its evidence are in [SECURITY_AUDIT.md](SECURITY_AUDIT.md) and `docs/evidence/security/`. The suite empties its tables, so `TEST_DATABASE_URL` must never name the development database.

Other checks: the Postman collection (`docs/postman/`, run with Newman, includes a folder of RBAC rejections), `npm audit`, and `pip-audit` against the pinned requirements.

---

## 9. Manual QA

Do this in two browsers (one private window) before each checkpoint. **Not yet done by a person**: the boxes are deliberately unticked.

- [ ] Register, log in, refresh the page: still signed in
- [ ] Join by link while signed out: returned to the lounge after login
- [ ] Vote in one window: both reorder together
- [ ] Turn the network off and on: banner appears, then state is restored
- [ ] Close the Host window: countdown shows, Co-DJ is promoted after 30 s
- [ ] Let a track end: announcement, "why this track?", next track starts
- [ ] Ask an answerable question: answer shows its source
- [ ] Ask something not in the notes: polite "no data" answer
- [ ] Run a battle to the end: winner is next in both windows
- [ ] Force a tie: Host is asked, AI decides after 10 s
- [ ] Send a burst of negative chat: mood falls and the next choice reflects it
- [ ] Remove a listener: they leave and cannot rejoin
- [ ] Admin form: 0 BPM, key 13B and energy 1.5 are each refused clearly
- [ ] 375 px width, keyboard only, and reduced motion
- [ ] Unset the API credential and restart: everything still works

---

## 9a. What exists after Phase 2

| Area | Where | What it proves |
|---|---|---|
| Matcher | `tests/unit/test_matcher.py` | The BPM boundaries (tolerance 1 to 8, half and double time), the Camelot relations, the PRD golden example, ranking and ties, and 1,200 random cases checked against a second, exact-fraction implementation |
| Selection and queue | `test_selection.py`, `test_queue_state_machine.py` | Who plays next (D-05) and the queue's ordering, pins and sparse positions |
| AI line | `test_transitions.py`, `test_llm_client.py`, `tests/fakes.py` | Grounded ids, word limits, every fallback reason, 429 and billing back-off; `FakeLLM` only, no test calls the API |
| Gateway | `tests/integration/test_gateway_connection.py`, `test_gateway_playback.py`, `test_batch_writer.py` | Handshake and close codes, presence and resume, permissions, concurrent votes, slow-client isolation, the host-disconnect machine, approval mode, `NO_VALID_SEGUE`, write counts, restart rebuild. Time is a `FakeClock`, so nothing sleeps |
| REST | `test_ai_segue_api.py`, `test_route_audit_and_rbac.py` | The PRD example through HTTP, 422 cases, role checks, rate limit; every route is either public on purpose or needs a token |
| Frontend | `src/room/**/*.test.ts(x)` | Store rules (version gating, no sorting, optimistic votes), the client against a fake socket (reconnect, close codes, token refresh, clock sync), the console as each role, and a source scan that only the client writes the store |
| Live | `scripts/live_room_check.py`, `scripts/live_llm_check.py` | Three real WebSocket clients against the running server; real model calls (opt-in; free tiers are rate limited) |

Commands: `docker compose exec -T backend python -m pytest -q`, `cd frontend; npx vitest run`, and the two live scripts above (`python -m scripts.<name>`). **Do not edit backend files while a live script runs:** the dev server reloads and drops the sockets (close code 1012).

Known gaps, stated plainly: the audio staying in step was measured between two real headless Chrome windows (within 11 ms, `docs/evidence/visual_check.md`) but nobody has listened to it; the pages were driven and screenshot by the assistant, not walked through by a person; and live model output (Gemini, D-73) has been read against its notes only by the assistant, not by an independent reader. Phase 3 and 4 added `test_gateway_social.py`, `test_gateway_soundclash.py`, `test_qa.py`, `test_sentiment.py`, `test_recommender.py`, `test_analytics_summary.py` and the frontend `Social`, `Insights` tests; see [TEST_REPORT.md](TEST_REPORT.md) for the results.

---

## 9b. Motion and the test suite

The test setup (`frontend/src/test/setup.ts`) sets the motion level to **Off** before every test, stubs the canvas and clears toasts and the request counter. In Off, pages render their final state at once, so existing assertions on text and roles do not depend on timing, and exit animations never leave stale elements behind. Tests that exercise animation set the level to Full or Reduced themselves (`useMotion.setState({ setting: "full" })`). Canvas drawing is tested through pure functions and a recording fake context, because jsdom has no canvas. `frontend/src/motion/contrast.test.ts` fails if any background can drop text below 4.5:1 (areas) or primary text below 3:1 (thin lines). Browser measurements for the motion work are in `docs/evidence/motion_m1_m3.txt`.

**Motion audits** (M7) are browser scripts, not part of `vitest`: they drive headless Chrome through the real pages and record, per page, frame rate, long tasks, contrast of rendered text against its real surfaces, focusable elements inside `aria-hidden` regions and a keyboard walk, plus a reduced-motion walkthrough. They were run against the production build and their output is `docs/evidence/motion_m7.txt`; the scripts are throwaway and outside the repository. Re-run the equivalent on the target machine before relying on the figures.

Set `MOTION_TEST_LEVEL=reduced` to run the whole suite with the setup in Reduced instead (PowerShell: `$env:MOTION_TEST_LEVEL="reduced"; npx vitest run`). Three tests assert the Off default itself and fail in that run by design; the other 591 pass. Tests for a motion effect set the level to Full for that test only (`useMotion.setState({ setting: "full" })`) and check classes and attributes, not timing. Effects on items that were already in the room must also be tested for "does not animate on arrival", because the panels mount before the first snapshot.

## 9c. Every control does something (D-71)

`docs/FUNCTIONALITY_PLAN.md` section 1 is the rule. Unit tests cover each control's behaviour (`pages/Functionality.test.tsx`, `room/ui/LoungeFeatures.test.tsx`, `pages/library.test.ts`, and the backend `test_functionality_api.py`). On top of that, a browser walk (a throwaway script outside the repository, like the motion audits) opens every page, clicks every visible button and summary, follows every link, and reports any control that causes no navigation, no request and no change to the page. It skips, and lists, the buttons that change data (sign out, end a lounge, save, upload, run it back, and similar); those are covered by the unit tests. Repeated kinds on one page (for example 50 Run it back buttons) are sampled, two of each. Its output is `docs/evidence/functionality_walk.txt`. Re-run the equivalent whenever a page gains a control.

## 10. Evidence index

| PRD evidence | Source |
|---|---|
| EV-1 Live reordering | Recording (not yet made), and `load_test.txt` |
| EV-2 AI segue with Q&A | Recording (not yet made), and `live_social_check.txt` |
| EV-3 Soundclash battle | Recording (not yet made), and `live_social_check.txt` |
| EV-4 Sentiment shift | `demo_chat_burst.txt`, before and after |
| EV-5 Test report | `TEST_REPORT.md`, with `phase4_tests.txt` and `coverage.txt` |
| EV-6 Performance | `PERFORMANCE.md`, with `load_test.txt`, `api_latency.txt`, `transition_latency.txt` |
| EV-7 RBAC | `rbac_matrix.txt` |

Each file in `docs/evidence/` starts with the command, date, commit hash and machine.

---

## 11. Continuous integration

Once there is a remote, each push runs: secret scan → ruff and TypeScript checks → unit tests → integration and WebSocket tests with a Postgres service → frontend tests and build. CI has no API credential and needs none.
