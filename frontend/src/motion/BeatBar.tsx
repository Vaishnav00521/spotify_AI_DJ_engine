import { useEffect, useRef } from "react";

import { useBeatSource } from "./beat";
import { subscribeFrame } from "./clock";
import { useMotionLevel } from "./level";

const SEGMENTS = [0, 1, 2, 3] as const;

export function BeatBar() {
  const source = useBeatSource();
  const level = useMotionLevel();
  const refs = useRef<(HTMLSpanElement | null)[]>([]);
  const active = level === "full" && source !== null;
  useEffect(() => {
    if (!source || level !== "full") return;
    return subscribeFrame(() => {
      const frame = source.frame(Date.now());
      refs.current.forEach((segment, index) => {
        if (!segment) return;
        const opacity = index === frame.bar ? 0.35 + 0.65 * frame.pulse : index < frame.bar ? 0.5 : 0.14;
        segment.style.opacity = opacity.toFixed(2);
      });
    });
  }, [source, level]);
  if (!active) return null;
  return (
    <span aria-hidden="true" data-testid="beat-bar" className="flex h-1 w-20 gap-1 sm:w-28">
      {SEGMENTS.map((index) => (
        <span
          key={index}
          ref={(node) => {
            refs.current[index] = node;
          }}
          className="h-full grow rounded-full bg-cyan"
          style={{ opacity: 0.14 }}
        />
      ))}
    </span>
  );
}
