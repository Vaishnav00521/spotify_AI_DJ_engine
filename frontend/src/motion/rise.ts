import type { CSSProperties } from "react";

import { useMotionLevel } from "./level";
import { staggerDelay } from "./tokens";

export interface RiseProps {
  className?: string;
  style?: CSSProperties;
}

export function useRise(base = 0, axis: "y" | "x" = "y"): (index: number) => RiseProps {
  const full = useMotionLevel() === "full";
  const className = axis === "x" ? "slide-in" : "rise-in";
  return (index) => (full ? { className, style: { animationDelay: `${base + staggerDelay(index)}s` } } : {});
}
