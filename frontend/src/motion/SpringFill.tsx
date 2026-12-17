import { m } from "motion/react";

import { useMotionLevel } from "./level";
import { spring } from "./tokens";

export function SpringFill({ percent, className = "bg-violet" }: { percent: number; className?: string }) {
  const level = useMotionLevel();
  const base = `h-full rounded-full ${className}`;
  if (level === "off") return <div className={base} style={{ width: `${percent}%` }} />;
  return <m.div className={base} initial={false} animate={{ width: `${percent}%` }} transition={level === "full" ? spring.soft : { duration: 0.12 }} />;
}
