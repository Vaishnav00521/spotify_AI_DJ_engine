import { m, useReducedMotion } from "motion/react";
import { useEffect, useState } from "react";

import { listTracks } from "../../api/endpoints";
import type { Track } from "../../api/types";
import { buttonSecondary } from "../../components/Field";
import { LibraryLink, TrackLink } from "../../components/NewTabLink";
import { useChanged, useNewKeys, useOvertakers } from "../../motion/hooks";
import { useMotionLevel } from "../../motion/level";
import { EmptyQueue } from "../../motion/EmptyQueue";
import { Presence } from "../../motion/Presence";
import { Roll } from "../../motion/Roll";
import { RoomError } from "../client";
import { useRoom } from "../store";
import { useRoomActions } from "../useRoomClient";
import { Panel } from "../../motion/Panel";
import { MiniCover } from "../../components/tracks/MiniCover";

interface Props {
  canManage: boolean;
}

const ERROR_TEXT: Record<string, string> = {
  ROOM_FROZEN: "The host is away, so queue changes are paused.",
  ALREADY_QUEUED: "That track is already in the queue.",
  NOT_CONNECTED: "You're offline. Reconnecting...",
  RATE_LIMITED: "Slow down a little.",
  FORBIDDEN: "You don't have permission for that.",
};

function describe(error: unknown, fallback: string): string {
  return error instanceof RoomError ? (ERROR_TEXT[error.code] ?? error.message) : fallback;
}

function TrackPicker({ onAdd, disabled }: { onAdd: (trackId: string) => Promise<void>; disabled: boolean }) {
  const [tracks, setTracks] = useState<Track[] | null>(null);
  const [choice, setChoice] = useState("");
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    listTracks(100, controller.signal).then(
      (page) => setTracks(page.items),
      () => !controller.signal.aborted && setFailed(true),
    );
    return () => controller.abort();
  }, []);

  return (
    <form
      className="flex flex-wrap items-end gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (choice) void onAdd(choice).then(() => setChoice(""));
      }}
    >
      <label className="grow text-sm">
        <span className="mb-1 block font-medium">Add a track</span>
        <select
          className="min-h-11 w-full rounded-(--radius-control) border border-control bg-bg px-3"
          value={choice}
          onChange={(e) => setChoice(e.target.value)}
          disabled={!tracks || disabled}
        >
          <option value="">{failed ? "Couldn't load tracks" : tracks ? "Choose a track" : "Loading tracks..."}</option>
          {tracks?.map((t) => (
            <option key={t.trackId} value={t.trackId}>
              {t.title} - {t.artist} ({t.acoustic.bpm} BPM, {t.acoustic.camelotKey})
            </option>
          ))}
        </select>
      </label>
      <button type="submit" className={buttonSecondary} disabled={!choice || disabled}>
        Add
      </button>
    </form>
  );
}

function FitChip({ compatible, reasonId }: { compatible: boolean; reasonId: string }) {
  const pulse = useChanged(compatible);
  return (
    <span
      tabIndex={0}
      aria-describedby={reasonId}
      className={`${compatible ? "text-cyan" : "text-amber"} ${pulse ? "chip-pulse" : ""}`}
    >
      {compatible ? "Fits" : "Clash"}
    </span>
  );
}

