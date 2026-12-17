import { useState } from "react";

import { useRoom } from "../store";
import { useRoomActions } from "../useRoomClient";
import { describeError } from "./errors";
import { roomMood, trendText } from "./mood";

function Sparkline({ scores }: { scores: number[] }) {
  if (scores.length < 2) return null;
  const w = 160;
  const h = 36;
  const points = scores
    .map((s, i) => `${((i / (scores.length - 1)) * w).toFixed(1)},${(h - 2 - s * (h - 4)).toFixed(1)}`)
    .join(" ");
  const first = Math.round((scores[0] ?? 0.5) * 100);
  const last = Math.round((scores.at(-1) ?? 0.5) * 100);
  return (
    <svg
      role="img"
      aria-label={`Mood over the last ${scores.length} updates: from ${first} to ${last} out of 100`}
      viewBox={`0 0 ${w} ${h}`}
      className="h-9 w-40 text-violet"
    >
      <line x1="0" x2={w} y1={h / 2} y2={h / 2} stroke="currentColor" strokeOpacity="0.25" strokeDasharray="3 3" />
      <polyline points={points} fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />
    </svg>
  );
}

export function MoodPanel() {
  const sentiment = useRoom((s) => s.sentiment);
  const history = useRoom((s) => s.moodHistory);
  const mine = useRoom((s) => s.myEnergyVote);
  const connection = useRoom((s) => s.connection);
  const actions = useRoomActions();
  const [problem, setProblem] = useState<string | null>(null);
  const mood = roomMood(sentiment.rollingScore);
  const percent = Math.round(sentiment.rollingScore * 100);
  const offline = connection !== "live" || !actions;

  async function vote(direction: "up" | "down") {
    if (!actions) return;
    setProblem(null);
    try {
      await actions.energy(direction);
    } catch (error) {
      setProblem(describeError(error, "Your vote didn't go through."));
    }
  }

  return (
    <section aria-labelledby="mood-heading" className="space-y-3 rounded-(--radius-panel) bg-surface p-5">
      <h2 id="mood-heading" className="text-sm font-medium text-muted">Room mood</h2>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className={`font-display text-xl font-semibold ${mood.tone}`}>
          <span aria-hidden="true">{mood.shape} </span>
          {mood.label}
        </p>
        <Sparkline scores={history.map((p) => p.score)} />
      </div>
      <div
        role="meter"
        aria-label="Room mood"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
        aria-valuetext={`${mood.label}, ${percent} out of 100`}
        className="h-2 rounded-full bg-raised"
      >
        <div className="h-full rounded-full bg-violet" style={{ width: `${percent}%` }} />
      </div>
      <p className="text-sm">{trendText(sentiment.trend)}</p>
      <p className="text-xs text-muted">
        {sentiment.sampleSize === 0
          ? "Not enough chat yet to read the mood."
          : `Based on ${sentiment.sampleSize} ${sentiment.sampleSize === 1 ? "message" : "messages"} in the last minute.`}
      </p>
      <div className="flex flex-wrap gap-2" role="group" aria-label="Your energy vote">
        <button
          type="button"
          aria-pressed={mine === "up"}
          disabled={offline}
          onClick={() => void vote("up")}
          className={`min-h-11 rounded-(--radius-control) border px-4 text-sm font-medium disabled:opacity-60 ${mine === "up" ? "border-violet bg-violet text-bg" : "border-control hover:bg-raised"}`}
        >
          <span aria-hidden="true">▲ </span>More energy
        </button>
        <button
          type="button"
          aria-pressed={mine === "down"}
          disabled={offline}
          onClick={() => void vote("down")}
          className={`min-h-11 rounded-(--radius-control) border px-4 text-sm font-medium disabled:opacity-60 ${mine === "down" ? "border-violet bg-violet text-bg" : "border-control hover:bg-raised"}`}
        >
          <span aria-hidden="true">▼ </span>Less energy
        </button>
      </div>
      {problem && <p role="alert" className="text-sm text-coral">{problem}</p>}
    </section>
  );
}
