import type { CSSProperties } from "react";
import { useEffect, useState } from "react";

import { useMotionLevel } from "../../motion/level";

const ANGLES = [0, 60, 120, 180, 240, 300] as const;

export function HeartBurst({ trigger }: { trigger: boolean }) {
  const level = useMotionLevel();
  const [shown, setShown] = useState(false);
  useEffect(() => {
    if (!trigger || level !== "full") return;
    setShown(true);
    const id = window.setTimeout(() => setShown(false), 800);
    return () => window.clearTimeout(id);
  }, [trigger, level]);
  if (!shown) return null;
  return (
    <span aria-hidden="true" data-testid="heart-burst" className="pointer-events-none absolute left-6 top-1/2">
      {ANGLES.map((angle) => (
        <span
          key={angle}
          className="heart-burst"
          style={{ "--bx": `${Math.round(Math.cos((angle * Math.PI) / 180) * 26)}px`, "--by": `${Math.round(Math.sin((angle * Math.PI) / 180) * 26)}px` } as CSSProperties}
        />
      ))}
    </span>
  );
}
