import { AnimatePresence, m } from "motion/react";
import { useEffect, useState } from "react";

import { useMotionLevel } from "./level";
import { onSignal } from "./signals";

export function SuccessFlash() {
  const level = useMotionLevel();
  const [flash, setFlash] = useState(0);

  useEffect(
    () =>
      onSignal((signal) => {
        if (signal === "success" && level === "full") setFlash((n) => n + 1);
      }),
    [level],
  );

  return (
    <AnimatePresence>
      {flash > 0 && (
        <m.div
          key={flash}
          aria-hidden="true"
          data-testid="success-flash"
          className="success-flash"
          initial={{ opacity: 0.75, scale: 0.05 }}
          animate={{ opacity: 0, scale: 3.4 }}
          transition={{ duration: 0.75, ease: [0.22, 1, 0.36, 1], opacity: { duration: 0.75, ease: "easeIn" } }}
          onAnimationComplete={() => setFlash(0)}
        />
      )}
    </AnimatePresence>
  );
}
