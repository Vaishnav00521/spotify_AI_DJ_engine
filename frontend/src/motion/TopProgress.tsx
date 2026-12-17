import { useEffect, useState } from "react";

import { useBusy } from "./activity";
import { useMotionLevel } from "./level";

export const SHOW_AFTER_MS = 250;

export function TopProgress() {
  const busy = useBusy();
  const level = useMotionLevel();
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    if (!busy) {
      setVisible(false);
      return;
    }
    const timer = setTimeout(() => setVisible(true), SHOW_AFTER_MS);
    return () => clearTimeout(timer);
  }, [busy]);

  if (!visible || level === "off") return null;
  return (
    <div aria-hidden="true" data-testid="top-progress" className="top-progress">
      <span className="top-progress-bar" />
    </div>
  );
}
