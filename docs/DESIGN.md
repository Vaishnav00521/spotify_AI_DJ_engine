# Design

Visual design, screens and interaction rules for the React client. Technical structure is in [ARCHITECTURE.md](ARCHITECTURE.md).

**Status:** specification for the Phase 1–3 frontend work.

---

## 1. Direction

A late-night **club console**: dark, precise, with light reserved for things that are live. The room should feel like equipment in use, not a music library.

Principles:

1. **Live things glow; everything else stays quiet.** Accent colour marks the current track, the active battle and the mood. Static panels use neutrals.
2. **Always show why.** Every AI choice can be expanded to show tempo, key, energy and sources.
3. **Numbers are instruments.** BPM, key, timers and votes use a monospaced face, so they do not jump as they change.
4. **Every number comes from the backend.** No placeholder statistics.

**Branding:** the product is "AI DJ Studio". Do not use the Spotify name, logo, green or other assets anywhere in the app. Avoid green accents generally; positive states use cyan.

---

## 2. Design tokens

### Colour

| Token | Value | Use |
|---|---|---|
| `bg` | `#0E0D14` | Page |
| `surface` | `#171521` | Panels |
| `raised` | `#211E2E` | Cards, menus, inputs |
| `border` | `#2E2A3D` | Decorative dividers only |
| `border-control` | `#6F6990` | Input and button outlines |
| `text` | `#F3F1FA` | Primary text |
| `text-muted` | `#AAA5BD` | Secondary text |
| `text-faint` | `#8F8AA6` | Timestamps, hints |
| `violet` | `#A78BFA` | Primary actions, AI DJ, harmony |
| `cyan` | `#3DDCF0` | Live playback, positive mood, valid segue |
| `amber` | `#F5B84A` | Warnings, outro, host override |
| `coral` | `#FF7A90` | Negative mood, clash, destructive actions |

Measured contrast (WCAG 2 ratio; body text needs 4.5, control outlines need 3):

| Colour | on `bg` | on `surface` | on `raised` |
|---|---|---|---|
| `text` | 17.3 | 16.1 | 14.6 |
| `text-muted` | 8.1 | 7.6 | 6.8 |
| `text-faint` | 5.9 | 5.5 | 4.9 |
| `violet` | 7.1 | 6.6 | 6.0 |
| `cyan` | 11.7 | 10.9 | 9.8 |
| `amber` | 10.9 | 10.2 | 9.2 |
| `coral` | 7.8 | 7.2 | 6.5 |
| `border-control` | 3.8 | 3.5 | 3.2 |

Filled buttons use `bg`-coloured text on violet (7.1), cyan (11.7) or coral (7.8).

### Type

| Role | Family | Use |
|---|---|---|
| Display | Unbounded | Track title, page titles, countdowns |
| UI | Figtree | Everything else |
| Data | JetBrains Mono | BPM, keys, timers, votes, scores |

Self-hosted through `@fontsource-variable/*`, so the app makes no third-party font requests. Scale: 12, 14, 16, 20, 28, 40 px. Body is 16 px with 1.5 line height; nothing smaller than 12 px.

### Space, shape, motion

- Spacing in 4 px steps. Panels: 20 px padding, 16 px gaps.
- Radius: 6 px for controls, 12 px for panels. No pill-shaped panels.
- Elevation through surface colour, not shadows.
- Motion: 90 ms for press feedback, 120 ms for controls, 280 ms for panels and queue reordering, 520 ms for page changes, 900 ms for the one-off sign-in entrance. Easing `cubic-bezier(0.22, 1, 0.36, 1)` for arrivals. These are the tokens in `frontend/src/motion/tokens.ts`; use them, do not invent new durations.
- Motion levels: **Full**, **Reduced**, **Off**, chosen in the account menu, or **Auto** (the default), which follows `prefers-reduced-motion`. Reduced removes every loop, pointer effect, particle and canvas layer and keeps 120 ms fades; Off makes every state instant. The level is on `<html data-motion>`, and the test suite runs in Off.
- Backgrounds are a stack: base colour, slow aurora blobs (at most 18% opacity), an optional canvas field, grain and vignette. Each page picks a variant (`frontend/src/motion/variants.ts`). Text on a background must keep 4.5:1; `motion/contrast.test.ts` checks the brightest area every variant can produce.
- Animate only `transform` and `opacity`; per-frame work never goes through React state; never use `backdrop-filter` over an animating layer (it cost about a third of the frame rate when measured, D-69).
- A background may follow the music only through the beat clock (`motion/beat.ts`): the playing track's BPM, energy and valence and the synced position. It never analyses the audio and never touches the audio element or the sync code.
- Flash limit: nothing pulses more than three times a second; above 160 BPM the pulse runs at half rate.
- Exceptions to "only `transform` and `opacity`" are small and recorded (MOTION_PLAN section 17.2): the mood and tally bar fills, the tug-of-war divider, field errors opening and the invite panel unfolding. Do not add more; if a new effect needs layout properties, measure it first.
- Hover effects are written inside `@media (hover: hover)`; `pages/Polish.test.tsx` fails if a `:hover` rule is outside it.
- Effects on items that were already in the room when the page loaded do not play; wait for the store's `loaded` flag (D-69).
- Quiet screens: Admin is a work screen, so the console scene, the logo and the page hold still on it. A problem screen (not found, a lounge that cannot be opened, the admin refusal, a summary error) shows the calm scene and a logo mark that skips once.
- A confirmation is shown twice on purpose: the inline words (for screen readers and for a person who looks away) and a toast with a different sentence, so a test or a reader never meets the same text twice.
- Decorative drawings are `aria-hidden`; every animated number keeps its final value in the document; every chart keeps its description and table.

