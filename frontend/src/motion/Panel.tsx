import { m } from "motion/react";
import type { CSSProperties, ReactNode } from "react";

import { useMotionLevel } from "./level";
import { dur, ease } from "./tokens";

interface PanelProps {
  children: ReactNode;
  className?: string;
  live?: boolean;
  labelledBy?: string;
  delay?: number;
  translucent?: boolean;
  style?: CSSProperties;
}

export function Panel({ children, className = "", live = false, labelledBy, delay = 0, translucent = false, style }: PanelProps) {
  const level = useMotionLevel();
  const classes = `panel-edge rounded-(--radius-panel) ${translucent ? "bg-surface/85" : "bg-surface"} p-5 ${live ? "live-ring" : ""} ${className}`;
  if (level === "off") {
    return (
      <section aria-labelledby={labelledBy} className={classes} {...(style ? { style } : {})}>
        {children}
      </section>
    );
  }
  return (
    <m.section
      aria-labelledby={labelledBy}
      className={classes}
      {...(style ? { style } : {})}
      initial={{ opacity: 0, y: level === "full" ? 10 : 0 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: dur.panel, ease: ease.out, delay: level === "full" ? delay : 0 }}
    >
      {children}
    </m.section>
  );
}
