import { useRef } from "react";

import { useRoomActions } from "../useRoomClient";
import { useRoom } from "../store";
import { expectedPosition, formatClock, inOutro } from "../sync";
import { useNow } from "../useNow";
import { useSyncedAudio } from "../useSyncedAudio";
import { buttonPrimary } from "../../components/Field";
import { LibraryLink, NewTabLink, TrackLink } from "../../components/NewTabLink";
import { aroundBpm, aroundEnergy } from "../../pages/library";
import { Equaliser } from "../../motion/Equaliser";
import { useBeatVar, useChanged } from "../../motion/hooks";
import { useMotionLevel } from "../../motion/level";
import { Ticker } from "../../motion/Ticker";
import { AmbientCover } from "../../components/tracks/AmbientCover";
import { CoverArt } from "./CoverArt";
import { HeartBurst } from "./HeartBurst";
import { Panel } from "../../motion/Panel";

export function NowPlayingPanel({ canStart, onStart, starting }: { canStart: boolean; onStart: () => void; starting: boolean }) {
  const nowPlaying = useRoom((s) => s.nowPlaying);
  const track = useRoom((s) => (s.nowPlaying ? s.tracks[s.nowPlaying.trackId] : undefined));
  const offset = useRoom((s) => s.clockOffsetMs);
  const status = useRoom((s) => s.status);
  const now = useNow();
  const audio = useSyncedAudio();
  const liked = useRoom((s) => (s.nowPlaying ? s.myLikes.includes(s.nowPlaying.trackId) : false));
  const connection = useRoom((s) => s.connection);
  const actions = useRoomActions();
  const level = useMotionLevel();
  const progress = useRef<HTMLDivElement>(null);
  useBeatVar(progress);
  const liking = useChanged(liked, 800) && liked;

  if (!nowPlaying || !track) {
    return (
      <Panel labelledBy="np-heading" className="space-y-3">
        <h2 id="np-heading" className="text-sm font-medium text-muted">Now playing</h2>
        <p>{status === "ended" ? "This lounge has ended." : "Nothing is playing yet."}</p>
        {canStart && status !== "ended" ? (
          <button type="button" className={buttonPrimary} onClick={onStart} disabled={starting}>
            {starting ? "Starting..." : "Start the lounge"}
          </button>
        ) : (
          status !== "ended" && <p className="text-sm text-muted">The host will start the music.</p>
        )}
      </Panel>
    );
  }

  const position = expectedPosition(nowPlaying, now, offset);
  const outro = inOutro(nowPlaying, position);
  const waiting = nowPlaying.phase === "awaiting_selection";
  const pct = Math.min(100, (position / nowPlaying.durationSeconds) * 100);
  const a = track.acoustic;

  return (
    <Panel labelledBy="np-heading" className="relative isolate space-y-4 overflow-hidden" translucent>
      <AmbientCover trackId={nowPlaying.trackId} coverUrl={track.coverUrl} />
      <div className="flex items-center justify-between">
        <h2 id="np-heading" className="text-sm font-medium text-muted">Now playing</h2>
        <Equaliser moving={audio.enabled && !audio.blocked && !waiting} bpm={track.acoustic.bpm} />
      </div>
      <div className="flex items-center gap-5">
        <NewTabLink href={`/tracks/${encodeURIComponent(nowPlaying.trackId)}`} label={`${track.title}, track page`} className="shrink-0 no-underline">
          <CoverArt track={a} trackId={nowPlaying.trackId} coverUrl={track.coverUrl} playing={audio.enabled && !audio.blocked && !waiting} />
        </NewTabLink>
        <div className="min-w-0 space-y-3">
          <div>
            <p key={nowPlaying.trackId} className={`font-display text-2xl font-semibold leading-tight ${level === "full" ? "rise-in" : ""}`}>
              <TrackLink trackId={nowPlaying.trackId} title={track.title} className="no-underline" />
            </p>
            <p key={`${nowPlaying.trackId}-artist`} className={`text-muted ${level === "full" ? "rise-in" : ""}`} style={level === "full" ? { animationDelay: "0.06s" } : undefined}>
              <LibraryLink query={{ q: track.artist }} label={`More by ${track.artist}`}>{track.artist}</LibraryLink>
            </p>
          </div>
          <ul className="flex flex-wrap gap-2 font-mono text-xs" aria-label="Track details">
            <li className="rounded bg-raised px-2 py-1">
              <LibraryLink query={aroundBpm(a.bpm)} label={`${a.bpm} BPM, find tracks around this tempo`} className="no-underline">
                <Ticker value={a.bpm} from={Math.max(a.bpm - 24, 0)} /> BPM
              </LibraryLink>
            </li>
            <li className="rounded bg-raised px-2 py-1">
              <LibraryLink query={{ keys: [a.camelotKey] }} label={`Key ${a.camelotKey}, find tracks in this key`} className="no-underline">
                Key {a.camelotKey}
              </LibraryLink>
            </li>
            <li className="rounded bg-raised px-2 py-1">
              <LibraryLink query={aroundEnergy(a.energy)} label={`Energy ${a.energy.toFixed(2)}, find tracks with similar energy`} className="no-underline">
                Energy <Ticker value={a.energy} digits={2} />
              </LibraryLink>
            </li>
          </ul>
        </div>
      </div>
      <div>
        <div
          role="progressbar"
          aria-label="Track progress"
          aria-valuemin={0}
          aria-valuemax={nowPlaying.durationSeconds}
          aria-valuenow={Math.round(position)}
          aria-valuetext={`${formatClock(position)} of ${formatClock(nowPlaying.durationSeconds)}`}
          className="h-2 overflow-hidden rounded-full bg-raised"
        >
          <div ref={progress} className="h-full">
            <div className={`h-full rounded-full ${outro ? "bg-amber" : "bg-violet"} ${level === "full" ? "beat-glow" : ""}`} style={{ width: `${pct}%` }} />
          </div>
        </div>
        <div className="mt-1 flex justify-between font-mono text-xs text-muted">
          <span>{formatClock(position)}</span>
          <span key={outro ? "outro" : waiting ? "wait" : "len"} className={`${outro ? "text-amber" : ""} ${outro && level === "full" ? "slide-in" : ""}`}>
            {waiting ? "Waiting for a pick" : outro ? "Mixing out" : formatClock(nowPlaying.durationSeconds)}
          </span>
        </div>
      </div>
      <button
        type="button"
        aria-pressed={liked}
        disabled={connection !== "live" || !actions}
        onClick={() => actions && void actions.like(nowPlaying.trackId, !liked).catch(() => undefined)}
        className={`relative min-h-11 rounded-(--radius-control) border px-4 text-sm font-medium transition-transform active:scale-95 disabled:opacity-60 ${liked ? "border-violet bg-violet text-bg" : "border-control hover:bg-raised"}`}
      >
        <span aria-hidden="true">{liked ? "♥ " : "♡ "}</span>
        {liked ? "Liked" : "Like this track"}
        <HeartBurst trigger={liking} />
      </button>
      <audio ref={audio.ref} preload="auto" />
      {!audio.hasAudio ? (
        <p className="text-sm text-muted">This track has no audio file in this build.</p>
      ) : !audio.enabled || audio.blocked ? (
        <button type="button" className={`${buttonPrimary} attention-pulse`} onClick={audio.enable}>
          Join audio
        </button>
      ) : null}
    </Panel>
  );
}
