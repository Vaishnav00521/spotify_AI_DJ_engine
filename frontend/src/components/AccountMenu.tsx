import { AnimatePresence, m } from "motion/react";
import { useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router";

import { useMotionLevel } from "../motion/level";
import { dur, ease } from "../motion/tokens";
import { useAuth } from "../state/auth";
import { buttonSecondary } from "./Field";
import { MotionChoice } from "./MotionChoice";

export function AccountMenu() {
  const user = useAuth((s) => s.user);
  const signOut = useAuth((s) => s.signOut);
  const level = useMotionLevel();
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const panelId = useId();

  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (root.current && !root.current.contains(event.target as Node)) setOpen(false);
    };
    const key = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      trigger.current?.focus();
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", key);
    };
  }, [open]);

  if (!user) return null;
  const initial = user.displayName.trim().charAt(0).toUpperCase() || "?";

  const body = (
    <div id={panelId} role="group" aria-label="Account" className="w-72 space-y-4 rounded-(--radius-panel) border border-border bg-raised p-4 shadow-xl">
      <div className="min-w-0">
        <p className="truncate font-medium">{user.displayName}</p>
        <p className="truncate text-sm text-muted">{user.email}</p>
      </div>
      <MotionChoice />
      <Link to="/profile" onClick={() => setOpen(false)} className={`${buttonSecondary} flex w-full items-center justify-center`}>
        Profile and settings
      </Link>
      <button type="button" className={`${buttonSecondary} w-full`} onClick={() => void signOut()}>
        Sign out
      </button>
    </div>
  );

  return (
    <div
      ref={root}
      className="relative"
      onBlur={(event) => {
        if (open && !root.current?.contains(event.relatedTarget as Node | null)) setOpen(false);
      }}
    >
      <button
        ref={trigger}
        type="button"
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        onClick={() => setOpen((v) => !v)}
        className="flex min-h-11 items-center gap-2 rounded-(--radius-control) border border-control px-3 text-sm font-medium transition-colors hover:bg-raised"
      >
        <span aria-hidden="true" className="grid h-6 w-6 place-items-center rounded-full bg-violet text-xs font-semibold text-bg">
          {initial}
        </span>
        <span>
          <span className="sr-only">Account: </span>
          <span className="hidden sm:inline">{user.displayName}</span>
        </span>
      </button>
      {level === "off" ? (
        open && <div className="absolute right-0 z-40 mt-2">{body}</div>
      ) : (
        <AnimatePresence>
          {open && (
            <m.div
              key="menu"
              initial={{ opacity: 0, scale: level === "full" ? 0.96 : 1, y: level === "full" ? -6 : 0 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: level === "full" ? 0.97 : 1 }}
              transition={{ duration: dur.control + 0.06, ease: ease.out }}
              className="absolute right-0 z-40 mt-2 origin-top-right"
            >
              {body}
            </m.div>
          )}
        </AnimatePresence>
      )}
    </div>
  );
}
