import type { ReactNode } from "react";
import { Link } from "react-router";

import { useRise } from "../../motion/rise";

import type { Track } from "../../api/types";
import { MiniCover } from "./MiniCover";
import { LikeButton, PlayButton, StartLoungeButton } from "./TrackActions";

export function trackMeta(track: Pick<Track, "acoustic">): string {
  return `${track.acoustic.bpm} BPM · ${track.acoustic.camelotKey} · energy ${track.acoustic.energy}`;
}

interface TrackCardProps {
  track: Track;
  children?: ReactNode;
  className?: string;
  style?: React.CSSProperties;
  startLounge?: boolean;
  index?: number;
}

export function TrackCard({ track, children, className = "", style, startLounge = true, index }: TrackCardProps) {
  const rise = useRise();
  const entrance = index === undefined ? {} : rise(Math.min(index, 8));
  return (
    <li
      className={`card-lift relative flex flex-wrap items-center gap-3 rounded-(--radius-control) bg-raised p-3 ${entrance.className ?? ""} ${className}`}
      {...(style || entrance.style ? { style: { ...entrance.style, ...style } } : {})}
    >
      <MiniCover acoustic={track.acoustic} trackId={track.trackId} coverUrl={track.coverAssetUrl} />
      <div className="min-w-0 grow basis-48">
        <p className="truncate font-medium">
          <Link to={`/tracks/${encodeURIComponent(track.trackId)}`} className="after:absolute after:inset-0 after:content-['']">
            {track.title}
          </Link>
        </p>
        <p className="truncate text-sm text-muted">{track.artist}</p>
        <p className="truncate font-mono text-xs text-muted">{trackMeta(track)}</p>
        {children}
      </div>
      <div className="relative z-10 flex flex-wrap items-center gap-2">
        <PlayButton track={track} />
        <LikeButton track={track} />
        {startLounge && <StartLoungeButton track={track} label="Start lounge" />}
      </div>
    </li>
  );
}
