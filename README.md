# AI DJ Studio

A listening room where the queue is alive. People vote tracks up and battle them head to head, while an AI DJ picks a next track that really mixes with the current one, says why, and reads the mood of the chat.

> **Status: all four phases are complete, followed by three rounds of product work** (admin forms, a motion upgrade, and making every control do something), then track deletion, an animated lounge journey, photograph covers for every track and an admin cover upload. Backend 1010 tests and frontend 855 pass; the RBAC matrix is 140 of 140. Results are in [docs/TEST_REPORT.md](docs/TEST_REPORT.md) and [docs/PERFORMANCE.md](docs/PERFORMANCE.md); an honest look back is in [docs/RETROSPECTIVE.md](docs/RETROSPECTIVE.md); progress and every recorded decision are in [docs/IMPLEMENTATION.md](docs/IMPLEMENTATION.md) and [docs/DECISIONS.md](docs/DECISIONS.md).

| | |
|---|---|
| **Track** | A, Full-Stack (PRD §4.3) |
| **Stack** | Option C: React 18 · FastAPI · native WebSockets · PostgreSQL 16 (PRD §8) |
| **AI** | Google Gemini (`gemini-3.5-flash-lite`) through an OpenAI-compatible endpoint, with a built-in fallback so the app runs without a key. Groq and OpenRouter work too (D-73) |

### What is not done or not met

- **Two targets are still missed and reported:** sentiment accuracy 83.3% on the original test split and 78.7% on a new, never-tuned one, against 85% (D-53, D-79), and recommender Precision@5 0.543 against 0.6 (D-58). The second is above what any model can score on this data: a recommender told each user's true taste scores 0.571 (D-80).
- **The PRD names the Claude API; the product uses Gemini.** The Anthropic account never had credit, so Claude was removed and the AI DJ moved to Gemini (D-73, a recorded deviation). The PRD itself is unchanged.
- **The live model path is verified on one machine and a free tier:** 28 of 30 direct calls and 6 of 6 lines in real lounges came from the model (median about 600 ms, P95 900 ms; [evidence](docs/evidence/live_llm_gemini.txt)). The free tier is rate limited, so the app falls back to templates while a limit is in force, and it may use what it receives to improve Google's products. Nobody other than the author has read the lines against their notes.
- **Cover upload limits (D-75):** the server cannot decode images (no Pillow in the locked stack), so the browser does the resizing and the server only checks the type and the 5 MB ceiling. Nothing checks that an uploaded picture is free to use; only the seeded photographs are credited.
- **Nobody has watched the app on real screens.** Pages were driven by headless Chrome (two windows, which found and fixed one bug, D-67). No phone, no Safari or Firefox, no headed browser, and no walkthrough recording yet.

---

## What it does

- **Live shared queue.** Votes reorder the queue on the server, and everyone sees the same order at the same moment.
- **Mixes that work.** The AI DJ only picks tracks within ±8% tempo (or half/double time) and in a compatible key on the Camelot wheel. This is enforced in code.
- **Explains itself.** Each transition comes with a short line, the reasons behind it, and the track notes it used.
- **Answers questions.** "Where's this sample from?" gets a sourced answer, or an honest "I don't have anything on that".
- **Reads the room.** Chat mood moves a live gauge and changes which tracks are favoured.
- **Soundclash.** Challenge the next track, vote against the clock, and the winner plays next.
- **Afterwards.** Session analytics, a taste profile, personal recommendations, and "Run it back" to start a new lounge from a past one.

## What was added since Phase 4

**Every control does something** ([D-71](docs/DECISIONS.md), [plan](docs/FUNCTIONALITY_PLAN.md)). A browser walk found no inert button and no broken link (139 links followed).
- **Library:** search plus tempo, energy and key filters, with paging; the filters live in the address, so a view can be shared.
- **Track page:** facts, notes, a preview player, like, start a lounge from the track, send it to a running lounge, and tracks that mix well with it (checked by the same tempo and key rules as the DJ).
- **Liked tracks, a profile** (display name), a main navigation, and "Suggested for you" cards that open, play, like and start a lounge.
- **Host lounge settings** that change a running lounge for everyone, live.

**Admin** ([D-68](docs/DECISIONS.md), [D-72](docs/DECISIONS.md))
- Create a track, edit its acoustic profile, upload audio (type-checked by content, 25 MB limit), **upload or remove a cover image** (D-75), and **delete a track**.
- A track that any lounge has used is refused with a clear message, so old lounges and summaries stay readable. Deleting also removes the track's likes, plays, notes and audio file.

