export function summarySentence(live: number, past: number): string {
  const lounges =
    live === 0 ? "You are not in a live lounge." : `You are in ${live} live ${live === 1 ? "lounge" : "lounges"}.`;
  return past === 0 ? lounges : `${lounges} ${past} past ${past === 1 ? "session" : "sessions"} below.`;
}

export const REASON_LABEL = {
  similar_to: "Similar",
  co_listeners: "Listeners like you",
  popular: "Popular",
} as const;

export const REASON_TONE = {
  similar_to: "var(--color-violet)",
  co_listeners: "var(--color-cyan)",
  popular: "var(--color-amber)",
} as const;

export const REASON_TEXT = {
  similar_to: "text-violet",
  co_listeners: "text-cyan",
  popular: "text-amber",
} as const;