---

### Every control does something

- A button, link, card or chip must navigate, act or open something real. Text that only informs must not look like a control (no borders, hover raise or pointer cursor). A control that cannot work is not shown, rather than shown dead. Rules and the audit are in `docs/FUNCTIONALITY_PLAN.md`.
- A track name is a link to its page wherever it appears. In the lounge it opens in a new tab so the live connection is kept; elsewhere it opens in place. A track with no audio has no Play button.
- A card with one main action uses a stretched link (the title link covers the card, other buttons sit above it), so the whole card is one target and nothing is nested wrongly.
- Do not add a page-level control without a test that clicks it, and re-run the browser walk (`docs/TESTING.md` section 9c).

## 3. Screens

| Route | Screen | Access |
|---|---|---|
| `/login`, `/register` | Auth | public |
| `/` | Dashboard | signed in |
| `/join/:code` | Join by link (returns here after login) | signed in |
| `/lounge/:id` | DJ Lounge console | participant |
| `/lounge/:id/analytics` | Session analytics | participant |
| `/admin` | Track admin | admin |

### 3.1 DJ Lounge console

Desktop (≥ 1200 px):

```
┌────────────────────────────────────────────────────────────────────┐
│ High-Energy EDM   SP-9X2L [copy]    ● 12 here   [Lock] [End]       │
├────────────────────────────────────────────────────────────────────┤
│ (banner: host disconnected / reconnecting / room locked)           │
├──────────────────────────────────────┬─────────────────────────────┤
│ NOW PLAYING                          │ ROOM MOOD                   │
│ Night Drive                          │ 0.72  rising  ▁▂▃▅▆         │
│ Nova Circuit     124 · 8A · 0.78     │ [Pump it up] [Bring it down]│
│ ━━━━━━━━━●────────  1:47 / 3:34  ♥   ├─────────────────────────────┤
├──────────────────┬───────────────────┤ CHAT                        │
│ NEXT UP          │ AI DJ             │ ● Robin: this is a banger   │
│ ▲12 Glass Harbour│ "One step round   │ ○ Sam: what's next?         │
│     126·9B  fits │  the wheel…"      │                             │
│ ▲ 9 Low Tide     │  ▸ Why this track?│ Alex is typing…             │
│     140·8A clash │                   │ [message…            Send]  │
├──────────────────┤ Ask about this    ├─────────────────────────────┤
│ SOUNDCLASH  0:31 │ track [        ]  │ PEOPLE                      │
│ A ████████ 5     │                   │ ● Robin  Host               │
│ B █████    3     │                   │ ● Sam    Co-DJ              │
└──────────────────┴───────────────────┴─────────────────────────────┘
```

Tablet (768–1199 px): two columns; mood moves into the Now Playing panel.
Phone (375–767 px): Now Playing stays at the top and the rest becomes tabs: **Queue**, **Battle**, **AI DJ**, **Chat**, **People**. A dot marks tabs with new activity. An open battle shows a bar above the tabs, so it cannot be missed.

### 3.2 Panel behaviour

