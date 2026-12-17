import { useEffect, useRef, useState } from "react";

import { useMotionLevel } from "../../motion/level";
import { useRoom } from "../store";
import type { ChatMessage } from "../protocol";
import { addBubbles, BUBBLE_MS, newReactions, reactionTotals, type Bubble } from "./reactions";

export function ReactionFloat({ messages }: { messages: readonly ChatMessage[] }) {
  const level = useMotionLevel();
  const loaded = useRoom((s) => s.loaded);
  const armed = useRef(false);
  const totals = useRef(reactionTotals(messages));
  const nextId = useRef(1);
  const [bubbles, setBubbles] = useState<Bubble[]>([]);
  useEffect(() => {
    const after = reactionTotals(messages);
    if (!armed.current) {
      totals.current = after;
      armed.current = loaded;
      return;
    }
    const gained = newReactions(totals.current, after);
    totals.current = after;
    if (gained.length === 0 || level !== "full") return;
    const firstId = nextId.current;
    nextId.current += gained.length;
    setBubbles((before) => addBubbles(before, gained, firstId, Math.random));
    const ids = gained.map((_, index) => firstId + index);
    const timer = window.setTimeout(() => setBubbles((before) => before.filter((bubble) => !ids.includes(bubble.id))), BUBBLE_MS);
    return () => window.clearTimeout(timer);
  }, [messages, level, loaded]);
  if (level !== "full" || bubbles.length === 0) return null;
  return (
    <div aria-hidden="true" data-testid="reaction-float" className="pointer-events-none absolute inset-x-0 bottom-0 top-0 overflow-visible">
      {bubbles.map((bubble) => (
        <span key={bubble.id} className="float-bubble text-2xl" style={{ left: `${bubble.left}%` }}>
          {bubble.emoji}
          {bubble.count > 1 && <span className="ml-1 font-mono text-xs text-muted">×{bubble.count}</span>}
        </span>
      ))}
    </div>
  );
}
