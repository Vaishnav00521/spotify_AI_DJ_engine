import { coverColors, coverSpec } from "../../room/ui/cover";
import type { Acoustic } from "../../api/types";

export function MiniCover({ acoustic, size = 48 }: { acoustic: Acoustic; size?: number }) {
  const { from, to } = coverColors(coverSpec(acoustic));
  return (
    <span
      aria-hidden="true"
      data-testid="mini-cover"
      className="grid shrink-0 place-items-center rounded-(--radius-control)"
      style={{ width: size, height: size, background: `linear-gradient(135deg, ${from}, ${to})` }}
    >
      <span className="block rounded-full bg-bg/70" style={{ width: size * 0.28, height: size * 0.28 }} />
    </span>
  );
}
