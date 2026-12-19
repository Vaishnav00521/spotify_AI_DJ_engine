# Motion and visual upgrade: implementation plan

**Status:** All seven phases built and audited (M1 to M5 on 2026-12-17, M6 and M7 on 2026-12-19; decision D-69). Section 16 records what was built and where it differs; section 17 is the final audit against the plan's targets, with the misses and the limits stated. Sections 1 to 15 describe the plan as written; section 16 records what was built and where it differs.
**Scope:** the whole frontend (`frontend/src`): every page, every room panel, every background, with the sign-in page as the showpiece.
**Baseline measured 2026-12-17:** main JavaScript bundle 373.59 kB (121.22 kB gzip), CSS 26.13 kB (9.31 kB gzip), 275 frontend tests passing.

---

## 1. Goals and rules

**Goal.** Make AI DJ Studio feel like a live stage: the interface moves with the music, reacts to people, and explains what is happening, while staying fast, readable and accessible.

**What "professional" means here** (these are the rules every animation must pass):

1. **Motion carries meaning.** Each animation says one of: something arrived, something changed, something is live, something needs attention, or you did something. Pure decoration is allowed only in backgrounds, and only quiet.
2. **The room breathes at the track's tempo.** The music's BPM, energy and valence drive the ambience. Because every browser already agrees on the playback position (the synced clock), the beat is in step on every screen with no extra network traffic.
3. **Text always wins.** Backgrounds never reduce text contrast below WCAG AA (4.5:1 body, 3:1 large). Checked by a script, not by eye.
4. **Every animation has a calm equivalent.** Reduced motion gives static, equivalent information (see section 9).
5. **Never touch the invariants.** Animation code must not write to the room store, sort the queue, or touch the audio sync loop (`useSyncedAudio`, `sync.ts`).

**Reconciling with DESIGN.md.** DESIGN.md says "Live things glow; everything else stays quiet" and gives motion times of 120 ms for controls and 280 ms for queue reordering. This plan keeps both ideas: ambient backgrounds are low contrast and slow; anything bright or fast marks a live thing. The time table grows (section 3) and DESIGN.md will be updated and recorded as a decision (D-69) when work starts. The branding rule holds: no Spotify name, logo or green. Positive states stay cyan.

---

## 2. Technology (no new dependency needed)

| Need | Choice | Why |
|---|---|---|
| Component animation, layout, gestures, presence | `motion` (already installed, v15; the current name of Framer Motion; approved in `docs/INTEGRATIONS.md` §6) | Already in the stack. `QueuePanel` uses it today. |
| Bundle control | `LazyMotion` with `domAnimation` and the `m` component, `domMax` loaded lazily only where drag or shared layout is needed | Keeps the cost to roughly the size of the pieces used. Measured after Phase 1, not assumed. |
| Backgrounds | CSS gradients and SVG for static and slow layers, one 2D canvas for the particle and wave layers | No WebGL, no three.js, no Lottie, no new package. Canvas 2D is enough for the effects below and runs on integrated graphics. |
| Beat clock | A small hook computing the beat phase from the synced position and the track's BPM | Reads the existing store. No audio analysis, no `AudioContext`, no change to audio routing. |
| Charts | `recharts` (already installed) with its own animation options | Already in the stack. |

**Decision to confirm (section 12, item 1):** the beat-clock approach instead of analysing the actual audio waveform. Analysis needs `createMediaElementSource`, which re-routes the audio element and needs CORS headers on `/media`. It would put the synced playback at risk. The beat clock is deterministic, identical on every client, and testable.

If you later want true audio-reactive visuals, it can be added as an optional layer behind a flag, with its own test of the sync accuracy.

---

## 3. Motion system (built first, used everywhere)

A new folder `frontend/src/motion/`. Every page and panel imports from it, so timing and feel stay consistent.

### 3.1 Tokens

| Token | Value | Use |
|---|---|---|
| `dur.instant` | 90 ms | Press feedback |
| `dur.control` | 120 ms | Hover, focus, toggles (matches DESIGN.md) |
| `dur.panel` | 280 ms | Panels appearing, queue reordering (matches DESIGN.md) |
| `dur.scene` | 520 ms | Page changes, dialogs |
| `dur.hero` | 900 ms | Sign-in entrance, first load only |
| `ease.out` | cubic-bezier(0.22, 1, 0.36, 1) | Things arriving |
| `ease.inOut` | cubic-bezier(0.65, 0, 0.35, 1) | Things moving |
| `spring.snappy` | stiffness 420, damping 34 | Buttons, votes, toggles |
| `spring.soft` | stiffness 180, damping 24 | Cards, layout changes |
| `stagger.list` | 40 ms per item, capped at 8 items | Lists and card grids |

### 3.2 Building blocks

| Piece | What it does |
|---|---|
| `MotionProvider` | Wraps the app: `LazyMotion`, `MotionConfig`, and the motion level (below). |
| `useMotionLevel()` | Returns `full`, `reduced` or `off`. Source: the user's setting, else the OS setting, else an automatic step-down (below). |
| `useBeat()` | Returns the beat phase (0 to 1), the BPM, energy and valence of the playing track, and whether the room is live. Updates a motion value, never React state, so no re-render per frame. |
| `<Backdrop variant>` | The background engine (section 4). One per page. |
| `<Reveal>` and `<Stagger>` | Fade and rise on entering view; staggered lists. |
| `<PageTransition>` | Route changes (section 5). |
| `<Panel>` | The shared panel shell: entrance, soft hover edge light, optional "live" glow ring. |
| `<AnimatedNumber>` | Counts to a new value (votes, people, scores) with tabular digits. |
| `<Equaliser>` | The one shared equaliser (replaces the CSS one in `NowPlayingPanel`), driven by the beat clock. |
| `<Pressable>` | Button wrapper: press scale, focus ring bloom, loading state with equaliser bars. |
| `<Skeleton>` | Shimmer in place of `animate-pulse`. |
| `<Toast>` | Non-blocking confirmations where a message currently appears inline. |
| `LogoMark` | The four-bar logo (same as the favicon) with idle, listening and success states. |

### 3.3 Motion level and the user control

