import { animate, m, useMotionValue, useTransform } from "motion/react";
import { useEffect, useRef } from "react";

import { useMotionLevel } from "./level";
import { ease } from "./tokens";

export function AnimatedNumber({ value, className = "", digits = 0, from }: { value: number; className?: string; digits?: number; from?: number }) {
  const level = useMotionLevel();
  const mv = useMotionValue(from ?? value);
  const shown = useTransform(mv, (v) => v.toFixed(digits));
  const first = useRef(true);

  useEffect(() => {
    if (level !== "full" || (first.current && from === undefined)) {
      mv.set(value);
      first.current = false;
      return;
    }
    first.current = false;
    const controls = animate(mv, value, { duration: 0.6, ease: ease.out });
    return () => controls.stop();
  }, [value, level, mv, from]);

  if (level !== "full") return <span className={`tabular-nums ${className}`}>{value.toFixed(digits)}</span>;
  return (
    <span className={`tabular-nums ${className}`}>
      <m.span aria-hidden="true">{shown}</m.span>
      <span className="sr-only">{value.toFixed(digits)}</span>
    </span>
  );
}
