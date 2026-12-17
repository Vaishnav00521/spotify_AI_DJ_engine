const RADIUS = 9;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

export function ringFraction(remainingSeconds: number, totalSeconds: number): number {
  if (totalSeconds <= 0) return 0;
  return Math.min(Math.max(remainingSeconds / totalSeconds, 0), 1);
}

export function CountdownRing({ remaining, total, urgent }: { remaining: number; total: number; urgent: boolean }) {
  const fraction = ringFraction(remaining, total);
  return (
    <svg aria-hidden="true" data-testid="countdown-ring" viewBox="0 0 24 24" className={`h-6 w-6 -rotate-90 ${urgent ? "text-amber timer-urgent rounded-full" : "text-cyan"}`}>
      <circle cx="12" cy="12" r={RADIUS} fill="none" stroke="var(--color-raised)" strokeWidth="3" />
      <circle
        cx="12"
        cy="12"
        r={RADIUS}
        fill="none"
        stroke="currentColor"
        strokeWidth="3"
        strokeLinecap="round"
        strokeDasharray={CIRCUMFERENCE}
        strokeDashoffset={CIRCUMFERENCE * (1 - fraction)}
        style={{ transition: "stroke-dashoffset 0.5s linear" }}
      />
    </svg>
  );
}
