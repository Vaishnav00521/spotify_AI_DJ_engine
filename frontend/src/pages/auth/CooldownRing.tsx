import { useEffect, useState } from "react";

export function useCooldown(): { seconds: number; total: number; start: (seconds: number) => void } {
  const [state, setState] = useState({ seconds: 0, total: 0 });
  useEffect(() => {
    if (state.seconds <= 0) return;
    const timer = setTimeout(() => setState((s) => ({ ...s, seconds: s.seconds - 1 })), 1000);
    return () => clearTimeout(timer);
  }, [state.seconds]);
  return {
    seconds: state.seconds,
    total: state.total,
    start: (seconds) => setState({ seconds: Math.max(0, Math.round(seconds)), total: Math.max(1, Math.round(seconds)) }),
  };
}

export function CooldownRing({ seconds, total }: { seconds: number; total: number }) {
  const radius = 8;
  const circumference = 2 * Math.PI * radius;
  const left = Math.min(Math.max(seconds / total, 0), 1);
  return (
    <span className="inline-flex items-center gap-2 font-mono text-xs">
      <svg aria-hidden="true" width="20" height="20" viewBox="0 0 20 20" className="-rotate-90">
        <circle cx="10" cy="10" r={radius} fill="none" stroke="currentColor" strokeOpacity="0.25" strokeWidth="2" />
        <circle
          cx="10"
          cy="10"
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - left)}
          style={{ transition: "stroke-dashoffset 1s linear" }}
        />
      </svg>
      <span aria-hidden="true">{seconds}s</span>
      <span className="sr-only">Available again in {seconds} seconds</span>
    </span>
  );
}
