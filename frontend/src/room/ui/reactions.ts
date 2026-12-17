export const MAX_BUBBLES = 12;
export const BUBBLE_MS = 2400;

export interface Bubble {
  id: number;
  emoji: string;
  count: number;
  left: number;
}

export function reactionTotals(messages: readonly { messageId: string; reactions: Record<string, number> }[]): Record<string, number> {
  const totals: Record<string, number> = {};
  for (const message of messages) {
    for (const [emoji, count] of Object.entries(message.reactions)) totals[`${message.messageId}|${emoji}`] = count;
  }
  return totals;
}

export function newReactions(before: Record<string, number>, after: Record<string, number>): { emoji: string; count: number }[] {
  const gained = new Map<string, number>();
  for (const [key, count] of Object.entries(after)) {
    const added = count - (before[key] ?? 0);
    if (added <= 0) continue;
    const emoji = key.slice(key.indexOf("|") + 1);
    gained.set(emoji, (gained.get(emoji) ?? 0) + added);
  }
  return [...gained].map(([emoji, count]) => ({ emoji, count }));
}

export function addBubbles(existing: readonly Bubble[], incoming: readonly { emoji: string; count: number }[], firstId: number, random: () => number): Bubble[] {
  const next = [...existing];
  incoming.forEach((item, index) => {
    next.push({ id: firstId + index, emoji: item.emoji, count: item.count, left: 8 + Math.round(random() * 80) });
  });
  return next.slice(-MAX_BUBBLES);
}
