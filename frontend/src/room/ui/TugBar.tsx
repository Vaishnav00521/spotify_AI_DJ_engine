import { m } from "motion/react";

import { useMotionLevel } from "../../motion/level";
import { spring } from "../../motion/tokens";

export function tugShare(left: number, right: number): number {
  const total = left + right;
  return total === 0 ? 50 : Math.round((left / total) * 100);
}

export function TugBar({ left, right }: { left: number; right: number }) {
  const level = useMotionLevel();
  const share = tugShare(left, right);
  return (
    <div aria-hidden="true" data-testid="tug-bar" data-share={share} className="relative h-3 overflow-hidden rounded-full bg-bg">
      <div className="absolute inset-y-0 left-0 bg-coral" style={{ width: `${share}%` }} />
      <div className="absolute inset-y-0 right-0 bg-cyan" style={{ width: `${100 - share}%` }} />
      {level === "off" ? (
        <div className="absolute inset-y-0 w-1 -translate-x-1/2 bg-text" style={{ left: `${share}%` }} />
      ) : (
        <m.div className="absolute inset-y-0 w-1 -translate-x-1/2 bg-text" initial={false} animate={{ left: `${share}%` }} transition={level === "full" ? spring.snappy : { duration: 0.12 }} />
      )}
    </div>
  );
}
