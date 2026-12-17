import { m } from "motion/react";
import { useEffect, useState } from "react";

import { AnimatedNumber } from "../../motion/AnimatedNumber";
import { useMotionLevel } from "../../motion/level";
import { spring } from "../../motion/tokens";
import { TypeOut } from "./TypeOut";

const STEP_MS = [3200, 3000, 4200, 3600] as const;

const ROWS = [
  { id: "glass", title: "Glass Harbour", detail: "Nova Circuit · 126 BPM · 9A", fits: true, votes: 2 },
  { id: "tide", title: "Neon Tide", detail: "Nova Circuit · 124 BPM · 8B", fits: true, votes: 1 },
  { id: "bloom", title: "Static Bloom", detail: "Ivory Static · 142 BPM · 3A", fits: false, votes: 0 },
] as const;

const AI_LINE = "Next: Glass Harbour. 1.6% faster, and 9A is one step from 8A.";

export function LivePreview({ className = "" }: { className?: string }) {
  const level = useMotionLevel();
  const animated = level === "full";
  const [step, setStep] = useState(3);
  const [cycle, setCycle] = useState(0);

  useEffect(() => {
    if (!animated) {
      setStep(3);
      return;
    }
    let index = 0;
    let timer: ReturnType<typeof setTimeout>;
    const run = () => {
      setStep(index);
      timer = setTimeout(() => {
        index = (index + 1) % STEP_MS.length;
        if (index === 0) setCycle((n) => n + 1);
        run();
      }, STEP_MS[index]);
    };
    run();
    return () => clearTimeout(timer);
  }, [animated]);

  const voted = step >= 1;
  const rows = voted ? [ROWS[0], ROWS[1], ROWS[2]] : [ROWS[1], ROWS[0], ROWS[2]];
  const mood = step >= 3 ? 78 : 50;

  return (
    <div aria-hidden="true" data-testid="live-preview" className={`glass-card rounded-(--radius-panel) p-4 ${className}`}>
      <div className="mb-3 flex items-center justify-between text-xs text-muted">
        <span>Sample lounge · made-up tracks</span>
        <span className="flex items-center gap-1.5 text-cyan">
          <span className="h-1.5 w-1.5 rounded-full bg-cyan" />
          Live
        </span>
      </div>
      <p className="mb-3 truncate rounded-(--radius-control) bg-raised px-3 py-2 text-sm">
        <span className="text-muted">Now playing </span>
        <span className="font-display font-semibold">Night Drive</span>
        <span className="font-mono text-xs text-muted"> · Nova Circuit · 124 BPM · 8A</span>
      </p>
      <ol className="space-y-1.5">
        {rows.map((row, index) => {
          const votes = row.id === "glass" && voted ? 3 : row.votes;
          return (
            <m.li
              key={row.id}
              layout={animated ? "position" : false}
              transition={spring.soft}
              className="flex items-center gap-3 rounded-(--radius-control) bg-raised/80 px-3 py-2"
            >
              <span className="w-4 text-center font-mono text-xs text-muted">{index + 1}</span>
              <div className="min-w-0 grow">
                <p className="truncate text-sm font-medium">{row.title}</p>
                <p className="truncate font-mono text-xs text-muted">{row.detail}</p>
              </div>
              <span className={`text-xs ${row.fits ? "text-cyan" : "text-amber"}`}>{row.fits ? "Fits" : "Clash"}</span>
              <span className={`flex min-w-10 items-center justify-center gap-1 rounded border px-2 py-1 font-mono text-xs ${row.id === "glass" && voted ? "border-violet text-violet" : "border-control text-muted"}`}>
                <span>▲</span>
                <AnimatedNumber value={votes} />
              </span>
            </m.li>
          );
        })}
      </ol>
      <div className="mt-3 h-[6.6rem] overflow-hidden rounded-(--radius-control) border border-border p-3">
        <p className="mb-1 flex items-center gap-2 text-xs font-medium text-violet">
          <span className="grid h-4 w-4 place-items-center rounded-full bg-violet text-[10px] text-bg">AI</span>
          AI DJ
        </p>
        {step >= 2 ? (
          <>
            <p className="text-sm leading-snug">
              <TypeOut key={cycle} text={AI_LINE} />
            </p>
            <p className="mt-2 flex flex-wrap gap-2 font-mono text-xs">
              <span className="rise-in rounded bg-raised px-2 py-1 text-cyan" style={{ animationDelay: "2.6s" }}>
                126 BPM
              </span>
              <span className="rise-in rounded bg-raised px-2 py-1 text-cyan" style={{ animationDelay: "2.8s" }}>
                8A → 9A
              </span>
            </p>
          </>
        ) : (
          <p className="text-sm text-muted">Listening to the room…</p>
        )}
      </div>
      <div className="mt-3 [@media(max-height:790px)]:hidden">
        <div className="mb-1 flex justify-between text-xs">
          <span className="text-muted">Room mood</span>
          <span className={mood > 65 ? "text-cyan" : "text-muted"}>{mood > 65 ? "▲ Hyped" : "■ Steady"}</span>
        </div>
        <div className="h-2 rounded-full bg-raised">
          <div className="h-full rounded-full bg-violet transition-[width] duration-700 ease-out" style={{ width: `${mood}%` }} />
        </div>
      </div>
    </div>
  );
}