**Motion and visual upgrade** ([D-69](docs/DECISIONS.md), [plan](docs/MOTION_PLAN.md))
- Animated backgrounds on every page, an animated sign-in and create-account scene, a shared header with an account menu, and motion in the dashboard, the lounge (a beat-driven room scene, generated cover art, Soundclash and chat effects), the summary and Admin.
- **Motion setting in the account menu:** Auto (follows the device), Full, Reduced or Off. Reduced and Off remove every loop and make every state instant.
- Measured on the production build: 60 fps and no long task. The motion code loads lazily (22.8 kB gzip).

**Cover photographs** ([D-74](docs/DECISIONS.md), [credits](docs/CREDITS.md))
- Every track has a real photograph as its cover (60 CC0 or public-domain photos from Wikimedia Commons): in the library, suggestions, queue, Soundclash, as the spinning vinyl label, and as a soft glow behind the now-playing panel. The sign-in page, home, library, waiting room and empty Liked page carry a photograph too.
- Text over any photograph reaches 4.5:1 contrast, measured on the encoded files and checked by tests. A track with no photo falls back to the generated art.

**Admin cover upload** ([D-75](docs/DECISIONS.md), [how to use it](#using-the-cover-upload))
- An admin can give any track its own cover, which matters most for tracks created after the seeded 60. PNG, JPEG or WebP up to 5 MB, checked by content, not by name.
- The browser crops it to the centre square and shrinks it before sending (a 3 MB photo went up as 212 kB), and the picture shows everywhere the built-in covers do. Removing it brings the built-in cover, or generated art, back.
- A new column on tracks (migration `0002`), two admin-only routes, and the cover address in every track shape and in the room's track details. The RBAC matrix grew to 140 cells.

**Creating a lounge, then going live** ([D-72](docs/DECISIONS.md), [plan §18](docs/MOTION_PLAN.md))
- A short **"Lounge created" ceremony** with the invite code (skippable), then an animated **waiting room**: people orbit a logo as they join, a Share button, and a checklist that ticks itself.
- Starting the lounge plays a **going-live moment**; lounge panels arrive in a stagger.
- **Transitions everywhere:** forward pages rise and Back slides, the navigation highlight glides between links, track lists arrive in turn, and links and buttons share one base transition.
- With Reduced or Off, the ceremony becomes a toast and the loops stop.

**The language model** ([D-73](docs/DECISIONS.md)): Claude was removed. The AI DJ's lines and answers come from Gemini by default, or Groq or OpenRouter, or any OpenAI-compatible service, chosen with `LLM_PROVIDER` and `LLM_API_KEY` in `.env`. Every line is still checked for grounding and length, and the app works without a key.

**Smaller things:** an SVG favicon.

**Security audit** ([docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md), [D-76](docs/DECISIONS.md)): no Critical or High finding; the 14 findings were fixed. The API now runs as a restricted database role, both containers run as a normal user, sockets and logins are rate limited, and API responses carry browser-hardening headers. `.env` needs one more value, `APP_DB_PASSWORD` (see [docs/SETUP.md](docs/SETUP.md)).

**Password reset** ([D-78](docs/DECISIONS.md)): there is no email service, so an admin creates a one-time reset link for an account on the Admin page (or the operator prints one with `python -m scripts.reset_password --email …`). The link works once for an hour, ends every session of that account, and carries its token in the part of the address that is never sent to a server. A "Forgot your password?" link on the sign-in page explains this.

**A back button on every page** ([D-81](docs/DECISIONS.md)): in the header of every signed-in page, above the sign-in card, and on the not-found page. It is disabled when there is nothing earlier in the visit. The development-build "tab replaced by a newer connection" message is fixed too.

**Sentiment and recommender, second pass** ([D-79](docs/DECISIONS.md), [D-80](docs/DECISIONS.md)): sentiment now adds a trained classifier to the lexicon and rose from 68.7% to 78.7% on a fresh held-out set (and from 76.7% to 83.3% on the old one); both are still below 85%. The recommender needed no change: its target is above the ceiling of the data.

**Numbers now:** backend 1236 tests, frontend 887, RBAC matrix 144 of 144, 60 built-in covers and 5 page photographs (1.7 MB in all), decisions D-1 to D-82.

```mermaid
flowchart LR
    B[React client] <-->|WebSocket| G[Queue & State Gateway]
    B -->|REST| A[API]
    G --> E[AI DJ Engine]
    A --> E
    E --> C[Language model API]
    G -->|batched| D[(PostgreSQL)]
    A --> D
```

---

## Quick start

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/), running.

```powershell
Copy-Item .env.example .env
# Edit .env: set JWT_SECRET, POSTGRES_PASSWORD, APP_DB_PASSWORD, DATABASE_URL and the SEED_* passwords.
# If PostgreSQL already runs on this machine's port 5432, also set DB_HOST_PORT=5435 and use 5435
# in TEST_DATABASE_URL (the containers still talk to each other on 5432).
docker compose up --build -d
docker compose exec backend python -m scripts.generate_audio
docker compose exec backend python -m scripts.seed
```

Open http://localhost:5173 and sign in as `host@example.com`, using the password you set. The Admin page needs the admin seed account.

Full instructions, every setting, and running without Docker: **[docs/SETUP.md](docs/SETUP.md)**.

Run the tests (Windows: `.\tasks.ps1 test`):

```powershell
docker compose exec backend python -m pytest -q          # 1236 tests
cd frontend; npx vitest run                              # 887 tests
```

---

## Five-minute demo

Use a normal window as **Host** and a private window as **Listener**.

1. **Create and join.** Host presses "Create lounge" (try it from the track page of "Night Drive"). Watch the creation ceremony, then the waiting room. Listener joins with the code and appears in the orbit; the checklist ticks as the room fills.
2. **Go live.** Host adds three tracks and presses Start the lounge. Listener votes for the last one, and it rises in both windows.
3. **Soundclash.** Listener submits a challenger and Host opens the battle. Both vote, and the winner takes the next slot. Do this early: battles must finish before the track's last 30 seconds.
4. **Mood.** Run `docker compose exec backend python -m scripts.demo_chat_burst --code SP-XXXX` (your lounge's code) and watch the Room mood panel. It chats as the Co-DJ seed account for about 75 seconds: warm messages, then complaints. The gauge turns to "Mellow" about 14 seconds into the complaints.
5. **AI segue.** As the track ends, the AI DJ announces the next one. Open "Why this track?" for tempo, key, energy and sources.
6. **Ask.** On "Night Drive", "Where was the vocal chop sampled from?" gives a sourced answer with its note id. "Where's this sample from?" also works, and "Who won the 1998 World Cup?" is politely declined. Retrieval matches keywords, so a question with several words that no note contains can be refused; rephrase it with the thing you mean (D-66).
7. **Explore.** Open the Library, filter by tempo, like a track, and open "Mixes well with". Try the motion setting in the account menu.
8. **Afterwards.** Host ends the session, opens its analytics, and uses Run it back.
9. **Covers.** Sign in as the admin seed account, create a track in Admin, give it a cover (see below), then find it in the Library and start a lounge with it.

---

## Using the cover upload

Every seeded track already has a photograph. The upload is for tracks you create yourself, or to replace a seeded cover with your own picture.

**Before you start:** you need the admin account (`admin@example.com`, with the `SEED_ADMIN_PASSWORD` you set in `.env`). Only an admin sees the Admin page; a host or listener gets a refusal if they call the routes directly.

**Add or replace a cover**
1. Sign in as the admin and press **Admin** in the main navigation (next to Home, Library and Liked). Other roles do not see that link.
2. Under **Tracks**, choose the track in the **Track** box. (A new track appears there as soon as you create it.)
3. Find the **Cover** form, below the audio form. It shows the cover the track has now, and says whether it is an uploaded one.
4. Press **Cover image** and pick a PNG, JPEG or WebP file.
5. Press **Upload cover**. You see "Cover saved." and a toast, and the preview changes.

A photo of several MB is fine: the browser crops it to the centre square, shrinks it to at most 800 px and sends it as WebP before it leaves your machine. Choose a picture where the part you care about is in the middle.

**Remove a cover:** press **Remove cover** (it appears only when the track has an uploaded one). The built-in photograph comes back, or generated art if the track has none.

**Where it appears:** the track's row in the Library, Liked and "Suggested for you", the queue and Soundclash in a lounge, the vinyl label and the glow behind the player in a lounge and on the track page. People already in a lounge see the new cover on the lounge's next update; a page reload always shows it.

**If something goes wrong**

| You see | Why | What to do |
|---|---|---|
| "Choose an image first." | You pressed Upload cover with no file | Pick a file |
| "Use a PNG, JPEG or WebP image." | The file's content is not one of the three (a GIF, an SVG, audio, or text renamed to .png) | Export it as PNG, JPEG or WebP |
| "That image is over 5 MB." | Still over 5 MB after the browser's resize, or the browser could not resize it | Use a smaller picture |
| "The file is empty." | A zero-byte file | Pick another |
| "Couldn't upload the cover. Try again." under the buttons | The API is down or your session ended | Sign in again and retry |

**Through the API** (for scripts): `POST /api/v1/admin/tracks/{id}/cover` with a multipart field named `file`, and `DELETE` on the same path to remove it. Both need an admin token. The answer to the upload is `{ "coverAssetUrl": "/media/covers/t_2063.webp?v=..." }`. Details and error codes are in [docs/API.md](docs/API.md); the decision and its limits are in [D-75](docs/DECISIONS.md).

**Good to know:** the uploaded file is stored in the server's media folder (`media/covers/`), not in the repository, so it is not in git and is not listed in [docs/CREDITS.md](docs/CREDITS.md). Deleting the track deletes its cover file too.

---

## Documentation

| Document | Read it for |
|---|---|
| [PRD](docs/PRD.md) | Requirements and grading criteria |
| [Implementation plan](docs/IMPLEMENTATION.md) | Phases, decisions, risks, progress |
| [Decisions](docs/DECISIONS.md) | Every recorded decision and deviation (D-1 to D-75) |
| [Setup](docs/SETUP.md) | Installing and running |
| [Deployment](docs/DEPLOYMENT.md) | Putting it on one server with Docker Compose and HTTPS |
| [Deployment on Vercel and Render](docs/DEPLOYMENT_VERCEL_RENDER.md) | Frontend on Vercel, API and database on Render |
| [Architecture](docs/ARCHITECTURE.md) | How the system fits together |
| [Feature development](docs/FEATURE_DEVELOPMENT.md) | Exact rules, and how to add a feature |
| [Design](docs/DESIGN.md) | Screens, colours, interaction |
| [Motion plan](docs/MOTION_PLAN.md) | Motion system, backgrounds, the lounge journey, and the audit |
| [Image credits](docs/CREDITS.md) | Source, creator and licence of every photograph |
| [Functionality plan](docs/FUNCTIONALITY_PLAN.md) | The "every control does something" rule and what it built |
| [API](docs/API.md) | REST endpoints and WebSocket events |
| [Database](docs/DATABASE.md) | Schema and ER diagram |
| [Security](docs/SECURITY.md) | Authentication, roles, protection |
| [Integrations](docs/INTEGRATIONS.md) | The language model API and key libraries |
| [MCP](docs/MCP.md) | Optional tools for AI assistants |
| [Testing](docs/TESTING.md) | Test plan, evaluation, evidence |
| [Test report](docs/TEST_REPORT.md) | Results against each target |
| [Performance](docs/PERFORMANCE.md) | Load test and latency figures |
| [Retrospective](docs/RETROSPECTIVE.md) | What went well, what did not, what remains |
| [Debugging](docs/DEBUGGING.md) | Fixing common problems |

Evidence for every figure is in [docs/evidence/](docs/evidence/), including browser-run screenshots.

---

## Known limits

- **One server process.** Live rooms are held in memory, so the backend runs a single worker.
- **Crossfades are simulated.** Tracks are scheduled, not mixed as audio.
- **After a crash,** up to about a second of activity can be lost and the current track restarts.
- **Deleting a track** is refused once any lounge has used it, by design; a deleted track's id can be reused if it was the highest one.
- **Likes made outside a lounge** are not shown to a room that is already running.
- **Built for demonstration,** not as a public multi-tenant service.

## About the data

- Music is synthesised placeholder audio. **All artists, tracks and facts are fictional.**
- Most listening history is synthetic, and is described as such wherever results are reported.
- Sentiment labels: draft labels generated by the assistant, to be reviewed and corrected by the developer. *(Update this line once the review is done.)*

This is an independent internship project. It does not use or connect to Spotify's services, catalogue or data.

## Security and licence

- Report a vulnerability privately: see [SECURITY.md](SECURITY.md). Please do not open a public issue for it.
- No real credential is in this repository. `.env` is ignored by git; copy `.env.example` and fill in your own values.
- The code is released under the [MIT licence](LICENSE).
