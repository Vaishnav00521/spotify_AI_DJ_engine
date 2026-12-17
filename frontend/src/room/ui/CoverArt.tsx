import { useId } from "react";

import { coverColors, coverSpec, type CoverInput } from "./cover";

const SIZE = 176;
const CENTER = SIZE / 2;
const DISC = 70;
const RING_RADIUS = 82;

export function CoverArt({ track, playing }: { track: CoverInput; playing: boolean }) {
  const id = useId();
  const spec = coverSpec(track);
  const { from, to } = coverColors(spec);
  const step = (DISC - 16) / spec.rings;
  return (
    <svg
      aria-hidden="true"
      data-testid="cover-art"
      data-playing={playing ? "true" : "false"}
      viewBox={`0 0 ${SIZE} ${SIZE}`}
      className="h-32 w-32 shrink-0 sm:h-40 sm:w-40"
    >
      <defs>
        <linearGradient id={`${id}-fill`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor={from} />
          <stop offset="1" stopColor={to} />
        </linearGradient>
      </defs>
      <circle cx={CENTER} cy={CENTER} r={RING_RADIUS} fill="none" stroke="var(--color-raised)" strokeWidth="3" />
      <circle
        cx={CENTER}
        cy={CENTER}
        r={RING_RADIUS}
        fill="none"
        stroke="var(--color-cyan)"
        strokeWidth="3"
        strokeLinecap="round"
        pathLength={1}
        strokeDasharray={`${spec.energy.toFixed(3)} 1`}
        transform={`rotate(-90 ${CENTER} ${CENTER})`}
      />
      <g className="cover-spin">
        <circle cx={CENTER} cy={CENTER} r={DISC} fill={`url(#${id}-fill)`} />
        {Array.from({ length: spec.rings }, (_, index) => (
          <circle key={index} cx={CENTER} cy={CENTER} r={DISC - 6 - index * step} fill="none" stroke="#fff" strokeOpacity={0.1 + (index % 2) * 0.07} strokeWidth="1" />
        ))}
        <path d={`M ${CENTER - 44} ${CENTER - 38} A 58 58 0 0 1 ${CENTER + 8} ${CENTER - 58}`} fill="none" stroke="#fff" strokeOpacity="0.28" strokeWidth="3" strokeLinecap="round" />
        <circle cx={CENTER} cy={CENTER} r="14" fill="var(--color-bg)" fillOpacity="0.85" />
        <circle cx={CENTER} cy={CENTER} r="3" fill="var(--color-text)" />
      </g>
    </svg>
  );
}
