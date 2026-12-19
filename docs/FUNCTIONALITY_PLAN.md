# Functionality plan: every control does something (D-71)

**Why:** the owner found the product too thin. Cards, icons and buttons are shown that do nothing, and the "Suggested for you" songs cannot be opened, played, liked or used. The rule from now on: **nothing that looks interactive is inert, and nothing is shown that has no use.**

**Status:** built 2026-12-19, all phases. Section 9 records what was built and where it differs; the evidence is `docs/evidence/functionality_walk.txt`.

---

## 1. The rule, and how it is tested

1. A control (button, link, card, chip, icon) must navigate, act, or open something real.
2. A display-only element is allowed only if it is plainly information (a number with a label, a status line) and does not look like a control. Otherwise it is given a use or removed.
3. A control that cannot work right now is **not shown** (for example, no play button on a track with no audio file), rather than shown disabled with no way to enable it. Disabled is allowed only for a temporary state, such as offline.
4. Decoration stays decoration: backgrounds, cover art, motion. It carries no control styling.

**Test:** a browser script (outside the repository, like the motion audits) visits each page, lists every visible link, button, select and summary, clicks the safe ones, and reports any that changes nothing (no navigation, no page change, no request). The target is an empty "inert" list. Unit tests cover each feature's behaviour.

---

## 2. Audit of what exists

| # | Where | Element | Problem | Decision |
|---|---|---|---|---|
| 1 | Dashboard | **Suggested for you** cards | Text only. Cannot open, play, like or use | Whole card opens the track page; quick actions: play preview, like, start a lounge; "Show more" |
| 2 | Dashboard | Taste tiles (tempo, keys, energy, mood) | Numbers with no use | Tempo, each key and energy link to the Library filtered to that taste. The mood tile is replaced by "Liked tracks" (the library API has no valence filter) |
| 3 | Dashboard | Live lounge card | Only the Rejoin button works; the small equaliser does nothing | Whole card is the link; shows invite code with Copy link; equaliser removed |
| 4 | Dashboard | Past lounges | Only a Summary link | Add **Run it back**: new lounge with the same seed and settings |
| 5 | Dashboard | Greeting sub-line ("Late night listening") | Decoration with no information | Replaced by a line of links: live lounges, liked tracks, library |
| 6 | Dashboard | System status panel | End users cannot act on it | Moved to Admin |
| 7 | Dashboard | Start listening | Create and join work | Add "Start from a track" link to the Library |
| 8 | Header | Logo, account menu | Nothing to reach the new pages | Add navigation: Home, Library, Liked, Admin (admins); account menu gains Profile |
| 9 | Lounge | Track titles (Now Playing, queue, AI lines, battle) | Plain text | Link to the track page in a new tab (the lounge connection stays open) |
| 10 | Lounge | BPM, key, energy chips; cover art | Look like controls, do nothing | Chips link to the Library filtered by that value; cover opens the track page |
| 11 | Lounge | Header line "BPM tolerance 8%, AI DJ normal" | Static; the host settings endpoint exists but no screen uses it | **Lounge settings** panel for the host (name, tolerance, AI chatter, battles, approval, capacity); changes reach the running room live |
| 12 | Lounge | Queue "Add a track" is a bare select | No way to browse | Add "Browse the library" link; the track page can send a track to the lounge |
| 13 | Summary | "Tracks played" tile is a bare count | A card with nothing behind it | Add the list of tracks played, each linking to its page; add **Run it back** |
| 14 | Sign-in | Preview card (made-up lounge) with vote chips that look like buttons | Look clickable, do nothing | The votes work in the preview (local demo), or the chips lose their button styling |
| 15 | Admin | Track chooser | No way to see the public view | Link "Open track page"; the status panel lands here |
| 16 | (missing) | No way to browse or search the catalogue, no track page, no likes list, no profile | The backend already has search and track detail endpoints that nothing calls | Library, Track page, Liked, Profile pages |
| 17 | (kept) | Backgrounds, cover art, beat bar, equaliser in Now Playing, motion | Decoration by design (motion upgrade, D-69) | Kept; none is styled as a control |

---

## 3. New and changed backend

All new routes need a sign-in; none changes the lounge rules. Every new route gets a row in the RBAC matrix.

