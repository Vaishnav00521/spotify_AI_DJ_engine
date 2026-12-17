import { useRoomActions } from "../useRoomClient";
import { useRoom } from "../store";
import { expectedPosition, formatClock, inOutro } from "../sync";
import { useNow } from "../useNow";
import { useSyncedAudio } from "../useSyncedAudio";
import { buttonPrimary } from "../../components/Field";

function Equaliser({ moving }: { moving: boolean }) {
  return (
    <span aria-hidden="true" className="flex h-5 items-end gap-0.5">
      {[0, 1, 2, 3].map((i) => (
        <span
          key={i}
          className={`w-1 rounded-sm bg-cyan ${moving ? "animate-pulse" : ""}`}
          style={{ height: moving ? `${40 + ((i * 37) % 60)}%` : "25%", animationDelay: `${i * 120}ms` }}
        />
      ))}
    </span>
  );
}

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

  if (!nowPlaying || !track) {
    return (
      <section aria-labelledby="np-heading" className="space-y-3 rounded-(--radius-panel) bg-surface p-5">
        <h2 id="np-heading" className="text-sm font-medium text-muted">Now playing</h2>
        <p>{status === "ended" ? "This lounge has ended." : "Nothing is playing yet."}</p>
        {canStart && status !== "ended" ? (
          <button type="button" className={buttonPrimary} onClick={onStart} disabled={starting}>
            {starting ? "Starting..." : "Start the lounge"}
          </button>
        ) : (
          status !== "ended" && <p className="text-sm text-muted">The host will start the music.</p>
        )}
      </section>
    );
  }

  const position = expectedPosition(nowPlaying, now, offset);
  const outro = inOutro(nowPlaying, position);
  const waiting = nowPlaying.phase === "awaiting_selection";
  const pct = Math.min(100, (position / nowPlaying.durationSeconds) * 100);
  const a = track.acoustic;

  return (
    <section aria-labelledby="np-heading" className="space-y-4 rounded-(--radius-panel) bg-surface p-5">
      <div className="flex items-center justify-between">
        <h2 id="np-heading" className="text-sm font-medium text-muted">Now playing</h2>
        <Equaliser moving={audio.enabled && !audio.blocked && !waiting} />
      </div>
      <div>
        <p className="font-display text-2xl font-semibold leading-tight">{track.title}</p>
        <p className="text-muted">{track.artist}</p>
      </div>
      <ul className="flex flex-wrap gap-2 font-mono text-xs" aria-label="Track details">
        <li className="rounded bg-raised px-2 py-1">{a.bpm} BPM</li>
        <li className="rounded bg-raised px-2 py-1">Key {a.camelotKey}</li>
        <li className="rounded bg-raised px-2 py-1">Energy {a.energy.toFixed(2)}</li>
      </ul>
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
          <div className={`h-full ${outro ? "bg-amber" : "bg-violet"}`} style={{ width: `${pct}%` }} />
        </div>
        <div className="mt-1 flex justify-between font-mono text-xs text-muted">
          <span>{formatClock(position)}</span>
          <span className={outro ? "text-amber" : ""}>
            {waiting ? "Waiting for a pick" : outro ? "Mixing out" : formatClock(nowPlaying.durationSeconds)}
          </span>
        </div>
      </div>
      <button
        type="button"
        aria-pressed={liked}
        disabled={connection !== "live" || !actions}
        onClick={() => actions && void actions.like(nowPlaying.trackId, !liked).catch(() => undefined)}
        className={`min-h-11 rounded-(--radius-control) border px-4 text-sm font-medium disabled:opacity-60 ${liked ? "border-violet bg-violet text-bg" : "border-control hover:bg-raised"}`}
      >
        <span aria-hidden="true">{liked ? "♥ " : "♡ "}</span>
        {liked ? "Liked" : "Like this track"}
      </button>
      <audio ref={audio.ref} preload="auto" />
      {!audio.hasAudio ? (
        <p className="text-sm text-muted">This track has no audio file in this build.</p>
      ) : !audio.enabled || audio.blocked ? (
        <button type="button" className={buttonPrimary} onClick={audio.enable}>
          Join audio
        </button>
      ) : null}
    </section>
  );
}
