import { useEffect } from "react";

import { buttonPrimary } from "../../components/Field";
import { LogoMark } from "../../motion/LogoMark";
import { useMotionLevel } from "../../motion/level";
import { emit } from "../../motion/signals";
import { SplitText } from "../../motion/SplitText";
import { showToast } from "../../motion/toast";

export const CEREMONY_MS = 2800;

export function CreatedCeremony({ code, onDone }: { code: string; onDone: () => void }) {
  const level = useMotionLevel();
  const full = level === "full";

  useEffect(() => {
    if (!full) {
      showToast(`Lounge created. Invite code ${code}`, "success");
      onDone();
      return;
    }
    emit("success");
    const timer = window.setTimeout(onDone, CEREMONY_MS);
    const key = (event: KeyboardEvent) => {
      if (event.key === "Escape") onDone();
    };
    document.addEventListener("keydown", key);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("keydown", key);
    };
  }, [full, code, onDone]);

  if (!full) return null;
  return (
    <div
      role="status"
      aria-label={`Lounge created. Invite code ${code}`}
      data-testid="created-ceremony"
      className="ceremony fixed inset-0 z-50 grid place-items-center bg-bg/85"
      onClick={onDone}
    >
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 grid place-items-center">
        {[0, 1, 2, 3].map((i) => (
          <span key={i} className="ceremony-ring absolute h-72 w-72 rounded-full border border-violet" style={{ animationDelay: `${i * 0.28}s` }} />
        ))}
      </div>
      <div className="relative space-y-5 text-center">
        <div className="mx-auto w-fit">
          <LogoMark size={72} entrance idle={false} />
        </div>
        <h2 className="font-display text-3xl font-semibold tracking-tight">
          <SplitText text="Lounge created" baseDelay={0.25} />
        </h2>
        <p aria-hidden="true" className="font-mono text-4xl tracking-[0.3em] text-violet">
          <SplitText text={code} by="char" baseDelay={0.7} step={0.08} />
        </p>
        <p className="rise-in text-sm text-muted" style={{ animationDelay: "1.4s" }}>
          Share this code. Music starts when you press Start the lounge.
        </p>
        <button type="button" className={`${buttonPrimary} rise-in`} style={{ animationDelay: "1.5s" }} onClick={onDone}>
          Continue
        </button>
      </div>
    </div>
  );
}
