import { palette } from "./tokens";

const BARS = [
  { x: 10, h: 24, fill: palette.violet },
  { x: 23, h: 40, fill: palette.cyan },
  { x: 36, h: 32, fill: palette.violet },
  { x: 49, h: 20, fill: palette.amber },
] as const;

export function LogoMark({
  size = 32,
  entrance = false,
  bounceKey = 0,
  idle = true,
  skip = false,
  label,
}: {
  size?: number;
  entrance?: boolean;
  bounceKey?: number;
  idle?: boolean;
  skip?: boolean;
  label?: string;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      className={`logo-mark ${skip ? "logo-skip" : ""}`}
    >
      <rect width="64" height="64" rx="14" fill={palette.surface} />
      <g key={bounceKey} className={bounceKey > 0 ? "logo-bounce" : undefined}>
        {BARS.map((bar, i) => (
          <g
            key={bar.x}
            className={`logo-bar ${entrance ? "logo-draw" : ""}`}
            style={{ animationDelay: `${i * 90}ms` }}
          >
            <rect
              x={bar.x}
              y={54 - bar.h}
              width={9}
              height={bar.h}
              rx={4.5}
              fill={bar.fill}
              className={`logo-bar ${idle ? "logo-idle" : ""}`}
              style={{ animationDelay: `${i * 140}ms` }}
            />
          </g>
        ))}
      </g>
    </svg>
  );
}