| Route | Who | What |
|---|---|---|
| `GET /users/me/likes` | any signed-in user | Tracks the user has liked, newest first (cap 200) |
| `PUT /tracks/{id}/like`, `DELETE /tracks/{id}/like` | any signed-in user | Like or unlike outside a lounge. Written as an interaction row (the recommender's own input) |
| `GET /tracks/{id}/compatible?tolerancePct=` | any signed-in user | Tracks that can follow this one by the **same** matcher rules (BPM within 1 to 8%, Camelot identical, adjacent or relative), with the BPM difference and key relation. Never wider than 8% |
| `PATCH /users/me` | the user | Change the display name (same rules as registration) |
| Gateway `apply_settings` | called after `PATCH /lounges/{id}/settings` | Applies the saved settings to the running room under its lock (no database call inside the lock) and broadcasts `lounge.settings.update`, so tolerance, AI chatter, battles, approval and capacity take effect without a restart |
| `GET /analytics/lounges/{id}` | participants | Gains `tracks`: the tracks played, in order, if the stored events carry them |

No schema migration is expected: likes use `interactions`, and the rest reads existing tables. If one is needed it will be a new migration, never an edit.

---

## 4. New and changed frontend

**Routes:** `/library`, `/tracks/:id`, `/liked`, `/profile` (all behind sign-in).

**Shared pieces:** a single preview player (only one track plays at a time, stops on navigation); a like button backed by the like routes; `TrackCard` and `TrackRow` with the same quick actions everywhere (open, play, like, start a lounge, add to a lounge); a "Start a lounge" dialog prefilled with a seed track.

**Sending a track to a lounge:** from the track page, "Add to queue" in a lounge where the user is Co-DJ or host opens `/lounge/:id?add=trackId`; a listener gets "Challenge with this track" (`?challenge=trackId`). The lounge page performs the action through the existing room connection after it is live, so all existing permission and rule checks apply, then shows the result as a toast and clears the address. No new queue route is added.

**Library:** search box, tempo range, key chips (Camelot), energy range, "Load more" (cursor paging); rows open the track page. Filters live in the address so taste links and lounge chips can point at them.

**Track page:** cover, facts, bio, notes grouped by type with their time in the track, preview player, like, start a lounge, add to a lounge, "Mixes well with", "More by this artist" (Library search).

---

## 5. Phases

| Phase | Content | Done when |
|---|---|---|
| **F1 Backend** | The routes and gateway change in section 3, tests, RBAC matrix, API.md, SECURITY.md | Backend tests and RBAC matrix pass; each route tried live |
| **F2 Foundations** | API client, types, routes, navigation, preview player, like store, track card and row, start-lounge dialog | Type check and tests pass; nav reachable on every page |
| **F3 Pages** | Library, Track page, Liked, Profile | Each page's tests pass; every control on them works in the browser |
| **F4 Dashboard** | Suggestions functional, taste links, lounge cards, run it back, status moved, header line | Every dashboard control works; no inert control left |
| **F5 Lounge and summary** | Track links and chips, settings panel, add and challenge from the track page, played-tracks list, run it back | Settings change a live room; two-browser check |
| **F6 Sign-in and Admin** | Preview votes (or restyle), Admin links and status | Walk finds no inert control |
| **F7 Audit** | The inert-control walk on every page, full tests, docs, evidence | Walk reports none, or each remaining one is explained |

---

## 6. Rules kept

- AI-selected segues, tolerance 1 to 8%, one worker, no database or network call under a room lock, permissions on the server for REST and the socket, only the room client writes the room store, no dependency added, no comments in new code, fictional data only.
- The "compatible" route reuses the matcher's own functions; it does not copy the rules.
- Likes recorded outside a lounge do not touch a running room.

## 7. Risks

| Risk | Handling |
|---|---|
| Live settings change corrupts room state | Mutate only under the room lock, after the database write, and broadcast; a test changes each setting on a live room |
| A second tab replaces the lounge connection | The track page and the library make no room connection; links from the lounge open in a new tab |
| A preview and the lounge audio play together | The preview player pauses when the lounge audio starts, and is not mounted inside the lounge |
| Likes outside a lounge are late to show inside one | Documented: the lounge's own like button is separate and is written at the room's flush |
| Scope | Phases are ordered by the owner's priority (suggestions first); anything not finished is listed in section 9 |

## 8. Not planned

Password change, deleting tracks, user-to-user messages, playlists, editing a lounge's seed track, sorting the library by columns the API cannot sort, and a valence filter (the API has none).

## 9. Built, and where it differs

All seven phases are built (2026-12-19). Backend 984 tests (23 new), frontend 738 (99 new). Deleting tracks was added afterwards (D-72): backend 996, frontend 783. The browser walk found no inert control and no broken link (139 links).

| Phase | What exists |
|---|---|
| F1 Backend | Like and unlike, my likes, compatible tracks (the matcher's own functions, tolerance 1 to 8), display-name change, `tracks` on the session summary, and `Gateway.apply_settings` so host settings reach a running room. Each new route is in the 401 list; the RBAC matrix stays at 128 because these routes need only a sign-in. Documented in API.md and SECURITY.md |
| F2 Foundations | API client and types, a like store, a single preview player, shared track card with play, like and start-a-lounge, a main navigation, a shared create dialog that can start from a track, new-tab links for the lounge |
| F3 Pages | Library, Track page, Liked, Profile |
| F4 Dashboard | Suggestions are real cards; taste tiles link to the Library; live lounges are one link; Run it back on past lounges; the time-of-day line and the system status are gone from this page |
| F5 Lounge and summary | Track names, covers and chips in the lounge lead to the track or the Library in a new tab; host Lounge settings panel; the header shows the live settings; `?add=` and `?challenge=` hand a track from its page to a lounge; the summary lists the tracks played and has Run it back |
| F6 Sign-in and Admin | The preview's vote counts and AI chips are flat text, so nothing there looks like a button; Admin shows the system status and links each track to its public page |
| F7 Audit | `docs/evidence/functionality_walk.txt` and `docs/evidence/functionality/` (screenshots) |

**Where it differs from the plan**

- The compatible-tracks route takes `tolerancePct` (the plan said `toleranceBpm`), because the rule is a percentage.
- The "sign-in preview votes work" option was not taken; the chips were restyled instead, because the preview is hidden from assistive technology and real buttons in it would be wrong.
- The suggestions API is unchanged (its shape is fixed by the PRD and a test), so the Dashboard looks each suggested track up with the catalogue list, then one by one for any not in the first hundred.
- "Show more suggestions" appears only when the server returned a full first page.
- Past lounges' Run it back and the summary's Run it back reuse one helper, and fail with the server's own message when the person is no longer allowed to read the old lounge.
- The mood tile in "Your taste" was replaced by "Liked tracks", because the library API cannot filter by valence.