- A small "Motion" control in the shared header (section 5; today the only account control is the "Sign out" button on the Dashboard, so the header would also gain a small account menu holding Motion and Sign out): **Full**, **Reduced**, **Off**. Saved in `localStorage` (no server change).
- Default follows `prefers-reduced-motion`.
- **Automatic step-down:** a tiny frame-time monitor (median of 60 frames). If the canvas layer cannot hold about 45 fps for 3 seconds it drops one level for the session (fewer particles, then static gradient). Also drops when the tab is hidden (animation paused entirely, resumed on return).
- **Off** is the safe mode and the mode the test suite runs in.

### 3.4 Performance rules (apply to all phases)

- Animate only `transform` and `opacity` (plus `filter` on small layers). No animating width, height, top or left.
- Per-frame work uses motion values or CSS variables, never React state.
- One `requestAnimationFrame` loop for all canvas layers, with a device pixel ratio cap of 2, paused when hidden or off screen (`IntersectionObserver`).
- Backgrounds sit under `pointer-events: none` and `aria-hidden`.
- Budgets (targets, to be measured and saved in `docs/evidence/`, not assumed): sign-in page 60 fps on a mid-range laptop; main bundle growth under 40 kB gzip for everything in this plan; no long task over 50 ms caused by animation; room page keeps audio sync within the existing 200 ms target (re-measured with the two-browser script after Phase 6).

---

## 4. Backgrounds

A background is a stack of layers in a fixed order. Each page picks a variant.

| Layer (back to front) | Technique | Behaviour |
|---|---|---|
| L0 Base | CSS, `#0E0D14` | Always present. |
| L1 Aurora | Four large blurred radial gradients (violet, cyan, amber, coral at 10 to 18% opacity) on a slow 40 to 70 s drift | CSS animation of `transform` only. Pure CSS, so it costs almost nothing. |
| L2 Field | Canvas 2D | Variant specific: wave lines, particles, rings (below). |
| L3 Grain and vignette | SVG noise tile at 4% plus a radial vignette | Stops banding and keeps focus on the centre. Static. |
| L4 Light | One soft spotlight following the pointer (desktop) or a slow sweep (touch) | `transform` only. |

### 4.1 Variants

| Variant | Where | L1 colours | L2 field | Motion character |
|---|---|---|---|---|
| `stage` | Sign-in, create account | Violet lead, cyan and coral accents | **Signal field:** about 7 flowing sine ribbons crossing the page, plus a ring system centred behind the card (section 6) | Rich, slow, reacts to the form |
| `lobby` | Dashboard | Violet and cyan | Sparse drifting dots forming faint constellations, brighter around live lounges | Calm |
| `entry` | Join page | Cyan lead | A single ring that closes in as the join progresses | Purposeful |
| `room` | Lounge | Colours follow the **room mood** (Hyped warms toward amber and cyan, Mellow cools toward violet and coral, Steady stays violet) | **Beat rings:** concentric rings that pulse from a point behind Now Playing at the track's BPM, intensity by energy, hue shift by valence | The ambience of the product; pauses when nothing is playing |
| `clash` | Soundclash open | Two colours, one per contender | Two opposing wave fronts that meet in the middle, shifting toward the leader | Competitive, only while a battle is open |
| `report` | Session summary | Violet | A very faint grid that draws itself in once | Quiet, so charts read clearly |
| `console` | Admin | Neutral, desaturated | None (L1 and L3 only) | Quietest. It is a work screen. |
| `calm` | Not found, errors | Muted | Static | None |

### 4.2 Implementation notes

- `Backdrop` mounts once per route group in the layout, so changing between pages cross-fades the variant rather than rebuilding it.
- The mood-to-colour mapping reuses `roomMood()` in `room/ui/mood.ts`, so the background and the Mood panel always agree. Colour changes ease over 2 s so it never flickers with each chat message.
- Contrast check: a script renders each variant at its brightest frame behind the real text colours and fails the build below AA.

---

## 5. App shell and page transitions

- **Route transitions** with `AnimatePresence`: outgoing page fades and drops 8 px over 120 ms, incoming page rises 12 px with a 40 ms stagger of its main blocks, `dur.scene` in total. Focus moves to the new page's `h1` after the transition (accessibility), and the scroll position resets.
- **Shared elements:** the Dashboard's "Rejoin" card morphs into the room header via `layoutId`, so entering a lounge feels continuous. The sign-in card does the same into the Dashboard greeting after success.
- **Top progress sliver** (2 px, violet to cyan) for route loads and slow requests, replacing the layout jump of the skeleton in `RequireAuth`.
- **Skeletons** keep their layout, with a left-to-right shimmer instead of `animate-pulse`.
- A shared **header** on authenticated pages: the logo mark (idle breathing), the page name, the motion control and the account menu. Today each page draws its own heading; the shared header unifies this without changing the routes.

---

## 6. Sign-in and create-account pages (the showpiece)

### 6.1 Concept: "Signal"

