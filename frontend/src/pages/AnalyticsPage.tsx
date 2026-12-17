import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";

import { fetchAnalytics } from "../api/endpoints";
import { ApiError } from "../api/http";
import type { LoungeAnalytics } from "../api/types";
import { buttonSecondary } from "../components/Field";
import { Skeleton } from "../motion/Skeleton";

type State = { kind: "loading" } | { kind: "ready"; data: LoungeAnalytics } | { kind: "error"; message: string };

export function formatDuration(totalSeconds: number): string {
  const h = Math.floor(totalSeconds / 3600);
  const m = Math.floor((totalSeconds % 3600) / 60);
  const s = totalSeconds % 60;
  if (h > 0) return `${h} h ${m} min`;
  if (m > 0) return `${m} min ${s} s`;
  return `${s} s`;
}

function Figure({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-(--radius-control) bg-raised p-4">
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="font-display text-2xl font-semibold">{value}</dd>
    </div>
  );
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
  return (
    <div className="space-y-3">
      <svg
        role="img"
        aria-label={`Room mood over the session, ${points.length} readings, from ${Math.round((points[0]?.score ?? 0.5) * 100)} to ${Math.round((points.at(-1)?.score ?? 0.5) * 100)} out of 100`}
        viewBox={`0 0 ${w} ${h}`}
        className="w-full text-violet"
      >
        <line x1="8" x2={w - 8} y1={y(0.5)} y2={y(0.5)} stroke="currentColor" strokeOpacity="0.3" strokeDasharray="4 4" />
        <polyline points={line} fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />
        {points.map((p) => (
          <circle key={p.ts} cx={x(p.ts)} cy={y(p.score)} r="3" fill="currentColor" />
        ))}
      </svg>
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
      <h1 className="font-display text-3xl font-semibold tracking-tight">Session summary</h1>
      {state.kind === "loading" && <Skeleton className="h-40 rounded-(--radius-panel)" role="status" aria-label="Loading the summary" />}
      {state.kind === "error" && (
        <div role="alert" className="space-y-3 rounded-(--radius-panel) bg-surface p-5">
          <p>{state.message}</p>
          <button type="button" className={buttonSecondary} onClick={() => void load()}>Try again</button>
        </div>
      )}
      {state.kind === "ready" && (
        <>
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <Figure label="Duration" value={formatDuration(state.data.durationSeconds)} />
            <Figure label="Peak listeners" value={String(state.data.peakConcurrent)} />
            <Figure label="Tracks played" value={String(state.data.tracksPlayed)} />
            <Figure label="Battles held" value={String(state.data.battlesHeld)} />
            <Figure label="Questions for the DJ" value={String(state.data.aiQuestions)} />
            <Figure label="Average mood" value={state.data.avgSentiment === null ? "No data" : `${Math.round(state.data.avgSentiment * 100)} / 100`} />
          </dl>
          <section aria-labelledby="timeline-heading" className="space-y-3 rounded-(--radius-panel) bg-surface p-5">
            <h2 id="timeline-heading" className="text-sm font-medium text-muted">Room mood over time</h2>
            <Timeline points={state.data.sentimentTimeline} />
          </section>
        </>
      )}
    </main>
  );
}
