import { m } from "motion/react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { fetchAnalytics } from "../api/endpoints";
import { ApiError } from "../api/http";
import type { LoungeAnalytics } from "../api/types";
import { buttonPrimary, buttonSecondary } from "../components/Field";
import { TrackCard } from "../components/tracks/TrackCard";
import { AnimatedNumber } from "../motion/AnimatedNumber";
import { LogoMark } from "../motion/LogoMark";
import { useMotionLevel } from "../motion/level";
import { Panel } from "../motion/Panel";
import { SplitText } from "../motion/SplitText";
import { Skeleton } from "../motion/Skeleton";
import { showToast } from "../motion/toast";
import { spring } from "../motion/tokens";
import { runItBack } from "./runItBack";

type State = { kind: "loading" } | { kind: "ready"; data: LoungeAnalytics } | { kind: "error"; message: string };

export function formatDuration(totalSeconds: number): string {
  const h = Math.floor(totalSeconds / 3600);
  const m = Math.floor((totalSeconds % 3600) / 60);
  const s = totalSeconds % 60;
  if (h > 0) return `${h} h ${m} min`;
  if (m > 0) return `${m} min ${s} s`;
  return `${s} s`;
}

const TILE_STAGGER = 0.06;

export function Figure({
  label,
  value,
  index,
  format,
  empty,
  href,
}: {
  label: string;
  value: number | null;
  index: number;
  format?: (value: number) => string;
  empty?: string;
  href?: string;
}) {
  const level = useMotionLevel();
  return (
    <div className={`rounded-(--radius-control) bg-raised p-4 ${level === "full" ? "rise-in" : ""}`} style={level === "full" ? { animationDelay: `${index * TILE_STAGGER}s` } : undefined}>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="font-display text-2xl font-semibold">
        {value === null ? (
          (empty ?? "No data")
        ) : href ? (
          <a href={href} className="underline decoration-violet underline-offset-4" aria-label={`${value} ${label.toLowerCase()}. Jump to the list`}>
            <AnimatedNumber value={value} from={0} delay={index * TILE_STAGGER} duration={0.9} {...(format ? { format } : {})} />
          </a>
        ) : (
          <AnimatedNumber value={value} from={0} delay={index * TILE_STAGGER} duration={0.9} {...(format ? { format } : {})} />
        )}
      </dd>
    </div>
  );
}

export function readingLabel(point: { ts: number; score: number; sampleSize: number }, first: number): string {
  const minute = ((point.ts - first) / 60000).toFixed(1);
  return `Minute ${minute} · mood ${Math.round(point.score * 100)} · ${point.sampleSize} ${point.sampleSize === 1 ? "message" : "messages"}`;
}

