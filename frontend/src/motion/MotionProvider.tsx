import { LazyMotion, MotionConfig } from "motion/react";
import { useEffect, type ReactNode } from "react";

import { useMotion, useMotionLevel } from "./level";

const loadFeatures = () => import("./features").then((module) => module.default);

export function MotionProvider({ children }: { children: ReactNode }) {
  const level = useMotionLevel();
  const setOsReduced = useMotion((s) => s.setOsReduced);

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    setOsReduced(query.matches);
    const change = (event: MediaQueryListEvent) => setOsReduced(event.matches);
    query.addEventListener("change", change);
    return () => query.removeEventListener("change", change);
  }, [setOsReduced]);

  useEffect(() => {
    document.documentElement.dataset.motion = level;
  }, [level]);

  return (
    <LazyMotion features={loadFeatures}>
      <MotionConfig
        reducedMotion={level === "full" ? "never" : "always"}
        {...(level === "off" ? { transition: { duration: 0 } } : {})}
      >
        {children}
      </MotionConfig>
    </LazyMotion>
  );
}
