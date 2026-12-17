# Visual check of the running app (first look by eye, 2026-12-17)

Method: headless Google Chrome on this machine, driven through the Chrome DevTools Protocol by a throwaway Node script (kept outside the repository; no dependency added). It signed in through the real login form with the seeded host (and, for the admin page, the seeded admin) account, opened pages on the running dev stack, and took screenshots at 1280 px and 375 px width. Before that, a Python script created a live lounge ("Visual check") with a started track, three queued tracks, four chat messages from two other accounts and one question to the DJ. Passwords were read from `.env` inside the script and are not in any output. The screenshots were then read by the assistant, not by the owner.

Commit at the time: 2a33580, plus the uncommitted fix described in D-67. Screenshots in `docs/evidence/visual_check/`.

| Screenshot | What it shows | Seen |
|---|---|---|
| `01_login_desktop.png` | Sign-in form, "AI DJ Studio" wordmark, no Spotify name or green | Renders cleanly |
| `02_lounge_host_desktop.png` | Host console: now playing with BPM/key/energy, progress, Like and Join audio; Next up with three queued tracks marked "Fits"; Soundclash; chat with mood tags (Upbeat, Neutral); AI DJ panel with the Ask box and a sourced answer (`evt_5543`, "Auto-written", "Partly based on the track notes"); Room mood "Steady, based on 4 messages"; People; Invite | Renders cleanly. All four chat messages are in the page; the chat box scrolls to the newest, so the first is out of view |
| `03_lounge_host_mobile_375.png` | The same console at 375 px: one column, controls wrap, no sideways scrolling | Renders cleanly |
| `04_summary_empty_desktop.png` | Session summary for the seeded demo lounge that was never run: zeros, "No data", "No chat mood was recorded for this lounge" | Reads sensibly |
| `05_admin_as_host_refused.png` | A host opening `/admin`: "Admins only. You don't have access to this page." | The UI refuses as intended |
| `06_admin_as_admin_desktop.png` | Admin: track chooser and "Retrain now" | Renders |
| `07_dashboard_host_mobile_375.png` | Dashboard at 375 px: lounges, join box, past lounges with Summary links, taste, suggestions, system status | Renders cleanly |

## Second pass: two real browsers (screens 08 to 16)

A second throwaway script launched two separate Chrome profiles (a host and a listener) against the same lounge, with real audio allowed to autoplay. All of this is in headless Chrome driven by the assistant; no person watched or listened.

| Screenshot | What it shows |
|---|---|
| `08_lobby_listener_BEFORE_fix.png` | **A bug.** The listener waited in the lobby while the host started the lounge. The listener's page still says "Nothing is playing yet" and "The queue is empty", with no Join audio button. Reproduced through the real UI before any change |
| `09_lobby_listener_after_fix.png` | The same scenario after the fix (D-67): title, artist, BPM, key, energy, progress and "Join audio" appear without a reload |
| `10_vote_reorder_listener.png` | A listener's vote reorders the queue; the other browser shows the same order |
| `11_ask_the_dj_listener.png` | An answerable question gets an answer citing a track note; an off-topic one (football) is declined |
| `12_soundclash_open_host.png`, `13_soundclash_voted_listener.png` | Soundclash: a challenge opens a battle with a 42 s countdown and vote bars; the listener votes ("Voted"); the winner joins Next up with an AI line. The host has "Close voting now" |
| `14_mood_mellow_host.png` | After a burst of low-energy chat the room mood reads Mellow, "Crowd energy falling, favouring calmer tracks", with its sparkline. An earlier burst showed Hyped at 38 s |
| `15_admin_field_errors.png` | Admin profile form with BPM 0, key 13B and energy 1.5: each field shows the server's own reason (after the fix; before it the page showed only "Some fields are invalid.") |
| `16_reconnect_banner.png` | `docker compose restart backend` while a listener was in the lounge: "Reconnecting... controls are paused until you're back." |
| `17_admin_new_track_errors.png` | The new "New track" form (D-68) with BPM 0 and key 13B: each field shows the server's own reason |
| `18_admin_fake_audio_refused.png` | A text file renamed `.ogg` is refused: "Use a WAV, OGG or MP3 file." |
| `19_admin_audio_uploaded.png` | A real OGG accepted: "Audio saved." and a player for the stored file. Chrome decoded it as 128.0 s and the server answered `200 audio/ogg` |

Measured with the same script (Chrome's own audio clock read over the DevTools Protocol, so each figure includes some measurement skew):

| Case | Audio position difference between the two browsers |
|---|---|
| Both joined from the start (8 samples) | max 11 ms, mean 9 ms |
| One reloaded mid-track (5 samples) | 8 ms |
| After a segue to the next track | 4 to 8 ms |

The target in the PRD is within 200 ms. These figures show the sync logic works between two Chrome instances on one machine; they say nothing about a real network or other browsers.

Also checked in a real browser and working: a signed-out visit to a join link goes to sign-in and then into that lounge; reloading the dashboard keeps the user signed in; after the backend restart the banner cleared on its own and the now-playing track, titles and queue were all back.

Also seen earlier in the same session but not kept as files: the desktop dashboard, and a session summary with real data (one mood reading, drawn as a single dot with a "Show the readings as a table" toggle), at both widths.

## Findings

1. **No JavaScript exceptions** on any page. The browser console showed two messages only: `favicon.ico` returns 404 (cosmetic: the app had no favicon; since added as `frontend/public/favicon.svg`, four rising bars in the violet, cyan and amber of the design palette on the surface colour, checked at 128, 32 and 16 px), and `POST /auth/refresh` returns 401 on the sign-in page when nobody is signed in (the silent-refresh attempt; expected).
2. **Abandoned lounges stay live.** The dashboard's "Your lounges" listed 12 lounges as live with a Rejoin button. They are left over from my own scripts (some runs of the live and RBAC checks do not end their lounges, the first run of the latency script crashed before ending six, and one is an older manual lounge). There is no idle time-out in the code: a lounge stays live until its host ends it. That is a product gap to decide on, and the dev database needs tidying.
3. **Sentiment tag**: "that bassline is incredible" is tagged Neutral. This is one of the known dev-split misses (D-53), now visible to a user.
4. **Fixed: connected clients did not learn about new tracks** (screens 08 and 09, D-67). All tests had passed because every test client connected after its tracks existed.
5. **Fixed: admin form errors** (screen 15). The server already named the bad field; the page did not show it.
6. **Fixed afterwards: the admin page can now create a track and upload its audio** (screens 17 to 19, D-68). The audio endpoint had not existed; it was written only in the docs. The two tracks the browser run created were deleted from the dev database afterwards.
7. **Open, cosmetic:** the mood panel can say "Hyped" with the line "Crowd energy steady" beneath it while the trend is flat.
8. The one-reading mood chart is just a dot; with a real session it draws a line. Not tested with a long session.

## Not checked
Hearing the sound (the sync figures above come from the audio clock, not from ears); a third or more browsers; a real network; Firefox, Safari or Edge; keyboard-only use, screen readers and reduced motion; any phone hardware. Contrast and spacing were judged by eye only.
