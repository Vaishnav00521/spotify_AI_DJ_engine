export function partOfDay(hour: number): string {
  if (hour >= 5 && hour < 12) return "Good morning";
  if (hour >= 12 && hour < 17) return "Good afternoon";
  if (hour >= 17 && hour < 22) return "Good evening";
  return "Late night listening";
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