function Timeline({ points }: { points: LoungeAnalytics["sentimentTimeline"] }) {
  if (points.length === 0) {
    return <p className="text-sm text-muted">No chat mood was recorded for this lounge.</p>;
  }
  const w = 560;
  const h = 140;
  const first = points[0]?.ts ?? 0;
  const last = points.at(-1)?.ts ?? first;
  const span = Math.max(1, last - first);
  const x = (ts: number) => 8 + ((ts - first) / span) * (w - 16);
  const y = (score: number) => h - 8 - score * (h - 16);
  const line = points.map((p) => `${x(p.ts).toFixed(1)},${y(p.score).toFixed(1)}`).join(" ");
  const level = useMotionLevel();
  const [hover, setHover] = useState<number | null>(null);
  const hovered = hover === null ? null : points[hover];
  return (
    <div className="space-y-3">
      <div className="relative">
      <svg
        role="img"
        aria-label={`Room mood over the session, ${points.length} readings, from ${Math.round((points[0]?.score ?? 0.5) * 100)} to ${Math.round((points.at(-1)?.score ?? 0.5) * 100)} out of 100`}
        viewBox={`0 0 ${w} ${h}`}
        className="w-full text-violet"
      >
        <line x1="8" x2={w - 8} y1={y(0.5)} y2={y(0.5)} stroke="currentColor" strokeOpacity="0.3" strokeDasharray="4 4" />
        <polyline points={line} fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" pathLength={1} className={level === "full" ? "draw-slow" : ""} />
        {points.map((p, index) => (
          <circle
            key={p.ts}
            cx={x(p.ts)}
            cy={y(p.score)}
            r="3"
            fill="currentColor"
            className={level === "full" ? "dot-drop" : ""}
            style={level === "full" ? { animationDelay: `${(((p.ts - first) / span) * 0.9).toFixed(2)}s` } : undefined}
            data-testid={`reading-${index}`}
          />
        ))}
        {points.map((p, index) => (
          <circle key={`hit-${p.ts}`} cx={x(p.ts)} cy={y(p.score)} r="10" fill="transparent" onMouseEnter={() => setHover(index)} onMouseLeave={() => setHover(null)} />
        ))}
      </svg>
      {hovered && (
        <m.div
          key={hover}
          aria-hidden="true"
          data-testid="reading-tooltip"
          className="pointer-events-none absolute z-10 whitespace-nowrap rounded-(--radius-control) border border-control bg-raised px-2 py-1 text-xs"
          style={{ left: `${(x(hovered.ts) / w) * 100}%`, top: `${(y(hovered.score) / h) * 100}%`, translateX: "-50%", translateY: "-135%" }}
          initial={level === "off" ? false : { opacity: 0, scale: level === "full" ? 0.85 : 1 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={level === "full" ? spring.snappy : { duration: 0.12 }}
        >
          {readingLabel(hovered, first)}
        </m.div>
      )}
      </div>
      <details>
        <summary className="cursor-pointer text-sm text-violet underline">Show the readings as a table</summary>
        <table className="mt-2 w-full text-sm">
          <caption className="sr-only">Room mood readings</caption>
          <thead>
            <tr className="text-left text-muted">
              <th scope="col" className="py-1">Minute</th>
              <th scope="col">Mood (0 to 100)</th>
              <th scope="col">Messages</th>
            </tr>
          </thead>
          <tbody>
            {points.map((p) => (
              <tr key={p.ts}>
                <td className="py-1 font-mono">{((p.ts - first) / 60000).toFixed(1)}</td>
                <td className="font-mono">{Math.round(p.score * 100)}</td>
                <td className="font-mono">{p.sampleSize}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}

function RunItBack({ loungeId }: { loungeId: string }) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  async function again() {
    setBusy(true);
    setProblem(null);
    try {
      const id = await runItBack(loungeId);
      showToast("Started a new lounge with the same settings", "success");
      navigate(`/lounge/${id}?new=1`);
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : "Couldn't start it again. Try again.");
      setBusy(false);
    }
  }
  return (
    <div className="flex flex-wrap items-center gap-3">
      <button type="button" className={buttonPrimary} disabled={busy} onClick={() => void again()}>
        {busy ? "Starting..." : "Run it back"}
      </button>
      <p className="text-sm text-muted">Start a new lounge with this one&apos;s first track and settings.</p>
      {problem && <p role="alert" className="text-sm text-coral">{problem}</p>}
    </div>
  );
}

export default function AnalyticsPage() {
  const { id = "" } = useParams();
  const [state, setState] = useState<State>({ kind: "loading" });

  const load = useCallback(
    async (signal?: AbortSignal) => {
      setState({ kind: "loading" });
      try {
        setState({ kind: "ready", data: await fetchAnalytics(id, signal) });
      } catch (error) {
        if (signal?.aborted) return;
        setState({
          kind: "error",
          message:
            error instanceof ApiError && (error.code === "FORBIDDEN" || error.code === "NOT_FOUND")
              ? "You can only see the summary of a lounge you were in."
              : "Couldn't load the summary. Try again.",
        });
      }
    },
    [id],
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  return (
    <main className="mx-auto max-w-3xl space-y-6 px-5 py-10">
      <Link to="/" className="text-sm text-violet underline">← Dashboard</Link>
      <h1 className="font-display text-3xl font-semibold tracking-tight">
        <SplitText text="Session summary" />
      </h1>
      {state.kind === "loading" && (
        <div role="status" aria-label="Loading the summary" className="space-y-6">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {Array.from({ length: 6 }, (_, index) => (
              <Skeleton key={index} className="h-[4.75rem] rounded-(--radius-control)" />
            ))}
          </div>
          <Skeleton className="h-52 rounded-(--radius-panel)" />
        </div>
      )}
      {state.kind === "error" && (
        <div role="alert" className="space-y-3 rounded-(--radius-panel) bg-surface p-5">
          <LogoMark size={40} idle={false} skip />
          <p>{state.message}</p>
          <button type="button" className={buttonSecondary} onClick={() => void load()}>Try again</button>
        </div>
      )}
      {state.kind === "ready" && (
        <>
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <Figure label="Duration" value={state.data.durationSeconds} index={0} format={(n) => formatDuration(Math.round(n))} />
            <Figure label="Peak listeners" value={state.data.peakConcurrent} index={1} />
            <Figure label="Tracks played" value={state.data.tracksPlayed} index={2} {...((state.data.tracks?.length ?? 0) > 0 ? { href: "#played-heading" } : {})} />
            <Figure label="Battles held" value={state.data.battlesHeld} index={3} />
            <Figure label="Questions for the DJ" value={state.data.aiQuestions} index={4} />
            <Figure label="Average mood" value={state.data.avgSentiment === null ? null : state.data.avgSentiment * 100} index={5} format={(n) => `${Math.round(n)} / 100`} />
          </dl>
          {(state.data.tracks?.length ?? 0) > 0 && (
            <Panel labelledBy="played-heading" className="space-y-3">
              <h2 id="played-heading" className="text-sm font-medium text-muted">Tracks played, in order</h2>
              <ol className="space-y-2">
                {state.data.tracks?.map((track, index) => (
                  <TrackCard key={`${index}-${track.trackId}`} track={track} startLounge={false}>
                    <p className="text-xs text-muted">Played {index + 1} of {state.data.tracks?.length}</p>
                  </TrackCard>
                ))}
              </ol>
            </Panel>
          )}
          <RunItBack loungeId={state.data.loungeId} />
          <Panel labelledBy="timeline-heading" className="space-y-3">
            <h2 id="timeline-heading" className="text-sm font-medium text-muted">Room mood over time</h2>
            <Timeline points={state.data.sentimentTimeline} />
          </Panel>
        </>
      )}
    </main>
  );
}