The page is a stage before the show starts. A turntable-like ring system sits behind a glass card. The rings pulse at 124 BPM (the PRD's worked example), flowing ribbons cross the stage, and the page quietly shows what the product does.

### 6.2 Layout

- **Desktop (1024 px and wider), two columns.**
  - Left (about 58%): brand and the **live preview**.
  - Right (about 42%): the form card.
- **Tablet and phone:** one column. The preview collapses to a short strip above the card (ring and tagline only), the card is full width with 20 px margins, and the background drops to `reduced`.
- The preview and background are decorative, hidden from screen readers, and never push the form below the first screen.

### 6.3 Background (the `stage` variant, in detail)

1. **Aurora (L1):** violet bloom top left, cyan bloom lower right, a small amber and coral accent behind the card, drifting on 55, 62 and 71 s loops so the pattern never visibly repeats.
2. **Signal ribbons (L2a):** 7 sine ribbons with different frequency, amplitude and phase, drawn as thin gradient strokes (violet to cyan) with additive blending. Amplitude breathes with the 124 BPM clock. They bend away from the pointer within 160 px (a gentle push, not a snap).
3. **Ring system (L2b):** 5 concentric rings centred behind the card. Each beat, a ring expands and fades, 1 in every 4 beats is stronger (a "bar"). Ring colour cycles violet, cyan, violet, amber.
4. **Particles (L2c):** about 70 soft dots (30 on low power) drifting upward, each tied to a ribbon so they appear to ride the signal.
5. **Pointer light (L4):** a 420 px soft spotlight eased toward the pointer with a spring.
6. **Grain and vignette (L3).**

### 6.4 The live preview (left column)

A looping, non-interactive 14-second scene built from real components rendered with fixed fake data (so it never calls the API):

1. A **queue** of three tracks. A "vote" pulse lands on the third, it rises to first with the real layout animation, and the Fits badge pulses.
2. The **AI DJ** line types itself out ("Next: Glass Harbour. 126 BPM, 9B, a smooth step up from 8A at 124.") with a caret, then the compatible-key chip lights.
3. The **mood meter** fills from Steady to Hyped; the whole background warms by a few degrees as it does.
4. Loop back with a cross-fade.

Under `reduced` and `off` the preview is a single static composed frame. All text here is invented (fictional artists only, as the project requires) and marked `aria-hidden`, with one sentence of real tagline text for assistive technology.

### 6.5 The form card

- **Glass card:** surface at 72% opacity, 1 px border with a slow rotating conic-gradient edge light (violet and cyan, 14 s), backdrop blur 14 px (disabled in `reduced` for cheaper compositing; falls back to solid surface).
- **Entrance (once, `dur.hero`):** logo mark draws in bar by bar, title letters rise with a 18 ms stagger, fields rise 40 ms apart, button last. Skipped if the user arrived by in-app navigation within the last 5 minutes.
- **Fields:** floating label that rises on focus or when filled; a bottom edge that fills left to right in cyan on focus (the existing 2 px focus outline stays, as required for keyboard users); a soft glow on focus; autofill styled to match so password managers do not break the look.
- **Typing:** each keystroke adds a tiny ripple to the ring system (count only; the page never reads the value of the password field for any visual).
- **Password field:** a show and hide toggle (small addition, new control with a proper label and `aria-pressed`) and a strength bar on the create-account page only, driven by the same rules the server enforces (10 to 72 bytes).
- **Focus choreography:** when the password field has focus the ribbons slow and dim 30% ("privacy lull"). Purely visual.
- **Primary button:** a sheen sweep on hover, spring press, and a loading state where the label is replaced by the four equaliser bars (label kept for assistive technology as "Signing in").
- **Errors:** the card does a short horizontal shake (8 px, 3 oscillations, 320 ms), the field border flashes coral, the ring system tints coral for 600 ms, and the message slides in under the field. Under reduced motion: no shake, the border flash and message only. Messages and `role="alert"` behaviour stay exactly as now.
- **Rate limited:** the button shows a countdown ring using the server's retry time (already available as `retryAfter`).
- **Success:** the form fades, the logo mark pulses once, the rings expand to fill the screen as a violet to cyan flash that settles into the Dashboard via the shared-element transition. 700 ms in total, interruptible by the router.
- **Switching** between sign in and create account: the card flips its content with a 3D-free crossfade and height spring (no layout jump), and the ring system changes its colour accent.

### 6.6 Create account page

Same scene, with the ring system tinted cyan lead, a "welcome" version of the entrance, the strength bar, and per-field validation that appears with a height spring instead of popping in.

### 6.7 Not changing

Form behaviour, validation, error text, `autoComplete` values, redirect rules (`safeDestination`) and the API calls stay as they are. Existing tests for `AuthPages` must pass unchanged in `off` mode. New tests cover the new controls.

---

## 7. Dashboard (`/`) and Join page (`/join/:code`)

### 7.1 Dashboard

| Part | Design |
|---|---|
| Background | `lobby` variant. |
| Greeting | Display title with a word-by-word rise; a time-of-day line ("Good evening") fades in. |
| **Live lounges** | Cards stagger in. A live lounge shows a pulsing cyan dot and a mini equaliser using that lounge's current track BPM if known. Hover raises the card 2 px with an edge light; the whole card is still one focusable link. Rejoin morphs into the room (shared element). |
| **Start a lounge** | The "Create" button opens the dialog with a scale and fade from the button's position (`layoutId`). The dialog backdrop blurs. |
| **Past lounges** | Quiet list, fade and stagger only. |
| **Your taste** (recommendations) | Cards slide in horizontally with a 40 ms stagger; each shows a BPM chip that ticks to its value; hovering a card previews its key colour. An empty state shows an animated line-art record. |
| Loading | Skeleton shimmer with the final layout. |

### 7.2 Join page

- `entry` background: a ring closes in around the lounge code while joining.
- The code letters appear one by one. On success the ring snaps shut, a short pulse, then the shared-element transition into the room. On failure the ring breaks apart (coral) and the "Couldn't join" message rises in.
- Reduced motion: static ring, instant states.

---

## 8. The lounge (`/lounge/:id`): panel by panel

The room is where the product lives, so it gets the most careful treatment. All visuals read the store; none write to it.

**Room ambience.** `room` backdrop with the beat clock. Beat rings sit behind the Now Playing panel (never behind text columns at full strength). A thin **beat bar** in the page header ticks once per beat and fills a bar of four, so a listener can see the structure of the music. Pauses (rings fade to a slow breath) when nothing is playing or the host has disconnected.

| Panel | Planned motion and visuals |
|---|---|
| **Header and Room banner** | Title rises in. The banner (reconnecting, host away, frozen) slides down with a coral or amber edge light; "Reconnecting" shows a looping dot trail; on recovery it flashes cyan and slides away. Existing `role` and wording kept. |
| **Now Playing** | The hero of the page. Track title crossfades with a vertical slide on each segue (old line lifts and fades, new line rises), with the artist line 60 ms behind. **Album art stand-in:** a generated cover (gradient from the track's key colour, a ring pattern from its BPM; no copyrighted art, all procedural) that rotates slowly like a record while playing and pauses when not. The BPM, key and energy chips tick to their values. The **progress bar** has a bright head and a glow that pulses on the beat; when the outro phase starts, the bar turns amber and a "Mixing out" chip slides in. An **energy ring** around the cover shows the track's energy. The Like button hearts burst with 6 small particles. The new shared equaliser replaces the CSS one. "Join audio" button gets a gentle attention pulse until pressed. |
| **Next Up (queue)** | Keeps the existing layout animation (`layout="position"`, 280 ms) and adds: new rows slide in from the right with a highlight sweep; removed rows collapse; the vote button springs and its count rolls like an odometer; a vote that moves a row up shows a brief violet trail on the row's left edge; **Fits and Clash chips** pulse once when they change (cyan or amber); pinned rows get a subtle shimmer on the Pinned badge. Ordering is still the server's; the client never sorts. |
| **Soundclash** | Opening a battle: the panel expands with the `clash` backdrop fading in behind it. Two contenders sit on opposite sides with a **vote tug-of-war bar** whose divider springs toward the leader; the countdown becomes a shrinking ring with a last-5-seconds pulse; votes cast show a small spark travelling to the bar. Result: winner card scales up with a confetti burst (about 40 canvas particles, 1.2 s, palette colours only), loser fades to 60%; ties show both cards linking. Under reduced motion: bar and result without sparks or confetti. |
| **Chat** | New messages rise 8 px and fade in; your own slide from the right, others from the left; the message sentiment tag (Upbeat, Down, Neutral) pops in with a tiny scale. Reactions (🔥 ❤️ 👏 and so on) **float up the room** from the chat panel as bubbles with a wobble and fade, capped at 12 on screen, collapsed into one with a count when there is a burst. The typing line animates three dots. Auto-scroll uses smooth scrolling only when the user is at the bottom, as now. The log keeps `aria-live="polite"`; visuals are extra, never the only signal. |
| **AI DJ** | New AI lines **type themselves out** (character reveal, about 1 s, skipped when the line is long or under reduced motion) with a shimmering "thinking" state while a request is pending; the compatibility chips (BPM %, Camelot relation) pop in one by one after the text; the "why this track" source chips (the cited notes) slide in last. A glowing violet "AI" ring badge pulses faintly while the DJ is deciding. The existing "Auto-written" badge on template lines, the "cited notes" count and the selection-source badges stay as they are and animate in with the line. Approve and Skip buttons for Co-DJs use the pressable states. |
| **Room mood** | The meter fill springs to its value; the sparkline **draws its newest segment** instead of redrawing; the label ("Hyped", "Steady", "Mellow") crossfades with its shape; a soft halo around the meter takes the mood colour; the trend line text slides. This panel's colour also feeds the room background. Energy vote buttons get a rising or falling arrow micro-animation. |
| **People** | Join: row slides in with an avatar pop. Leave: row collapses. A **speaking pulse** ring around an avatar that has just chatted or reacted. Role badges (Host, Co-DJ) have a faint shimmer on change. Counts roll. Host and Co-DJ moderation menus open with scale and fade. |
| **Invite** | The panel unfolds with a height spring; the code characters flip in one by one; "Link copied" shows a check that draws itself and a toast. |
| **End lounge confirm** | The confirm row swaps with a crossfade and height spring; ending shows a closing sequence: the rings contract to a point, then the page goes to the "lounge has ended" state with a link to the summary. |

---

## 9. Session summary (`/lounges/:id/analytics`) and Admin (`/admin`)

### 9.1 Session summary

- `report` backdrop (faint grid that draws itself once).
- Stat tiles (duration, peak people, battles, AI questions, tracks played) **count up** from zero with tabular digits, staggered 60 ms apart, once when first in view.
- Mood timeline: line **draws left to right** (900 ms), battle markers drop in as it passes them, hover shows a tooltip with a spring; the data-table alternative stays.
- Charts keep their text alternatives and colour-independent shapes (the existing accessibility approach).
- Reduced motion: values and charts appear complete.

### 9.2 Admin

Kept deliberately restrained (it is a work screen): `console` backdrop, panel entrance fade, list rows with a selected-row highlight that slides between rows (`layoutId`), form errors with a height spring, "Audio saved" and "Created" confirmations as toasts with a drawn check, the new audio player area with a soft waveform-style progress bar. No particles, no loops.

---

## 10. Shared controls, dialogs and states

| Item | Plan |
|---|---|
| Buttons (`buttonPrimary`, `buttonSecondary`) | Keep the class names so existing markup works; add press scale 0.97, focus ring bloom, loading bars; one shared implementation. |
| Fields (`Field.tsx`) | Floating label option, focus edge, error height spring. Keeps its `aria-describedby` wiring. |
| Dialogs (`CreateLoungeDialog`) | Scale and fade from the trigger, blurred backdrop, focus trap preserved (it uses the native `<dialog>`), exit animation before close. |
| Details and disclosure (Invite) | Height spring, rotating chevron. |
| Toasts | One live region, stacked, 4 s, pause on hover and focus, dismiss with Escape. |
| Empty states | Small line-art with one idle loop (queue empty, no lounges, no recommendations). |
| Errors and 404 | `calm` backdrop; the logo mark does a small "needle skip" glitch once. |
| Loading | Shimmer skeletons, the top progress sliver, and equaliser bars in buttons. |
| Cursor and touch | Hover effects only on `(hover: hover)` devices; tap states on touch. No custom cursors. |

---

## 11. Accessibility, performance, security, testing

### 11.1 Accessibility

- **Reduced motion (`reduced`):** no loops, no parallax, no pointer light, no particles; transitions become 120 ms fades; the equaliser is static; ribbons are a still frame; shake becomes a colour flash. Information is identical.
- **Off:** instant states, static backgrounds.
- Nothing flashes more than 3 times a second (beat rings are capped at 3 flashes per second and low amplitude at fast tempos; above 160 BPM they pulse every second beat).
- Animated text stays real text (not images or canvas). Typed-out AI lines have the full text in the DOM from the first frame (visually revealed with a mask), so screen readers get the whole line immediately.
- Focus order, focus rings, `role="alert"` and `aria-live` regions are unchanged. Animated panels never move focus.
- Colour is never the only signal (existing shape and label rule stays).
- Hit areas stay 44 px.

### 11.2 Performance

See section 3.4. Plus: canvas layers are code-split and loaded after first paint, so the form is interactive first; fonts stay as they are; the preview scene is lazy on the sign-in page.

### 11.3 Security and privacy

- No third-party requests, fonts, scripts or images. Everything is local.
- Visuals never read the password value, and no animation code logs input.
- No `dangerouslySetInnerHTML` (SVG built as React elements).

### 11.4 Tests

- **Unit and component tests** run in `off` mode through a test provider, so existing assertions on text and roles are unaffected and `AnimatePresence` exits do not leave stale elements. A second small set runs in `full` mode to check the controls (motion toggle, password reveal, strength bar, shake class, loading state).
- `useBeat`: pure function tests (phase from position and BPM; stable under clock offset).
- Canvas components: jsdom has no canvas, so components must tolerate a missing context (tested) and the draw functions are pure and unit-tested.
- **Contrast script** for every backdrop variant (section 4.2).
- **Browser checks** using the headless Chrome harness used before: screenshots of each page at 1280 px and 375 px in all three motion levels saved under `docs/evidence/`, frame-rate and long-task measurements of the sign-in and room pages, and the two-browser audio sync check re-run with the room backdrop on.
- A **reduced-motion run** of the whole existing suite.
- No ordinary test will call the network.

---

## 12. Decisions (all seven accepted as recommended, 2026-12-17)

1. **Beat clock vs real audio analysis.** Recommended: beat clock (BPM, energy, valence). Real audio analysis is possible later.
2. **Scope of the first release.** Recommended: Phases 1, 2 and 3 first (system, sign-in, shell), then review before the room.
3. **Motion control (Full, Reduced, Off)** in the new shared header's account menu, which would also take over the Dashboard's Sign out button. Recommended: yes.
4. **Procedural cover art** for Now Playing (generated gradients and rings; no real artwork). Recommended: yes.
5. **Password show and hide toggle and strength bar.** Small new controls on the sign-in pages. Recommended: yes.
6. **Sound.** No interface sounds (clicks, whooshes). Recommended: none; the product already plays music and sounds would collide with it.
7. **Shared header on every authenticated page.** Recommended: yes (it hosts the motion control, the logo mark and the account menu).

---

## 13. Delivery plan

Each phase ends with: tests run and pasted, screenshots, evidence saved, docs updated, and a stop for your review. Nothing is committed or pushed without your say-so.

| Phase | Content | Done when |
|---|---|---|
| **M1. Foundation** | `motion/` tokens, provider, motion level and its control, `useBeat`, `Backdrop` with the `calm` and `console` variants, shared `Panel`, `Pressable`, `Skeleton`, `Reveal`, test provider; DESIGN.md update and D-69 | Existing 275 tests pass in `off` mode; new unit tests pass; bundle growth measured and reported |
| **M2. Sign-in and create account** | Everything in section 6 | Browser screenshots at 1280 and 375 px in all three levels; 60 fps and contrast figures saved; the old and new `AuthPages` tests pass |
| **M3. Shell and transitions** | Section 5, shared header, route transitions, shared elements, progress sliver | Focus and scroll behaviour tested; navigation between all pages checked in browser |
| **M4. Dashboard and Join** | Section 7, `lobby` and `entry` backdrops, dialog | Tests and screenshots |
| **M5. Lounge** | Section 8: Now Playing and the beat-synced ambience first, then Queue, then Chat and reactions, AI DJ, Mood, People, Soundclash, Invite, End | Two-browser audio sync re-measured within the 200 ms target; queue and vote tests unchanged |
| **M6. Summary and Admin** | Section 9 | Tests and screenshots |
| **M7. Polish and audit** | Frame-time and long-task audit, contrast audit, reduced-motion walkthrough, bundle report, docs (`DESIGN.md`, `TESTING.md`, `TEST_REPORT.md`, `RETROSPECTIVE.md`), final evidence | Targets met, or misses recorded honestly |

**Rough effort** (for planning, not a promise): M1 about 1 day, M2 about 2 days, M3 about 1 day, M4 about 1 day, M5 about 3 days, M6 about 1 day, M7 about 1 day. The sign-in page gets the most time on purpose.

---

## 14. Risks and how they are handled

| Risk | Handling |
|---|---|
| Animation makes the room page janky and audio sync drifts | Beat clock only reads the store; one rAF loop; frame monitor steps down; sync re-measured in M5 before the phase is accepted |
| Backgrounds hurt readability | Backgrounds are low contrast and kept away from text columns; contrast script fails the build |
| Motion sickness or seizures | Reduced and Off levels, a flash-rate cap, no large fast motion |
| Existing tests break because of exit animations | Test provider in `off` mode; exit animations disabled there |
| Bundle grows too much | `LazyMotion`, code-split canvas, budget measured in M1 and M7 |
| Looks gaudy and less "professional" | Palette is fixed to the design tokens; a limit of one bright moving element per view; screenshots reviewed with you after M2 before going further |
| Low-end devices | Auto step-down, hidden-tab pause, particle caps |
| Scope creep | Phases are independent; any phase can be dropped without breaking the others |

---

## 15. What stays untouched

The server, the API and WebSocket protocol, the room store's rules (only `room/client.ts` and `room/store.ts` write to it), the queue ordering (never sorted on the client), the audio sync code, every permission rule, all form validation and error messages, route paths, and the product name and branding rules.

---

## 16. What was built (M1 to M7) and where it differs from the plan

**Built:** the motion system (tokens, Full, Reduced, Off and Auto levels, the shared frame loop with automatic quality step-down, the beat clock, signals between forms and the scene); the backdrop engine with eight variants and a canvas field renderer (signal ribbons, beat rings, constellation dots); the shared pieces (`Reveal`, `Stagger`, `Panel`, `Pressable`, `Skeleton`, `AnimatedNumber`, `Equaliser`, `LogoMark`, toasts, progress sliver, success flash, page transition); the sign-in and create-account scene (section 6) with the live preview, floating labels, password toggle, strength meter, rate-limit countdown, error shake and tint, privacy lull, entrance and success flash; the shared header with the account menu (Motion setting and Sign out); focus moving to the page heading after each route change; shimmer skeletons in place of `animate-pulse`; and the shared equaliser in Now Playing.

**M4 (Dashboard and Join page):** a time-of-day line above the greeting and the greeting rising word by word; live-lounge cards that rise in one after another, lift 2 px with an edge light on hover or keyboard focus, and show a small equaliser that runs only while the card is hovered or focused; Past lounges rising in a quiet stagger; the Start listening and taste areas as shared panels; taste numbers counting up in Full; suggestion cards sliding in from the side with a stagger, each labelled with why it was suggested (Similar, Listeners like you, Popular) and an edge colour for that reason on hover; a slowly turning line-art record in the empty states; the Create lounge dialog opening with a scale and fade over a darkened backdrop with no blur; and on the Join page a ring that closes round the equaliser while joining, turns to eight drifting coral segments on failure, sends the `success` or `error` signal to the backdrop, and a failure message that rises in. Reduced and Off show the final state with nothing moving.

**M5 (the lounge):** the `room` backdrop with beat rings behind Now Playing at the track's BPM (strength by energy, hue warmed or cooled by valence), mood layers that cross-fade over 2 s with the Mood panel's own three buckets, a slow breath when nothing plays, and a `clash` backdrop while a battle is open that leans toward the leader; a four-segment beat bar in the header; Now Playing with a generated cover (hue from the Camelot number, darker for minor keys, ring count from BPM, energy ring round it, turning only while audio plays), title and artist rising in, BPM and energy counting up, a beat-lit progress head, a "Mixing out" chip sliding in, a heart burst on Like and a pulse on Join audio; the queue with new rows sliding in with a sweep, rows rising past others leaving a violet trail, a rolling vote count, Fits and Clash chips that pulse on change, a shimmering Pinned badge and rows that fade out; Soundclash with a tug-of-war bar, a shrinking countdown ring that turns amber for the last five seconds, sparks along tally bars and confetti for the winner; chat with messages entering from the left or right, a popping mood tag, animated typing dots, floating reaction bubbles (at most 12, a burst of one emoji collapsed into one with a count) and smooth auto-scroll; the AI DJ with new lines wiping in, chips popping in one by one, a ring beside the heading while it is choosing and a shimmer while an answer is pending; Room mood with a springing fill, a sparkline that draws its newest segment, a crossfading label, a halo in the mood colour and nudging energy arrows; People with avatars that pop in, a ring round whoever just spoke, rows that fade out, a shimmering role badge on change and a rolling count; the banner sliding in and out with an edge light, a dot trail while reconnecting and a cyan line across the top on recovery; the invite panel unfolding with the code flipping in and a drawn check plus a toast on copy; and rings that contract when the lounge ends. Nothing animates what was already in the room when the page loaded.

**M6 (session summary and Admin):** on the summary, six stat tiles that rise in 60 ms apart and count up from zero over 0.9 s (duration as `1 h 2 min`, average mood as `64 / 100`; a missing average stays `No data` and does not count), a heading that rises in word by word, a skeleton with the final layout, a mood timeline whose line draws left to right over 900 ms with each reading dropping in as the line reaches it, and a spring tooltip for the reading under the pointer (the table alternative and the chart's text description are unchanged); on Admin, the same panel fade as elsewhere, form errors that open with a height animation (every field in the app, since `Field` is shared), a confirmation line that rises in, toasts with a drawn check when a track is created or audio is saved, a player area with a 56-bar progress strip above the native audio controls, a selected-track line that fades when another track is chosen, and no loops at all: the header logo and the background hold still on `/admin`.

**M7 (polish and audit):** the Create lounge dialog now plays a 170 ms exit (scale and fade, darkened backdrop) before closing, and Escape takes the same exit; a small logo mark skips once on the not-found page, the lounge that cannot be opened, the admin refusal and the summary error; a lounge page stays on the calm scene until the first snapshot has arrived, so a lounge that cannot be opened never shows the room; an empty queue shows a small line drawing with one idle loop beside its words; Admin raises a toast for a saved profile, an added note and a started retrain; the one `:hover` rule that was not limited to devices that can hover now is, and a test fails if any is not; and the audio player on Admin has an explicit focus ring. Then the audits in section 17.

**Measured (headless Chrome, software rendering, no GPU):** M6: summary and Admin 60 fps (p95 16.8 ms) in Full at 1280 px, the summary also at 375 px, no sideways scroll at 375 px, no running infinite animation on either page in Reduced or Off, and none on Admin even in Full (`docs/evidence/motion_m6.txt`). M5: the room holds 60 fps (p95 16.8 ms) in Full with audio on, during a battle and at 375 px; the audio playheads of two separate browsers differed by 1.8 to 15.2 ms (median) and at most 21.8 ms in Full, and by 7.8 to 45.5 ms median and at most 65.6 ms in Off, against the 200 ms target (`docs/evidence/motion_m5.txt`). M4 pages: Dashboard, dialog and Join page 60 fps at 1280 px, Dashboard 60 fps at 375 px, no sideways scroll at 375 px, no running infinite animation in Reduced or Off (`docs/evidence/motion_m4.txt`). Earlier: sign-in page 60 fps (p95 16.7 ms) at 1280 and 375 px; Dashboard 60 fps; the page fits the first screen at 1280x800, 1440x900, 1920x1080, 1366x768, 1280x720, 1024x768, 768x1024 and 375x812 (320x568 scrolls by 82 px); Reduced and Off start no animation and no canvas. Details: `docs/evidence/motion_m1_m3.txt` and `docs/evidence/motion/`.

**Differences from the text above:**

| Plan said | What was built | Why |
|---|---|---|
| Card with 14 px backdrop blur (section 6.5) | Card at 88% opacity, no blur | Measured: 39.7 fps with the blur, 59.1 without |
| Preview built from real components (6.4) | Presentational copies with made-up data | The real panels read the room store, which only the room client may write |
| Card morphs into the Dashboard (5, 6.5) | A full-screen colour wash, then the normal page transition | A shared-element morph needs both pages mounted at once |
| "Background warms as mood rises" in the preview (6.4) | Not built | Left out; the preview's mood bar still animates |
| Header shows the page name (5) | Logo, wordmark link and account menu only | Each page keeps its own heading |
| Backdrops for Dashboard, Join, summary and Admin arrive in M4 and M6 | Already mounted by route in M3 | The engine is shared and they needed no page changes |
| Room and Soundclash backdrops | Not built; the lounge uses `calm` | They belong to M5 and must be checked against audio sync |
| Pause when off screen with `IntersectionObserver` (3.4) | Pause when the tab is hidden | The backdrop is one fixed full-screen layer |
| Suggestion chip shows BPM that ticks to its value, hover previews the key colour (7) | Reason chip (Similar, Listeners like you, Popular) with an edge colour per reason; no percentage | The recommendations API returns no BPM or key, and its `score` is a per-user 0 to 1 scale with no meaning to show; inventing either would be false |
| Live-lounge card equaliser at that lounge's BPM (7) | Small equaliser at a fixed 124 BPM period that moves only on hover or focus | The dashboard API does not return the lounge's current track or BPM |
| Ring closes round the lounge code on the Join page (7) | Ring closes round an equaliser; the code is in the heading, which types in character by character in Full | The code is already the heading, and repeating it inside the ring would show it twice |
| Outgoing title lifts and fades on a segue; outgoing vote number rolls away (8) | The new line rises in and the new number rolls in; nothing is kept on screen for the old one | An exit would leave two titles in the document and in tests; the visible effect is a swap either way |
| New AI lines type themselves out (8) | A left-to-right wipe over the finished line, skipped above 240 characters | The whole sentence stays real text from the first frame; per-letter typing would split it into spans |
| Rings pause when nothing plays or the host has disconnected (8) | They breathe slowly when nothing plays; a host disconnect changes nothing | The music keeps playing when the host drops, so the beat is still real |
| `clash` backdrop with two opposing wave fronts (4.1) | Two colour glows (coral left, cyan right) that lean toward the leader, no canvas | A canvas for a battle that lasts under a minute was not worth the frame cost; the tug-of-war bar carries the same idea |
| Winner card and faded loser card, tie shows both cards linked (8) | Winner card scales in with confetti; a tie shows a pulsing border; no loser card | The result event carries the winner and tallies, not a loser card to fade; the tug bar appears only for a two-way battle |
| A vote spark travels from the button to the bar (8) | A spark runs along the tally bar of the candidate that gained a vote | The button and bar are in the same row, so the travel is short |
| Moderation menus open with scale and fade (8) | The buttons are inline as before; the confirm box pops in | They were never menus |
| Invite unfolds with a height spring (8) | CSS `::details-content` height transition | Chromium 131 and later; other browsers open it at once |
| Panels glow with the beat | Only the Now Playing panel is 85% opaque, so the rings show through it; the others stay opaque | Contrast was tested for that one case; ring strength is 0.45, because 0.55 failed the 3:1 limit for primary text |
| Beat bar in the header on every page that has music | Shown in Full only, nowhere in Reduced or Off | It changes on every beat, so it counts as a loop |
| Battle markers drop in along the timeline (9.1) | Reading dots drop in as the line passes them; no battle markers | The summary API gives a count of battles, not when they happened; inventing positions would be false |
| Stat tiles count up once when first in view (9.1) | They count once when the page's data arrives | The tiles are at the top of the page, so they are in view then |
| Admin list rows with a selected-row highlight that slides between rows (`layoutId`) (9.2) | The track chooser is still a select box; the line under it fades when the choice changes | There are no list rows, and changing to a list would change the tested, keyboard-friendly control |
| Soft waveform-style progress bar (9.2) | 56 bars generated from the track id, filled as the audio plays, above the native controls | It is decorative and is not the track's real waveform; the native player still does the seeking and is the only control |
| Form errors with a height spring (9.2, 10) | A 0.3 s height ease on every field error | A CSS ease is enough and keeps the alert in place for screen readers |
| Admin: no particles, no loops (9.2) | True, and the header logo and the background drift are also still on that page | They are global, so they now check the route and the variant |
| Dialog scales and fades from the trigger's position, `layoutId` (7, 10) | Scale and fade from the centre, 170 ms exit, no blur | A shared-element origin needs the button and dialog mounted together, and blur over the animated page cost frames (D-69) |
| Page changes use a shared element (5, 6.5, 7.1 Rejoin) | A fade and rise, with focus moved to the heading | A shared element needs both pages mounted |
| Animate only `transform` and `opacity` (3.4) | Mostly; the exceptions are listed in section 17.2 | Small bars and one disclosure, measured at 60 fps with no long task |
| Pause off screen with `IntersectionObserver` (3.4) | Pause when the tab is hidden | The backdrop is one fixed full-screen layer |
| Everything else in sections 9 and 10 | Built | |
| `AnimatedNumber` and toasts used by pages | `AnimatedNumber` is used by the preview and the taste panel; nothing uses toasts yet | Toasts are for M5 and M6 |

**Budget:** see section 17.1. The phase reports for M1 to M6 quoted the main script and the CSS only; the lazily loaded motion chunk (22.78 kB gzip) was not in those figures and is now included.

**Known limits (see also section 17.5):** frame rates were measured without a GPU and on one machine; nobody has watched the animation in a headed browser or on a phone; the effect on audio sync of the room backdrop is untested because it is not built yet; the Joining state was not captured in a browser (the local API answers too fast), only in component tests; the hover effects were not exercised in the browser; the sync figures are one machine, one clock and a loopback network; the summary page was checked against one short real lounge (six readings, 52 seconds), not a long session with dozens of readings; the Admin toasts and the preview were driven with a generated test track; a very long chat or a large number of reactions at once was not stress-tested; Safari and Firefox were not tried, so the unfolding invite panel and the `@property` wipe are checked only in Chrome.

---

## 17. Final audit (M7)

All figures are in `docs/evidence/motion_m7.txt`, with the earlier phases' evidence beside it. The runtime audits used the production build, served on port 5173 for the occasion, in headless Chrome with software rendering on one Windows laptop. They are best-case: no GPU, no real network, one machine.

### 17.1 The plan's targets (section 3.4)

| Target | Result | Verdict |
|---|---|---|
| Sign-in page 60 fps | 60 fps, p95 16.8 ms, at 1280 and 375 px | Met on this machine |
| Main bundle growth under 40 kB gzip | Main script +22.56 kB, CSS +6.39 kB, together +28.95 kB | Met |
| (not a target) everything shipped | The lazily loaded motion chunk adds 22.78 kB, so +51.73 kB in all; it loads after first paint | Reported; over 40 kB if the deferred chunk is counted |
| No long task over 50 ms caused by animation | 0 long tasks on login, register, 404, dashboard, join, summary, Admin, the lounge (playing and in a battle) and at 375 px, all in Full on the production build | Met. The dev server, which is unminified, shows one to two long tasks of 107 to 251 ms at page load; those are loading, not animation |
| Room keeps audio sync within 200 ms | Two browsers: median 1.8 to 15.2 ms (worst 21.8 ms) with the room scene on, and 7.8 to 45.5 ms (worst 65.6 ms) with motion off, over five measurements (`motion_m5.txt`) | Met on this machine |
| Nothing flashes more than three times a second | Beat clock halves above 160 BPM (unit test); ring strength capped by the contrast test | Met by test, not re-measured in a browser |

### 17.2 The performance rules (section 3.4)

| Rule | State |
|---|---|
| Animate only `transform` and `opacity` | Kept for the backdrop, panels, rows, cards, toasts and the cover. **Not kept** for a few small things: the mood meter fill and the Soundclash tally bars animate `width`, the tug-of-war divider animates `left`, form errors animate `grid-template-rows`, and the invite panel animates its height. They are 8 px bars and short reveals; the pages held 60 fps with no long task. Converting the bars to `scaleX` would distort their rounded ends, so it was left |
| Per-frame work uses motion values or CSS variables, not React state | Kept for the beat bar, the beat glow and the canvas. The track position text and the countdowns still tick through the existing `useNow` timers, as before the motion work |
| One frame loop for all canvas layers, capped DPR | Kept (`motion/clock.ts`; DPR cap 2); it steps quality down by itself when frames are slow, and the audit shows it never needed to |
| Pause when hidden or off screen | Hidden tab only; no `IntersectionObserver` |
| Backgrounds `pointer-events: none` and `aria-hidden` | Kept |

### 17.3 Contrast

- **Rendered text:** between 2 and 220 text items per page (220 on the dashboard, 88 to 101 in the lounge), all against their real surface colours: no misses; the lowest ratio on any page is 5.98:1 (limit 4.5:1, or 3:1 for large text). One gradient-clipped tagline on the sign-in pages cannot be read this way; its two end colours are covered below.
- **Behind the animation:** `motion/contrast.test.ts` (81 tests) checks every text colour against the brightest area each backdrop can produce, each mood layer of the room, thin ring lines at 3:1, and the translucent Now Playing panel. It caught ring strength 0.55 and capped it at 0.45.
- Not measured: the actual pixels of the animated canvas in a browser.

### 17.4 Reduced motion and keyboard

- **Walkthrough:** 24 page visits (seven pages, three ways of getting there: the OS preference with the setting on Auto, Reduced chosen, Off chosen): every one reported the expected level, no infinite animation, nothing running, no canvas, no beat bar and no sideways scroll. Auto follows the OS preference.
- **Keyboard:** login 5 stops, dashboard 7, Admin 13, the lounge 21; every stop shows a focus ring. No focusable element sits inside an `aria-hidden` region on any page. The native audio player's inner controls show the browser's own ring (screenshot), which a style check cannot read.
- **Text alternatives:** unchanged; every animated number keeps its final value in the document, every chart keeps its description and table, every decorative drawing is `aria-hidden`.

### 17.5 What was not done or not verified

- No GPU, no real network, no second machine, no phone, no Safari or Firefox; the invite panel's unfold and the AI line's wipe use newer CSS and are checked in Chrome only.
- Nobody has watched the animation in a headed browser; it was all driven and measured headless.
- The deferred motion chunk could be made smaller by dropping layout animation (`domAnimation` instead of `domMax`), at the cost of the queue and people rows gliding when they reorder; not done.
- The production build's runtime was measured by hand, not in CI.
- The browser scripts behind every figure are throwaway and live outside the repository; the figures can be reproduced by writing the same checks again, not by running a command in the repo.

## 18. Lounge journey and transitions (D-72)

Added after M7 at the owner's request: motion from the moment a lounge is created, and transitions on every screen.

| Piece | What it does | Reduced and Off |
|---|---|---|
| Creation ceremony (`CreatedCeremony`) | 2.8 s overlay with rings, logo and the invite code flipping in; Continue, Escape or a click skips it | A toast with the code, no overlay |
| Waiting room (`WaitingRoom`, `OrbitRoom`) | People orbit a logo; invite code, Share button, a checklist that ticks itself | Same content, no looping motion |
| Going live | Success burst and a toast when the first track starts | Toast only |
| Lounge panels (`Panel` with `delay`) | Seven panels arrive in a stagger | Appear at once |
| Page transitions (`PageTransition`) | Forward rises, Back slides in from the left | Reduced: a fade; Off: none |
| Navigation highlight (`AppNav`) | One pill slides between links (shared layout id) | Reduced: the pill moves in 0.12 s; Off: a plain highlighted background |
| Track lists (`TrackCard index`) | Cards rise in a stagger, capped at eight | Appear at once |
| Base transitions (`index.css`) | Links, buttons and summaries share a 120 ms colour and transform transition; Off removes them | None |

**Measured** (headless Chrome, `docs/evidence/lounge_journey_walk.txt`): 56 to 58 fps during the ceremony, 60 fps in the waiting room and the live room. Main script 152.61 kB gzip (was 150.09), stylesheet 16.40 kB; the motion chunk is unchanged at 22.78 kB.

**Not verified:** a headed browser, a phone, Safari or Firefox; the slide on Back (unit tests only); the Reduced and Off journeys in a browser (the Off listener window ran the waiting room and live room without errors, but the Reduced setting was covered by the 780-test Reduced run only).
