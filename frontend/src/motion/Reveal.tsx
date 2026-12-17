import { m } from "motion/react";
import { Children, type ReactNode } from "react";

import { useMotionLevel } from "./level";
import { dur, ease, staggerDelay } from "./tokens";

interface RevealProps {
  children: ReactNode;
  className?: string;
  delay?: number;
  y?: number;
  once?: boolean;
}

export function Reveal({ children, className, delay = 0, y = 12, once = true }: RevealProps) {
  const level = useMotionLevel();
  if (level === "off") return <div className={className}>{children}</div>;
  const rise = level === "full" ? y : 0;
  return (
    <m.div
      className={className}
      initial={{ opacity: 0, y: rise }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once, amount: 0.15 }}
      transition={{ duration: level === "full" ? dur.panel : dur.control, delay: level === "full" ? delay : 0, ease: ease.out }}
    >
      {children}
    </m.div>
  );
}

export function Stagger({ children, className, y = 12 }: { children: ReactNode; className?: string; y?: number }) {
  return (
    <div className={className}>
      {Children.map(children, (child, index) => (
        <Reveal delay={staggerDelay(index)} y={y}>
          {child}
        </Reveal>
      ))}
    </div>
  );
}
