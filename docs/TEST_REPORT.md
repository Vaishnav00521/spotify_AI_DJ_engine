# Test report

What was run, what it showed, and what was **not** shown. Raw output for every line is in `docs/evidence/`; each file starts with its command, date, commit and machine.

**Self-review caveat.** One developer and one AI assistant wrote the code, the tests, the datasets and this report. The datasets (sentiment, Q&A questions, interactions, track notes) are synthetic and were drafted by the assistant, and the developer has not reviewed them. Accuracy figures are therefore optimistic by an unknown amount. The security review is a self-review, not an independent one.

---

## 1. Summary

| Area | Result | Target | Verdict |
|---|---|---|---|
| Backend tests | 1246 passed (10 more: the liveness route, the one-line log, the image's home directory and the access audits, D-86; the full run took 4 min 40 s and had no failures); 1236 passed (19 more for the client address and the database address forms, D-82; in the full run `test_the_background_loop_flushes_on_its_own_and_stop_flushes_the_rest` failed once while the machine was also running the frontend suite and Docker builds, and passed three times alone, so it is timing-sensitive under load, not a regression); 1217 passed (27 more than the 1190 after the deployment work: password reset, the learned scorer, the recommender bound and the new route in the access audits, D-78 to D-80); 1177 passed (166 security tests from the audit, D-76, and one seed test were added to 1010); 1010 passed (976 before the cover upload, D-75, which added 34); 976 passed (996 before D-73, when 49 Claude-specific and dev-adapter tests were replaced by 29 for the Gemini client; the 996 was 984 plus 12 for deleting tracks D-72) | all pass | Pass |
| Frontend tests | 887 passed (48 files; 4 more for the same-origin API address, D-82); 883 passed (47 files; 28 more for password reset, the back button and the connection fix, D-78, D-81); 855 passed (43 files; 827 before the cover upload, D-75, which added 28; 783 before the cover photographs, D-74, 44) | all pass | Pass |
| Type check and lint | `tsc --noEmit` clean; `ruff check` and `ruff format --check` clean (144 files) | clean | Pass |
| Coverage, `ai_dj` + `gateway` | 95% (lowest module `gateway/handlers.py` 86%), re-measured after D-66 | ≥ 80% | Pass |
| Harmonic validity (KPI-5) | Boundary tests and 1,200 randomised cases: every chosen segue satisfies the BPM and Camelot rules | 100% | Pass |
| RBAC matrix | 144 of 144 cells match SECURITY.md; signed-out requests to 15 routes all 401 | 100% | Pass |
| Live room check, Phase 2 | 18 of 18 | all | Pass |
| Live social check, Phase 3 | 24 of 24 (re-run after D-66) | all | Pass |
| Load test | 10 of 10 checks | all | Pass (one machine) |
| API latency | worst P95 12.9 ms | < 200 ms | Pass (one machine) |
| Every control does something (D-71) | Browser walk over 15 pages and states: no inert button or summary, 139 different links followed and none broken | no inert control, no broken link | Pass (host and admin accounts, motion Off; buttons that change data are listed and covered by unit tests) |
| Motion audit, production build (D-69) | 60 fps and no long task over 50 ms on 11 pages and states; no contrast miss (lowest 5.98:1); 24 reduced-motion page visits clean; 4 keyboard walks with a visible focus ring on every stop | 60 fps, no long task, AA contrast | Pass (one machine, no GPU); details and misses in `MOTION_PLAN.md` section 17 |
| Two-browser audio playhead (D-69) | median 1.8 to 15.2 ms with the room scene on, 7.8 to 45.5 ms with motion off; worst 65.6 ms | within 200 ms | Pass (one machine, one clock, loopback) |
| Motion bundle (D-69) | main script + CSS +28.95 kB gzip; +51.73 kB with the lazily loaded motion chunk | < 40 kB main bundle growth | Pass for the main bundle; over if the deferred chunk is counted |
| Postman / Newman | 46 requests, 55 assertions, 0 failed | 0 failed | Pass |
| Seed audio vs catalogue | tempo 59 of 60 within 3% (60 of 60 counting half/double); key 60 of 60 | ±3% | Pass |
| Security review | 13 of 13 checklist items, 0 secrets in 39-commit history, `npm audit` 0, `pip-audit` none | all | Pass (self-review) |
| **Sentiment accuracy (KPI-4)** | **83.3% (75 of 90) on the test split; 78.7% (118 of 150) on a second, never-tuned set** (76.7% and 68.7% with the lexicon alone) | ≥ 85% | **Missed** |
| **Recommender Precision@5 (KPI-6)** | **0.543** (95% interval 0.480–0.611) | ≥ 0.6 | **Missed** |
| Q&A retrieval | held-back set (`test2`, 50 questions, read once): **45 of 50 = 90.0%**, 21 of 21 off-topic questions refused; old scoring 36 of 50 = 72.0% | none set in the PRD | Reported; known limits in 4.3 |
| AI transition latency (KPI-2) | live Gemini, 6 lounges: median 612 ms, P95 900 ms, 6/6 by the model (template path earlier: P95 1.7 ms) | < 3 s | **Pass** (small sample, free tier) |
| Live model call | Gemini through the app's own client: 28 of 30 lines live, 6 of 6 in real lounges, a grounded Q&A answer over the socket (Claude was removed, D-73) | one verified call | **Pass** |
| Grounding review of ≥ 30 live outputs | 26 lines read on Gemini by the assistant (D-70); the app's check found all 30 of the latest run grounded | 0 invented facts | **Partly done** (not independent) |
| Pages viewed in a browser | Seven screens in headless Chrome at 1280 px and 375 px, then two real Chrome windows (host and listener) through the lobby, audio, vote, Q&A, Soundclash, mood, admin and a backend restart. One bug found and fixed (D-67). Audio between the two windows stayed within 11 ms. Not a person's walkthrough: nobody watched or listened (`visual_check.md`) | by eye and by script | Partly done |
| Walkthrough recording | Not done | EV-1..EV-3 | **Not done** |

---

## 2. Automated tests

| Command | Output file | Result |
|---|---|---|
| `docker compose exec -T backend python -m pytest -q -p no:cacheprovider` | `admin_upload_tests.txt` (after D-68; earlier runs: `phase4_track_facts_tests.txt` 901 passed, `phase4_qa_rescore_tests.txt` 899, `phase4_tests.txt` 896) | 936 passed in 139 s |
| `cd frontend; npx vitest run` | `motion_m6.txt` (earlier: `motion_m5.txt` 594, `motion_m4.txt` 489, `motion_m1_m3.txt` 460, `admin_upload_tests.txt` 275, `phase4_track_facts_tests.txt` 263) | 32 files, 622 passed (619 with `MOTION_TEST_LEVEL=reduced`; 3 assert the Off default) |
| `npx tsc --noEmit` | `phase4_tests.txt` | no errors |
| `ruff check .` and `ruff format --check .` | `phase4_tests.txt` | clean |
| `pytest --cov=app.ai_dj --cov=app.gateway` | `coverage.txt` | 95% of 2,802 statements; `qa.py` 97% |

The backend suite has unit tests (pure rules: matcher, queue state machine, sentiment, retrieval, scoring) and integration tests against a real PostgreSQL database and the gateway through a harness. No ordinary test calls a language-model service; they use `FakeLLM`, and the HTTP client is tested against a mock transport.

**Coverage scope.** The 95% covers the AI and gateway packages, where the rules live. It was not measured over the REST routes or the frontend, so do not read it as whole-project coverage.

**The tests that matter most for the invariants:**
- the matcher never returns a track outside the BPM or Camelot rule: boundary cases plus a randomised compliance test over 1,200 cases checked against a second, exact-fraction implementation (`test_compliance_over_1200_random_cases`);
- no database, network or model call happens under a room lock (the lock helper asserts it);
- every client event has an entry in `EVENT_PERMISSIONS`;
- the frontend source scan: only the client writes the room store, the queue is never sorted on the client, no `any`, no `dangerouslySetInnerHTML`, no token in the WebSocket URL, only `VITE_*` variables reach the frontend.

---

## 3. Live checks

These drive the running server with real WebSocket clients.

| Script | Result | What it proves |
|---|---|---|
| `live_room_check` | 18 of 18 | Three clients; snapshot first and under 2 s; concurrent votes converge to identical order and counts; a listener cannot promote; ending the lounge closes every socket with 4410 |
| `live_social_check` | 24 of 24 | Chat, typing, reactions, sentiment, moderation, Soundclash open → vote → resolve, grounded Q&A, analytics permissions |
| `rbac_matrix` | 144 of 144 | Every restricted action as listener, co-DJ, host and admin |
| `load_test` | 10 of 10 | See PERFORMANCE.md |
| `demo_chat_burst` | gauge 0.93 before; below 0.5 within 8.4 s and below 0.4 within 14.4 s of the first complaint | AC-2.3 (the room mood moves within the PRD's window) |
| `live_llm_check` | Earlier run: `fallback=billing`, 6 calls, 0 live, 6 template. Now (Gemini): 30 calls, 28 live, 2 refused by the app's own checks | Both the fallback and the live call work |

Bugs these found that unit tests had not: stray one-letter tokens diluting Q&A questions; a payload shape mismatch between the API document and the code (documents were corrected, D-54); rate-limit refusals when a script looped the whole catalogue; a form that wiped its own "Saved." message on re-render.

---

## 4. Missed targets, in detail

### 4.1 Sentiment: 83.3% and 78.7% against 85% (D-53, D-79)

**Second pass (D-79).** A trained classifier now sits on top of the lexicon. A new set of 150 messages (`test2`) was written first and the lexicon-only scorer scored 68.7% on it, once. The model was then chosen by cross-validation on the development and train rows only (86.9% on the untuned train rows, against 77.5% for the lexicon), frozen, and run once on each test set: **test 83.3% (75/90)**, **test2 78.7% (118/150)**. Both miss 85%. One author wrote every label, the lexicon and both test sets, and the uncertainty is about ±7 to ±9 points, so these are optimistic and the true value could be on either side of 85%. What remains wrong is mild dislike with no strong word and short questions that carry a positive word. Evidence: `docs/evidence/sentiment_eval.txt`, `sentiment_baseline_test2.txt`, `sentiment_eval_d53_lexicon_only.txt`.

**First pass (D-53), kept for the record.**


210 development and 90 test messages. Per class on the test split: positive recall 76.7%, neutral 93.3%, negative 60.0%; precision 88.5% / 60.9% / 100%. Most errors are negative or positive messages labelled neutral (the lexicon lacks the phrase). With 90 messages the 95% uncertainty is roughly ±9 points, so the true accuracy could plausibly be anywhere from about 68% to 85%.

How the number was reached (all in the file header, nothing hidden): plain VADER scored 78.1% on the dev split; the lexicon was extended while reading **dev** misses only (dev 95.2%); the test split was then looked at, scoring 75.6%; a bug in emoji handling was found by a unit test and fixed; the test split was looked at a second and last time (76.7%). No further tuning was done on it. The dev figure (95.2%) is **not** an honest estimate, because the lexicon was fitted to it.

### 4.2 Recommender: Precision@5 0.543 against 0.6 (D-58, D-80)

**Second look (D-80).** A recommender told each user's true genre group scores 0.571 on the same split, and the hybrid averages 0.565 against a bound of 0.589 over ten other synthetic populations (96%). Reaching 0.6 would need the held-out tracks to be distinguishable from tracks a user merely never played, which this data does not allow. SVD-smoothed collaborative filtering and sharper item similarity were scored on validation and did not help, so the model is unchanged. The target is kept as written.

**First pass (D-58), kept for the record.**


Hybrid 0.543 [0.480, 0.611]; collaborative-only 0.531 [0.469, 0.594]; content-only 0.251; popularity 0.120; random 0.104. The hybrid clearly beats the weak baselines and is statistically indistinguishable from collaborative-only. The interval touches 0.6, so the target is not excluded, but it is not shown either. The 688 interactions across 40 users are synthetic, with 25% deliberately off-taste, and the generator was written by the same assistant as the model, so the figure says little about real listeners.

### 4.3 Q&A retrieval: 90.0% on a fresh set, up from 72.0% (D-57, D-66)

There is no numeric Q&A target in the PRD. In Phase 4 the scoring was changed from cosine similarity to topic coverage (D-66) because cosine refused short questions, including the PRD's own example "Where's this sample from?". The change was judged on `test2`, 50 questions (29 answerable, 21 not) written before the new scoring existed and scored once: **old 36 of 50 (72.0%), new 45 of 50 (90.0%)**. The old scoring answered 9 of 21 off-topic questions; the new one answers none. Both miss 5 answerable questions, but not the same ones.

Read these with care:
- The first test split (26 questions) was read four times, so it is optimistic; it now scores 23 of 26 and is a regression check only. Dev (29 of 30) was tuned on.
- All 79 questions were written by the same assistant that wrote the scorer and the notes. A human-written set would likely score lower.
- Known limits: a question with several words that no note contains is diluted and refused (for example "Where does Honey Hours get its title?"); a question padded with chatter is refused; a definition question can pick the neighbouring note. I did not add stop words after seeing the misses, because `test2` is the held-back set.
- Earlier history: a tokenizer fix lowered the first test split from 20 of 26 to 19 of 26 because one question had been refused only through a bug; the lower figure was reported then.

---

## 5. Not done, and why

| Item | Reason | To close it |
|---|---|---|
| Live Claude call verified (D-44) | Closed by removal: Claude is no longer part of the app (D-73); the live call is verified on Gemini instead | A deployment that needs Claude would have to add a client for it |
| Grounding review of ≥ 30 live outputs | Done on a free model (Gemini), not Claude, by the assistant, not independently: 26 live lines, 20 clean, 6 minor, 0 false claims (`grounding_review_free.md`, D-70) | Repeat on Claude output, by someone other than the author |
| Visual check of every state in a browser | Done in headless Chrome for the main screens, the Soundclash battle, the Mellow mood and the admin form (`visual_check.md`). Not seen: other browsers, keyboard-only use, screen readers, real phones, listening by ear | Walk the five-minute demo in README |
| Audio in step across two browsers | Measured by reading both playheads (see above), never listened to by ear | Open two browsers on one lounge and listen |
| Motion on a GPU, a phone, Safari or Firefox, or in a headed browser | Every motion figure is from headless Chrome with software rendering on one machine | Open the app on the target devices and watch it |
| Walkthrough recording (EV-1..EV-3) | Task 4.11 is the owner's | Record the demo |
| Cross-platform setup | Only Windows + Docker was run (clean clone, 2026-12-17) | Run the quick start on macOS or Linux |
| Load beyond 50 sockets, soak, real network | Out of scope | Re-run `load_test` on the target host |

---

## 6. Clean-clone result

A fresh clone at commit `9e6a6c4` started with the documented steps (plus `DB_HOST_PORT=5435` because this machine already uses 5432): build 3 min 50 s, health ok, 60 audio files, seed ok, login 200, audio served, `live_social_check` 24 of 24, `rbac_matrix` 124 of 124, backend suite 896 passed. One documentation gap was found (the 5432 conflict) and fixed. Details: `clean_clone.txt`.
