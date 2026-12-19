import { coverColors, coverSpec } from "../../room/ui/cover";
import type { Acoustic } from "../../api/types";
import { useCover } from "./coverImage";

interface TrackCoverProps {
  trackId?: string | undefined;
  coverUrl?: string | null | undefined;
  acoustic: Acoustic;
  size?: number;
  className?: string;
}

export function TrackCover({ trackId, coverUrl, acoustic, size = 48, className = "" }: TrackCoverProps) {
  const { from, to } = coverColors(coverSpec(acoustic));
  const photo = useCover(trackId, coverUrl);
  return (
    <span
      aria-hidden="true"
      data-testid="mini-cover"
      data-photo={photo ? "true" : "false"}
      className={`relative grid shrink-0 place-items-center overflow-hidden rounded-(--radius-control) ${className}`}
      style={{ width: size, height: size, background: `linear-gradient(135deg, ${from}, ${to})` }}
    >
      {photo ? (
        <img src={photo} alt="" width={size} height={size} loading="lazy" decoding="async" className="cover-photo absolute inset-0 h-full w-full object-cover" />
      ) : (
        <span className="block rounded-full bg-bg/70" style={{ width: size * 0.28, height: size * 0.28 }} />
      )}
    </span>
  );
}
