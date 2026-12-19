# AI DJ Studio

A listening room where the queue is alive. People vote tracks up and battle them head to head, while an AI DJ picks a next track that really mixes with the current one, says why, and reads the mood of the chat.

> **Status: Phase 4 of 4 complete.** You can register, sign in, create a lounge, join it by code, vote on a shared queue that reorders live for everyone, chat (the room's mood shapes the AI DJ's next pick), run Soundclash battles, ask the DJ about the music, and see your taste, suggestions and a session summary. Two targets are missed and reported: sentiment accuracy (76.7% against 85%) and recommender Precision@5 (0.543 against 0.6). The live Claude call is not yet verified (no API credit); everything works with templates. Phase 4 added the load test (50 clients in one lounge: drift P95 2.7 ms on one machine), the RBAC matrix (128 of 128), API latency, a Postman collection, a security review and a clean-clone run. Not done: AI latency with a live Claude call (no credit), a person's walkthrough (the pages were driven by two real headless Chrome windows, which found and fixed one bug, D-67; nobody has watched or listened to them), and the recording. Results are in [docs/TEST_REPORT.md](docs/TEST_REPORT.md) and [docs/PERFORMANCE.md](docs/PERFORMANCE.md); an honest look back is in [docs/RETROSPECTIVE.md](docs/RETROSPECTIVE.md). Progress is tracked in [docs/IMPLEMENTATION.md](docs/IMPLEMENTATION.md). Every control in the app does something (D-71, [docs/FUNCTIONALITY_PLAN.md](docs/FUNCTIONALITY_PLAN.md)): there is a Library with search and filters, a page for each track (notes, preview, like, send to a lounge, tracks that mix well), liked tracks, a profile, a main navigation, working "Suggested for you" cards, links from taste tiles to the Library, Run it back for past lounges, and a host settings panel that changes a running lounge. A browser walk found no inert button and no broken link. A motion and visual upgrade is built and audited ([docs/MOTION_PLAN.md](docs/MOTION_PLAN.md), D-69): animated backgrounds on every page, an animated sign-in and create-account scene, a shared header with an account menu (motion setting: Auto, Full, Reduced or Off), page transitions, and motion in the dashboard, the lounge (a beat-driven room scene, generated cover art, Soundclash and chat effects), the session summary and Admin. Reduced and Off remove every loop and make every state instant. The audit (60 fps and no long task on the production build, text contrast, a reduced-motion walkthrough, bundle size) is in section 17 of the plan; it was measured headless on one machine with no GPU, and nobody has watched it in a headed browser.

| | |
|---|---|
| **Track** | A, Full-Stack (PRD §4.3) |
| **Stack** | Option C: React 18 · FastAPI · native WebSockets · PostgreSQL 16 (PRD §8) |
| **AI** | Anthropic Claude API, with a built-in fallback so the app runs without a credential |

---

## What it does

- **Live shared queue.** Votes reorder the queue on the server, and everyone sees the same order at the same moment.
- **Mixes that work.** The AI DJ only picks tracks within ±8% tempo (or half/double time) and in a compatible key on the Camelot wheel. This is enforced in code.
- **Explains itself.** Each transition comes with a short line, the reasons behind it, and the track notes it used.
- **Answers questions.** "Where's this sample from?" gets a sourced answer, or an honest "I don't have anything on that".
- **Reads the room.** Chat mood moves a live gauge and changes which tracks are favoured.
- **Soundclash.** Challenge the next track, vote against the clock, and the winner plays next.
- **Afterwards.** Session analytics, a taste profile and personal recommendations.

```mermaid
flowchart LR
    B[React client] <-->|WebSocket| G[Queue & State Gateway]
    B -->|REST| A[API]
    G --> E[AI DJ Engine]
    A --> E
    E --> C[Claude API]
    G -->|batched| D[(PostgreSQL)]
    A --> D
```

---

## Quick start

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/), running.

```powershell
Copy-Item .env.example .env
# Edit .env: set JWT_SECRET, POSTGRES_PASSWORD, DATABASE_URL and the SEED_* passwords.
# If PostgreSQL already runs on this machine's port 5432, also set DB_HOST_PORT=5435 and use 5435
# in TEST_DATABASE_URL (the containers still talk to each other on 5432).
docker compose up --build -d
docker compose exec backend python -m scripts.generate_audio
docker compose exec backend python -m scripts.seed
```

Open http://localhost:5173 and sign in as `host@example.com`, using the password you set.

Full instructions, every setting, and running without Docker: **[docs/SETUP.md](docs/SETUP.md)**.

---

## Five-minute demo

Use a normal window as **Host** and a private window as **Listener**.

1. **Join.** Host creates a lounge from "Night Drive" and shares the code. Listener joins.
2. **Live queue.** Host starts and adds three tracks. Listener votes for the last one, and it rises in both windows.
3. **Soundclash.** Listener submits a challenger and Host opens the battle. Both vote, and the winner takes the next slot. Do this early: battles must finish before the track's last 30 seconds.
4. **Mood.** Run `docker compose exec backend python -m scripts.demo_chat_burst --code SP-XXXX` (your lounge's code) and watch the Room mood panel. It chats as the Co-DJ seed account for about 75 seconds: warm messages, then complaints. The gauge turns to "Mellow" about 14 seconds into the complaints.
5. **AI segue.** As the track ends, the AI DJ announces the next one. Open "Why this track?" for tempo, key, energy and sources.
6. **Ask.** On "Night Drive", "Where was the vocal chop sampled from?" gives a sourced answer with its note id. "Where's this sample from?" also works, and "Who won the 1998 World Cup?" is politely declined. Retrieval matches keywords, so a question with several words that no note contains can be refused; rephrase it with the thing you mean (D-66).
7. **Afterwards.** Host ends the session and opens its analytics.

---

## Documentation

| Document | Read it for |
|---|---|
| [PRD](docs/PRD.md) | Requirements and grading criteria |
| [Implementation plan](docs/IMPLEMENTATION.md) | Phases, decisions, risks, progress |
| [Setup](docs/SETUP.md) | Installing and running |
| [Architecture](docs/ARCHITECTURE.md) | How the system fits together |
| [Feature development](docs/FEATURE_DEVELOPMENT.md) | Exact rules, and how to add a feature |
| [Design](docs/DESIGN.md) | Screens, colours, interaction |
| [API](docs/API.md) | REST endpoints and WebSocket events |
| [Database](docs/DATABASE.md) | Schema and ER diagram |
| [Security](docs/SECURITY.md) | Authentication, roles, protection |
| [Integrations](docs/INTEGRATIONS.md) | Claude API and key libraries |
| [MCP](docs/MCP.md) | Optional tools for AI assistants |
| [Testing](docs/TESTING.md) | Test plan, evaluation, evidence |
| [Debugging](docs/DEBUGGING.md) | Fixing common problems |

---

## Known limits

- **One server process.** Live rooms are held in memory, so the backend runs a single worker.
- **Crossfades are simulated.** Tracks are scheduled, not mixed as audio.
- **After a crash,** up to about a second of activity can be lost and the current track restarts.
- **Built for demonstration,** not as a public multi-tenant service.

## About the data

- Music is synthesised placeholder audio. **All artists, tracks and facts are fictional.**
- Most listening history is synthetic, and is described as such wherever results are reported.
- Sentiment labels: draft labels generated by the assistant, to be reviewed and corrected by the developer. *(Update this line once the review is done.)*

This is an independent internship project. It does not use or connect to Spotify's services, catalogue or data.
