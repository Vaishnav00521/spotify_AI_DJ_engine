import { AnimatePresence } from "motion/react";
import type { ReactNode } from "react";

import { useMotionLevel } from "./level";

export function Presence({ children }: { children: ReactNode }) {
  const level = useMotionLevel();
  if (level !== "full") return <>{children}</>;
  return (
    <AnimatePresence initial={false} mode="popLayout">
      {children}
    </AnimatePresence>
  );
}
