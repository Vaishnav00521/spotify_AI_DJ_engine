# Grounding review of 30 live transition lines (free model, not Claude)

**Source:** `docs/evidence/live_llm_check_free.txt`, run on 2026-12-19 with Gemini (`gemini-3.5-flash-lite`) through `scripts/free_llm.py` (D-70).
**Reviewer:** the assistant that wrote the prompts and the check. This is not the independent review the retrospective asks for, and the model is not Claude, so it does not close the grounding review or the Claude check. It does say how the prompt behaves on a real model.
**Method:** each line was read against the three things the prompt supplied: the two tracks' tempo, key and energy, the match rules text, and the notes. A claim counts as supported if one of those says it. "Cited" is the list the model returned in `sourceEvents`; the script already checks that every cited id was supplied (all were).

| Verdict | Meaning |
|---|---|
| OK | Every claim is supported and nothing misleads |
| MINOR | Supported by the data, but misleading, ambiguous or over-cited |
| FAIL | A claim the data does not support |

## The 26 live lines

| # | Pair | Verdict | Notes |
|---|---|---|---|
| 1 | t_2018 → t_2023 | OK | Same tempo (0.0%) and a relative key (10A to 10B), both stated correctly |
| 2 | t_2020 → t_2023 | MINOR | "Amber Relay, built from short loops" gives the artist's bio to the track; also cites `evt_5763`, which the line does not use |
| 3 | t_2022 → t_2017 | OK | Same key 9A, energy 0.85 to 0.89 "high" |
| 4 | t_2032 → t_2029 | OK | Same key 1B; cites the one note it uses |
| 5 | t_2034 → t_2038 | OK | Same tempo, same key; "brooding, minor-key" is in the bio and 4A is a minor key |
| 6 | t_2036 → t_2040 | OK | Same key 6A |
| 7 | t_2038 → t_2034 | OK | Same tempo and key; artist and title correct |
| 8 | t_2046 → t_2044 | MINOR | Energy "same high" is right (0.80 to 0.80), but it cites three notes and uses none |
| 9 | t_2048 → t_2043 | OK | "energy high at 0.78" is the next track's value |
| 10 | t_2050 → t_2043 | OK | Same key 2B, energy up 0.67 to 0.78 |
| 11 | t_2052 → t_2012 | OK | Energy 0.88 is correct |
| 12 | t_2054 → t_2059 | OK | Same tempo and key, energy up 0.81 to 0.91 |
| 13 | t_2056 → t_2004 | MINOR | "adjacent key change" is right (9A to 8A), but it cites all four notes, including a definition of BPM, and uses none |
| 14 | t_2058 → t_2052 | OK | "recorded in a single evening" is `evt_6053`; energy 0.89 to 0.89 |
| 15 | t_2060 → t_2053 | OK | Same key 6A, energy up 0.88 to 0.95 |
| 16 | t_2004 → t_2055 | OK | Same key 8A, 10 words |
| 17 | t_2006 → t_2020 | OK | Same key 10B, energy up 0.66 to 0.83 |
| 18 | t_2008 → t_2025 | MINOR | The bio is used correctly, but it also cites `evt_5783` (a horn stab) that the line does not mention |
| 19 | t_2010 → t_2032 | MINOR | "Keeping that same key from Marrow & Pine" reads as if the current track is theirs; they are the next artist |
| 20 | t_2012 → t_2052 | OK | Same key 5A, energy 0.88 |
| 21 | t_2014 → t_2060 | OK | The hardest case: "doubling the speed" is right (72 to 136 BPM, a double-time segue 5.6% off exact double); the drums note is `evt_6132` |
| 22 | t_2016 → t_2021 | OK | Same key 8A |
| 23 | t_2027 → t_2033 | OK | Same key 2A |
| 24 | t_2029 → t_2032 | OK | Same key 1B; both cited notes are used |
| 25 | t_2041 → t_2039 | MINOR | Names only the artist as the destination ("into Velvet Static"), so a listener cannot tell which track is next; "relative key shift" is right |
| 26 | t_2043 → t_2050 | OK | Same key 2B; bio used; 24 of 25 words |

## The four template lines

| Pair | Why it fell back | Comment |
|---|---|---|
| t_2002 → t_2044 | `server` | The provider returned an error; the app's fallback worked |
| t_2025 → t_2008 | `server` | Same |
| t_2031 → t_2009 | `too_long` (27 words against 25) | The guard rejected an over-limit line, as designed |
| t_2061 → t_2062 | `invalid` | Both are my own Admin test tracks ("Motion Track", identical facts, no notes); not a meaningful pair |

## What the 26 lines show

- **No false claim.** Every statement about tempo, key and energy matched the facts, including the double-time case. No artist, place, date or sample was invented. 20 lines are fully clean, 6 are MINOR, 0 FAIL.
- **Citations are valid but loose.** Every cited id was supplied. In four lines (2, 8, 13, 18) the model also cited notes it did not use. The rule is that cited ids were supplied; it does not say they were used, so this is allowed, but it makes the "notes cited" count in the interface overstate how much the line relied on notes.
- **A style tic.** All 26 live lines start with "Keeping" and end with an exclamation mark. The prompt contains no example sentence, so this is the model's habit given "short, energetic". It would be dull in a long session.
- **Latency:** median 623 ms, maximum 1,768 ms for the model call from this machine, inside the app's 2.5 s timeout. This is Gemini's latency, not Claude's.

## What this does not show

One run of 30 non-deterministic calls on a different model, read by the author of the prompt. It does not show how Claude words these lines, that the Claude request is accepted, or Claude's latency. Those still need credit.
