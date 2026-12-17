import { animate, m, useMotionValue, useTransform } from "motion/react";
import { useEffect, useRef } from "react";

import { useMotionLevel } from "./level";
import { ease } from "./tokens";

export function AnimatedNumber({ value, className = "", digits = 0 }: { value: number; className?: string; digits?: number }) {
  const level = useMotionLevel();
  const mv = useMotionValue(value);
  const shown = useTransform(mv, (v) => v.toFixed(digits));
  const first = useRef(true);

  useEffect(() => {
    if (level !== "full" || first.current) {
      mv.set(value);
      first.current = false;
      return;
    }
    const controls = animate(mv, value, { duration: 0.6, ease: ease.out });
    return () => controls.stop();
  }, [value, level, mv]);

  if (level !== "full") return <span className={`tabular-nums ${className}`}>{value.toFixed(digits)}</span>;
  return (
    <span className={`tabular-nums ${className}`}>
      <m.span aria-hidden="true">{shown}</m.span>
      <span className="sr-only">{value.toFixed(digits)}</span>
    </span>
  );
}
