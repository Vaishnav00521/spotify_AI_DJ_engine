import { useEffect } from "react";

import type { Track } from "../../api/types";
import { useLikes } from "../../state/likes";
import { usePreview } from "../../state/preview";
import { useStartLounge } from "../../state/startLounge";
import { buttonSecondary } from "../Field";

type Playable = Pick<Track, "trackId" | "title" | "audioAssetUrl">;

const small =
  "inline-flex min-h-11 min-w-11 items-center justify-center gap-1.5 rounded-(--radius-control) border border-control px-3 text-sm font-medium transition-[transform,background-color] duration-120 ease-out hover:bg-surface active:scale-[0.97]";

export function PlayButton({ track }: { track: Playable }) {
  const current = usePreview((s) => s.current);
  const toggle = usePreview((s) => s.toggle);
  const url = track.audioAssetUrl;
  if (!url) return null;
  const playing = current?.trackId === track.trackId;
  return (
    <button
      type="button"
      aria-pressed={playing}
      aria-label={`${playing ? "Stop" : "Play"} ${track.title}`}
      onClick={() => toggle({ trackId: track.trackId, title: track.title, audioAssetUrl: url })}
      className={`${small} ${playing ? "border-cyan text-cyan" : ""}`}
    >
      <span aria-hidden="true">{playing ? "■" : "▶"}</span>
      <span className="hidden sm:inline">{playing ? "Stop" : "Play"}</span>
    </button>
  );
}

export function LikeButton({ track }: { track: Pick<Track, "trackId" | "title"> }) {
  const liked = useLikes((s) => s.liked[track.trackId] === true);
  const load = useLikes((s) => s.load);
  const toggle = useLikes((s) => s.toggle);
  useEffect(() => {
    void load();
  }, [load]);
  return (
    <button
      type="button"
      aria-pressed={liked}
      aria-label={liked ? `Remove ${track.title} from your likes` : `Like ${track.title}`}
      onClick={() => void toggle(track.trackId, track.title)}
      className={`${small} ${liked ? "border-violet bg-violet text-bg hover:bg-violet" : ""}`}
    >
      <span aria-hidden="true">{liked ? "♥" : "♡"}</span>
      <span className="hidden sm:inline">{liked ? "Liked" : "Like"}</span>
    </button>
  );
}

export function StartLoungeButton({ track, label = "Start a lounge" }: { track: Pick<Track, "trackId" | "title">; label?: string }) {
  const open = useStartLounge((s) => s.open);
  return (
    <button type="button" aria-label={`${label} with ${track.title}`} onClick={() => open(track.trackId)} className={buttonSecondary}>
      {label}
    </button>
  );
}