export function QueuePanel({ canManage }: Props) {
  const queue = useRoom((s) => s.queue);
  const tracks = useRoom((s) => s.tracks);
  const myVotes = useRoom((s) => s.myVotes);
  const connection = useRoom((s) => s.connection);
  const hostState = useRoom((s) => s.host.state);
  const actions = useRoomActions();
  const reduce = useReducedMotion();
  const level = useMotionLevel();
  const ids = queue.map((item) => item.entryId);
  const loaded = useRoom((s) => s.loaded);
  const fresh = useNewKeys(ids, 1100, loaded);
  const overtaking = useOvertakers(ids);
  const [problem, setProblem] = useState<string | null>(null);
  const offline = connection !== "live";
  const paused = hostState === "host_disconnected" || hostState === "frozen";

  async function run(work: () => Promise<unknown>, fallback: string) {
    setProblem(null);
    try {
      await work();
    } catch (error) {
      setProblem(describe(error, fallback));
    }
  }

  return (
    <Panel labelledBy="queue-heading" className="space-y-4" delay={0.06}>
      <h2 id="queue-heading" className="text-sm font-medium text-muted">Next up</h2>
      {queue.length === 0 ? (
        <div className="flex items-center gap-4">
          <EmptyQueue />
          <p>The queue is empty. {canManage ? "Add a track below." : "Ask a Co-DJ to add one."}</p>
        </div>
      ) : (
        <ol className="space-y-2">
          <Presence>
          {queue.map((item, index) => {
            const track = tracks[item.trackId];
            const voted = myVotes.includes(item.entryId);
            const title = track?.title ?? item.trackId;
            const reasonId = `fit-${item.entryId}`;
            return (
              <m.li
                key={item.entryId}
                layout={reduce ? false : "position"}
                exit={level === "full" ? { opacity: 0, scale: 0.96 } : undefined}
                transition={{ duration: 0.28 }}
                className={`relative flex flex-wrap items-center gap-3 rounded-(--radius-control) bg-raised p-3 ${fresh.has(item.entryId) && level === "full" ? "slide-in row-sweep" : ""} ${overtaking.has(item.entryId) && level !== "off" ? "row-trail" : ""}`}
              >
                <span className="w-5 text-center font-mono text-sm text-muted" aria-hidden="true">{index + 1}</span>
                {track && <MiniCover acoustic={track.acoustic} trackId={item.trackId} coverUrl={track.coverUrl} size={44} />}
                <div className="min-w-0 grow">
                  <p className="truncate font-medium">
                    {track ? <TrackLink trackId={item.trackId} title={title} className="no-underline" /> : title}
                    {item.pinned && <span className={`ml-2 rounded bg-violet px-1.5 py-0.5 text-xs text-bg ${level === "full" ? "shimmer-badge" : ""}`}>Pinned</span>}
                  </p>
                  <p className="truncate text-sm text-muted">
                    {track && <LibraryLink query={{ q: track.artist }} label={`More by ${track.artist}`} className="no-underline">{track.artist}</LibraryLink>}
                    {track && ` · ${track.acoustic.bpm} BPM · ${track.acoustic.camelotKey}`}
                  </p>
                  <p className="text-xs">
                    <FitChip compatible={item.compatible} reasonId={reasonId} />
                    <span id={reasonId} className="sr-only">
                      {item.compatible
                        ? "Within the tempo range and a compatible key for the current track."
                        : "Too far in tempo or a clashing key for the current track."}
                    </span>
                  </p>
                </div>
                <button
                  type="button"
                  aria-pressed={voted}
                  aria-label={`${voted ? "Remove your vote for" : "Vote for"} ${title}`}
                  disabled={offline || !actions}
                  onClick={() => actions && void run(() => actions.vote(item.entryId), "Your vote didn't go through. Try again.")}
                  className={`min-h-11 min-w-11 rounded-(--radius-control) border px-3 text-sm font-medium transition-transform active:scale-90 disabled:opacity-60 ${
                    voted ? "border-violet bg-violet text-bg" : "border-control hover:bg-surface"
                  }`}
                >
                  <span aria-hidden="true">{voted ? "▲ " : "△ "}</span>
                  <span data-testid={`votes-${item.entryId}`}>
                    <Roll value={item.voteCount} />
                  </span>
                </button>
                {canManage && (
                  <div className="flex gap-2">
                    <button
                      type="button"
                      className={buttonSecondary}
                      disabled={offline || paused || item.pinned}
                      aria-label={`Play ${title} next`}
                      onClick={() => actions && void run(() => actions.promote(item.entryId), "Couldn't move that track.")}
                    >
                      Play next
                    </button>
                    <button
                      type="button"
                      className={buttonSecondary}
                      disabled={offline || paused}
                      aria-label={`Remove ${title}`}
                      onClick={() => actions && void run(() => actions.remove(item.entryId), "Couldn't remove that track.")}
                    >
                      Remove
                    </button>
                  </div>
                )}
              </m.li>
            );
          })}
          </Presence>
        </ol>
      )}
      {problem && (
        <p role="alert" className="text-sm text-coral">
          {problem}
        </p>
      )}
      {canManage && actions && (
        <div className="space-y-2">
          <TrackPicker
            disabled={offline || paused}
            onAdd={(trackId) => run(() => actions.add(trackId), "Couldn't add that track.")}
          />
          <p className="text-sm text-muted">
            Not sure what to add? <LibraryLink query={{}} label="Browse the library">Browse the library</LibraryLink>, open a track, and send it here.
          </p>
        </div>
      )}
    </Panel>
  );
}
