import { AnimatePresence, m } from "motion/react";
import { useEffect, useRef } from "react";

import { useMotionLevel } from "./level";
import { dur, ease } from "./tokens";
import { useToasts, type ToastItem } from "./toast";

export const TOAST_MS = 4000;

const TONE: Record<ToastItem["tone"], string> = {
  info: "border-control",
  success: "border-cyan",
  problem: "border-coral",
};

function Toast({ toast }: { toast: ToastItem }) {
  const dismiss = useToasts((s) => s.dismiss);
  const level = useMotionLevel();
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  function arm() {
    clear();
    timer.current = setTimeout(() => dismiss(toast.id), TOAST_MS);
  }
  function clear() {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  }

  useEffect(() => {
    arm();
    return clear;
  }, [toast.id]);

  const body = (
    <>
      {toast.tone === "success" && (
        <svg aria-hidden="true" viewBox="0 0 20 20" className="h-5 w-5 shrink-0 text-cyan">
          <path className="toast-check" d="M4 10.5l4 4 8-9" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" pathLength={1} />
        </svg>
      )}
      <span>{toast.text}</span>
    </>
  );
  const classes = `pointer-events-auto flex items-center gap-3 rounded-(--radius-panel) border bg-raised px-4 py-3 text-sm shadow-lg ${TONE[toast.tone]}`;
  const handlers = { onMouseEnter: clear, onMouseLeave: arm, onFocus: clear, onBlur: arm };

  if (level === "off") {
    return (
      <div className={classes} {...handlers}>
        {body}
      </div>
    );
  }
  return (
    <m.div
      layout
      className={classes}
      {...handlers}
      initial={{ opacity: 0, y: level === "full" ? 16 : 0 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: level === "full" ? 8 : 0 }}
      transition={{ duration: dur.panel, ease: ease.out }}
    >
      {body}
    </m.div>
  );
}

export function ToastHost() {
  const toasts = useToasts((s) => s.toasts);
  const dismissNewest = useToasts((s) => s.dismissNewest);
  const level = useMotionLevel();

  useEffect(() => {
    if (toasts.length === 0) return;
    const key = (event: KeyboardEvent) => {
      if (event.key === "Escape") dismissNewest();
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [toasts.length, dismissNewest]);

  const items = toasts.map((toast) => <Toast key={toast.id} toast={toast} />);
  return (
    <div aria-live="polite" className="pointer-events-none fixed bottom-4 left-1/2 z-50 flex w-[min(92vw,26rem)] -translate-x-1/2 flex-col gap-2">
      {level === "off" ? items : <AnimatePresence initial={false}>{items}</AnimatePresence>}
    </div>
  );
}
