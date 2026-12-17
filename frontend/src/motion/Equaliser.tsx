export function Equaliser({
  moving,
  bars = 4,
  bpm,
  className = "h-5",
  barClassName = "bg-cyan",
}: {
  moving: boolean;
  bars?: number;
  bpm?: number;
  className?: string;
  barClassName?: string;
}) {
  const period = bpm && bpm > 0 ? Math.min(Math.max(120 / bpm, 0.4), 1.6) : 0.9;
  return (
    <span aria-hidden="true" className={`eq flex items-end gap-0.5 ${className}`} data-moving={moving ? "true" : "false"}>
      {Array.from({ length: bars }, (_, i) => (
        <span
          key={i}
          className={`eq-bar w-1 rounded-sm ${barClassName}`}
          style={{ animationDelay: `${i * 0.12}s`, animationDuration: `${period + (i % 3) * 0.11}s` }}
        />
      ))}
    </span>
  );
}
