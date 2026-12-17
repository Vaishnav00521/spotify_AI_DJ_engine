import type { CSSProperties } from "react";

import { Equaliser } from "../motion/Equaliser";

const SEGMENTS = 8;
const RADIUS = 52;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

export type RingState = "joining" | "failed";

export function JoinRing({ state }: { state: RingState }) {
  const gap = state === "failed" ? 14 : 0;
  const segment = CIRCUMFERENCE / SEGMENTS;
  return (
    <div aria-hidden="true" data-testid="join-ring" data-state={state} className="join-ring relative mx-auto h-36 w-36">
      <svg viewBox="0 0 120 120" className="absolute inset-0 h-full w-full -rotate-90" fill="none">
        <circle cx="60" cy="60" r={RADIUS} stroke="var(--color-raised)" strokeWidth="3" />
        {state === "joining" ? (
          <>
            <circle cx="60" cy="60" r={RADIUS} stroke="var(--color-violet)" strokeWidth="3" strokeLinecap="round" className="ring-close" pathLength={1} strokeDasharray="1" />
            <circle cx="60" cy="60" r={RADIUS} stroke="var(--color-cyan)" strokeWidth="3" strokeLinecap="round" className="ring-orbit" pathLength={1} strokeDasharray="0.12 0.88" />
          </>
        ) : (
          Array.from({ length: SEGMENTS }, (_, i) => {
            const angle = (i + 0.5) * (360 / SEGMENTS);
            const rad = (angle * Math.PI) / 180;
            return (
              <circle
                key={i}
                cx="60"
                cy="60"
                r={RADIUS}
                stroke="var(--color-coral)"
                strokeWidth="3"
                strokeLinecap="round"
                strokeDasharray={`${segment - gap} ${CIRCUMFERENCE - segment + gap}`}
                strokeDashoffset={-i * segment}
                className="ring-shard"
                style={{ "--dx": `${Math.cos(rad) * 5}px`, "--dy": `${Math.sin(rad) * 5}px` } as CSSProperties}
              />
            );
          })
        )}
      </svg>
      <div className="absolute inset-0 flex items-center justify-center">
        <Equaliser moving={state === "joining"} bars={5} className="h-8" />
      </div>
    </div>
  );
}
