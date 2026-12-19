import { AnimatePresence, m } from "motion/react";
import { useEffect, useRef } from "react";
import { useLocation, useNavigationType, useOutlet } from "react-router";

import { useMotionLevel } from "./level";
import { dur, ease } from "./tokens";

const FOCUS_TRIES = 25;
const FOCUS_EVERY_MS = 60;

export function focusHeading(): boolean {
  const active = document.activeElement;
  if (active && active !== document.body && active.tagName !== "HTML") return true;
  const heading = document.querySelector<HTMLElement>("main h1");
  if (!heading) return false;
  heading.setAttribute("tabindex", "-1");
  heading.focus({ preventScroll: true });
  return true;
}

export function PageTransition() {
  const outlet = useOutlet();
  const { pathname } = useLocation();
  const level = useMotionLevel();
  const back = useNavigationType() === "POP";
  const first = useRef(true);

  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    window.scrollTo(0, 0);
    let tries = 0;
    const timer = setInterval(() => {
      tries += 1;
      if (focusHeading() || tries >= FOCUS_TRIES) clearInterval(timer);
    }, FOCUS_EVERY_MS);
    return () => clearInterval(timer);
  }, [pathname]);

  if (level === "off") return <div key={pathname}>{outlet}</div>;
  const full = level === "full";
  const rise = full && !back ? 12 : 0;
  const slide = full && back ? -18 : 0;
  return (
    <AnimatePresence mode="wait" initial={false}>
      <m.div
        key={pathname}
        initial={{ opacity: 0, y: rise, x: slide }}
        animate={{ opacity: 1, y: 0, x: 0, transition: { duration: dur.panel, ease: ease.out } }}
        exit={{ opacity: 0, y: full && !back ? -8 : 0, x: full && back ? 18 : 0, transition: { duration: dur.control } }}
      >
        {outlet}
      </m.div>
    </AnimatePresence>
  );
}