| Panel | Details |
|---|---|
| **Now Playing** | Progress is interpolated from the server clock. In the outro window the bar turns amber and reads "Mixing out". The equaliser moves only while playing. "Join audio" appears until the browser allows sound |
| **Next Up** | Rows animate to new positions. The vote button toggles and shows your own vote. Each row says "fits" or "clash" against the current track, with the reason on hover or focus. Co-DJ and Host see promote, remove and add |
| **Soundclash** | Cards with a countdown and tally bars. Empty state: "No battle running. Submit a track to challenge the next one." Picker rows that break a rule are disabled and say why |
| **AI DJ** | Feed of announcements. "Why this track?" opens tempo difference, key relation, energy fit, mood effect and cited notes. Lines from the fallback are labelled "Auto-written". Pending segues show Approve and Reject for Co-DJ and Host, with the time left |
| **Ask** | Answers show their sources as chips that open the original note. "No data" answers look normal, not like errors |
| **Room mood** | Score, direction in words, 5-minute sparkline, and one line on its effect: "Energy rising, so livelier tracks are favoured" |
| **Chat** | Mood dot per message, reactions on hover or long-press, typing line. AI and system lines are visually distinct |
| **People** | Role badge, connection dot, and a Host-only menu: mute, make Co-DJ, transfer Host, remove |

### 3.3 Other screens

- **Dashboard:** live rooms to rejoin first, then Create Lounge and Join with code, then recommendations with a reason on each, then the taste profile (BPM range, Camelot wheel with favoured keys highlighted, energy and valence), then past lounges.
- **Create Lounge:** seed track, vibe, max participants, BPM tolerance (1–8%, with a note that 8% is the widest allowed), Soundclash, AI verbosity, segue approval.
- **Analytics:** duration, peak people, battles, AI questions, tracks played; then the mood timeline with battles marked.
- **Admin:** track list, profile form, timeline editor, audio upload, retrain button with last-trained time. Field errors appear beside the field, from the client and the server.

---

## 4. States every screen must handle

| State | Treatment |
|---|---|
| Loading | Skeletons in the final layout, not spinners |
| Empty | One sentence saying what to do next |
| Error | What happened and how to fix it, with Retry where useful |
| Reconnecting | Amber banner; queue stays visible but controls are disabled |
| Host disconnected | Amber banner with countdown: "Host disconnected. Robin takes over in 18 s" or "Queue paused until the host returns" |
| Room locked | Neutral banner, Host can unlock |
| Muted | Composer disabled: "The host has muted you" |
| Removed or ended | Full-page message with a link to the dashboard or analytics |
| No permission | Control not shown. The server still enforces it |

### Wording

| Event | Message |
|---|---|
| Vote refused | "Your vote didn't go through. Try again." |
| Incompatible entry | "Can't battle: 140 BPM is too far from 124 BPM." |
| Room full | "This room is full (40 of 40)." |
| No valid segue | "No track fits next. Pick one to keep the music going." (Host/Co-DJ) |

---

## 5. Accessibility

- Contrast as measured in §2.
- **Colour is never the only signal.** Mood dots have distinct shapes (filled, ring, bar) and labels. "Fits" and "clash" are words.
- Full keyboard use: visible 2 px cyan focus ring, focus trapped in modals, logical tab order.
- Live regions: announcements and battle results use `aria-live="polite"`. Chat and tallies do not announce every change.
- Queue moves are announced only for your own actions: "Glass Harbour moved to position 1."
- Touch targets at least 44 × 44 px.
- Usable at 375 px wide and 200% zoom with no horizontal page scroll.

---

## 6. Charts

Recharts, for the mood sparkline, mood timeline and taste profile.

- One series per chart, so no legend is needed; label directly.
- Mood axis is fixed at 0–1 with a line at 0.5 (neutral). Never auto-scale it: small changes would look dramatic.
- Tooltips show time, score and number of messages.
- Each chart has a one-sentence text summary for screen readers.

---

## 7. Component inventory

`NowPlayingPanel` · `ProgressBar` · `EqualiserBars` · `QueueList` · `QueueRow` · `CompatibilityTag` · `AcousticBadges` · `SoundclashStage` · `CandidateCard` · `Countdown` · `TrackPicker` · `AnnouncementFeed` · `WhyThisTrack` · `PendingSegue` · `AskBox` · `SourceChip` · `MoodGauge` · `MoodSparkline` · `EnergyVote` · `ChatPanel` · `ChatMessage` · `PresenceList` · `ModerationMenu` · `RoomBanner` · `CamelotWheel` · `TasteProfileCard` · `RecommendationRail` · `AcousticProfileForm` · `TimelineEditor`
