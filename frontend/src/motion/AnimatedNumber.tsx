import { animate, m, useMotionValue, useTransform } from "motion/react";
import { useEffect, useRef } from "react";

import { useMotionLevel } from "./level";
import { ease } from "./tokens";

interface AnimatedNumberProps {
  value: number;
  className?: string;
  digits?: number;
  from?: number;
  delay?: number;
  duration?: number;
  format?: (value: number) => string;
}

export function AnimatedNumber({ value, className = "", digits = 0, from, delay = 0, duration = 0.6, format }: AnimatedNumberProps) {
  const level = useMotionLevel();
  const mv = useMotionValue(from ?? value);
  const show = (v: number) => (format ? format(v) : v.toFixed(digits));
  const shown = useTransform(mv, show);
  const first = useRef(true);

  useEffect(() => {
    if (level !== "full" || (first.current && from === undefined)) {
      mv.set(value);
      first.current = false;
      return;
    }
    const wait = first.current ? delay : 0;
    first.current = false;
    const controls = animate(mv, value, { duration, delay: wait, ease: ease.out });
    return () => controls.stop();
  }, [value, level, mv, from, delay, duration]);

  if (level !== "full") return <span className={`tabular-nums ${className}`}>{show(value)}</span>;
  return (
    <span className={`tabular-nums ${className}`}>
      <m.span aria-hidden="true">{shown}</m.span>
      <span className="sr-only">{show(value)}</span>
    </span>
  );
}
