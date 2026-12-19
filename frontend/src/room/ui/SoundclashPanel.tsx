import { useEffect, useRef, useState } from "react";

import { listTracks } from "../../api/endpoints";
import type { Track } from "../../api/types";
import { buttonPrimary, buttonSecondary } from "../../components/Field";
import { TrackLink } from "../../components/NewTabLink";
import { useChanged } from "../../motion/hooks";
import { useMotionLevel } from "../../motion/level";
import { Confetti } from "./Confetti";
import { CountdownRing } from "./CountdownRing";
import { TugBar } from "./TugBar";
import { useRoom } from "../store";
import { useNow } from "../useNow";
import { useRoomActions } from "../useRoomClient";
import { describeError } from "./errors";
import { Panel } from "../../motion/Panel";
import { MiniCover } from "../../components/tracks/MiniCover";

const TIEBREAK_LABEL = { host: "the host", ai: "the AI DJ" } as const;

function Countdown({ endsAt, label, total }: { endsAt: number; label: string; total?: number }) {
  const offset = useRoom((s) => s.clockOffsetMs);
  const level = useMotionLevel();
  const now = useNow(500);
  const seconds = Math.max(0, Math.ceil((endsAt - (now + offset)) / 1000));
  const first = useRef(seconds);
  const span = total ?? Math.max(first.current, 1);
  const urgent = seconds > 0 && seconds <= 5;
  return (
    <div className="flex items-center gap-2">
      {level !== "off" && <CountdownRing remaining={seconds} total={span} urgent={urgent && level === "full"} />}
      <p className={`font-mono text-sm ${urgent && level === "full" ? "text-amber" : ""}`} role="timer" aria-label={`${label}: ${seconds} seconds`}>
        {seconds} s
      </p>
    </div>
  );
}

function TallyBar({ votes, share }: { votes: number; share: number }) {
  const bumped = useChanged(votes, 700);
  const level = useMotionLevel();
  return (
    <div className="relative h-2 grow rounded-full bg-bg" aria-hidden="true">
      <div className="h-full rounded-full bg-violet transition-[width] duration-300" style={{ width: `${share}%` }} />
      {bumped && level === "full" && votes > 0 && <span key={votes} className="spark" style={{ "--to": `${Math.max(share, 4)}%` } as React.CSSProperties} />}
    </div>
  );
}

function TrackPick({ disabled, onPick, label }: { disabled: boolean; onPick: (trackId: string) => Promise<void>; label: string }) {
  const [tracks, setTracks] = useState<Track[] | null>(null);
  const [choice, setChoice] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    listTracks(100, controller.signal).then(
      (page) => setTracks(page.items),
      () => undefined,
    );
    return () => controller.abort();
  }, []);
  return (
    <form
      className="flex flex-wrap items-end gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (choice) void onPick(choice).then(() => setChoice(""));
      }}
    >
      <label className="grow text-sm">
        <span className="mb-1 block font-medium">{label}</span>
        <select
          className="min-h-11 w-full rounded-(--radius-control) border border-control bg-bg px-3"
          value={choice}
          onChange={(e) => setChoice(e.target.value)}
          disabled={!tracks || disabled}
        >
          <option value="">{tracks ? "Choose a track" : "Loading tracks..."}</option>
          {tracks?.map((t) => (
            <option key={t.trackId} value={t.trackId}>
              {t.title} - {t.artist} ({t.acoustic.bpm} BPM, {t.acoustic.camelotKey})
            </option>
          ))}
        </select>
      </label>
      <button type="submit" className={buttonSecondary} disabled={!choice || disabled}>
        Challenge
      </button>
    </form>
  );
}

export function SoundclashPanel({ canManage, isHost }: { canManage: boolean; isHost: boolean }) {
  const clash = useRoom((s) => s.soundclash);
  const result = useRoom((s) => s.lastBattle);
  const tracks = useRoom((s) => s.tracks);
  const connection = useRoom((s) => s.connection);
  const enabled = useRoom((s) => s.settings?.soundclashEnabled ?? true);
  const hostState = useRoom((s) => s.host.state);
  const actions = useRoomActions();
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const level = useMotionLevel();

  const offline = connection !== "live" || !actions;
  const paused = hostState === "host_disconnected" || hostState === "frozen";
  const title = (id: string) => tracks[id]?.title ?? id;

  async function run(work: () => Promise<unknown>, fallback: string) {
    setProblem(null);
    setBusy(true);
    try {
      await work();
    } catch (error) {
      setProblem(describeError(error, fallback));
    } finally {
      setBusy(false);
    }
  }

  if (!enabled) {
    return (
      <Panel labelledBy="clash-heading" className="space-y-2" delay={0.12}>
        <h2 id="clash-heading" className="text-sm font-medium text-muted">Soundclash</h2>
        <p className="text-sm text-muted">Soundclash is turned off in this lounge.</p>
      </Panel>
    );
  }

  const open = clash?.status === "open" || clash?.status === "tie";
  const total = Object.values(clash?.tallies ?? {}).reduce((a, b) => a + b, 0);

  return (
    <Panel labelledBy="clash-heading" className="space-y-3" delay={0.12}>
      <h2 id="clash-heading" className="text-sm font-medium text-muted">Soundclash</h2>

      {result && !open && (
        <div role="status" className={`relative space-y-1 overflow-hidden rounded-(--radius-control) border border-cyan p-3 ${level === "full" ? "pop-in" : ""}`} data-testid="battle-result">
          <Confetti />
          <p className="font-medium">
            <span aria-hidden="true">★ </span>
            {title(result.winnerTrackId)} won the battle
          </p>
          <p className="text-sm text-muted">
            {result.totalVotes} {result.totalVotes === 1 ? "vote" : "votes"}
            {result.tieBrokenBy && ` · it was a tie, so ${TIEBREAK_LABEL[result.tieBrokenBy]} chose`}. It is queued next.
          </p>
        </div>
      )}

      {clash?.status === "open" && clash.battleId && clash.closesAt !== undefined && (
        <div className={`space-y-3 ${level === "full" ? "rise-in" : ""}`}>
          <div className="flex items-center justify-between">
            <p className="text-sm">Vote for what plays next</p>
            <Countdown endsAt={clash.closesAt} label="Voting closes in" total={clash.durationSeconds} />
          </div>
          {(clash.candidateTrackIds ?? []).length === 2 && (
            <TugBar left={clash.tallies?.[clash.candidateTrackIds![0]!] ?? 0} right={clash.tallies?.[clash.candidateTrackIds![1]!] ?? 0} />
          )}
          <ul className="space-y-2">
            {(clash.candidateTrackIds ?? []).map((id) => {
              const votes = clash.tallies?.[id] ?? 0;
              const share = total > 0 ? Math.round((votes / total) * 100) : 0;
              const mine = clash.myVote === id;
              const who = clash.challengers.find((c) => c.trackId === id)?.displayName;
              return (
                <li key={id} className="space-y-1 rounded-(--radius-control) bg-raised p-3">
                  <div className="flex flex-wrap items-center gap-3">
                    {tracks[id] && <MiniCover acoustic={tracks[id]!.acoustic} trackId={id} coverUrl={tracks[id]!.coverUrl} size={44} />}
                    <div className="min-w-0 grow">
                      <p className="truncate font-medium">
                        {tracks[id] ? <TrackLink trackId={id} title={title(id)} className="no-underline" /> : title(id)}
                      </p>
                      <p className="truncate text-xs text-muted">
                        {tracks[id]?.artist}
                        {who && ` · suggested by ${who}`}
                      </p>
                    </div>
                    <button
                      type="button"
                      aria-pressed={mine}
                      aria-label={`${mine ? "Your vote:" : "Vote for"} ${title(id)}`}
                      disabled={offline || busy || paused}
                      onClick={() => void run(() => actions!.clashVote(clash.battleId!, id), "Your vote didn't go through.")}
                      className={`min-h-11 rounded-(--radius-control) border px-3 text-sm font-medium disabled:opacity-60 ${mine ? "border-violet bg-violet text-bg" : "border-control hover:bg-surface"}`}
                    >
                      <span aria-hidden="true">{mine ? "✓ " : ""}</span>
                      {mine ? "Voted" : "Vote"}
                    </button>
                  </div>
                  <div className="flex items-center gap-2 text-xs">
                    <TallyBar votes={votes} share={share} />
                    <span className="w-24 text-right font-mono" data-testid={`tally-${id}`}>
                      {votes} {votes === 1 ? "vote" : "votes"} · {share}%
                    </span>
                  </div>
                </li>
              );
            })}
          </ul>
          {canManage && (
            <button
              type="button"
              className={buttonSecondary}
              disabled={offline || busy}
              onClick={() => void run(() => actions!.clashForce(clash.battleId!), "Couldn't close the battle.")}
            >
              Close voting now
            </button>
          )}
        </div>
      )}

      {clash?.status === "tie" && clash.battleId && (
        <div className={`space-y-2 rounded-(--radius-control) border border-amber p-3 ${level === "full" ? "tie-link" : ""}`} data-testid="clash-tie">
          <p className="font-medium text-amber">It&apos;s a tie</p>
          {clash.decideBy !== undefined && <Countdown endsAt={clash.decideBy} label="Host decides in" />}
          {isHost ? (
            <div className="flex flex-wrap gap-2">
              {(clash.tiedTrackIds ?? []).map((id) => (
                <button
                  key={id}
                  type="button"
                  className={buttonPrimary}
                  disabled={offline || busy}
                  onClick={() => void run(() => actions!.clashTiebreak(clash.battleId!, id), "Couldn't settle the tie.")}
                >
                  Play {title(id)}
                </button>
              ))}
            </div>
          ) : (
            <p className="text-sm text-muted">The host picks. If they don&apos;t, the AI DJ will.</p>
          )}
        </div>
      )}

      {!open && (
        <div className="space-y-3">
          {clash?.status === "collecting" && clash.challengers.length > 0 ? (
            <div>
              <p className="text-sm">Challengers so far:</p>
              <ul className="mt-1 space-y-1 text-sm">
                {clash.challengers.map((c) => (
                  <li key={c.trackId}>
                    {tracks[c.trackId] ? <TrackLink trackId={c.trackId} title={title(c.trackId)} /> : title(c.trackId)}{" "}
                    <span className="text-muted">· {c.displayName}</span>
                  </li>
                ))}
              </ul>
              <p className="mt-1 text-xs text-muted">With two challengers the AI DJ opens the vote.</p>
            </div>
          ) : (
            !result && <p className="text-sm text-muted">No battle yet. Suggest a track that fits the one playing and the room votes on it.</p>
          )}
          <TrackPick
            label="Challenge with a track"
            disabled={offline || busy || paused}
            onPick={(id) => run(() => actions!.clashSubmit(id), "That track can't join the battle.")}
          />
          {canManage && clash?.status === "collecting" && (
            <button
              type="button"
              className={buttonSecondary}
              disabled={offline || busy || clash.challengers.length < 2}
              onClick={() => void run(() => actions!.clashOpen(), "Couldn't open the battle.")}
            >
              Open the vote
            </button>
          )}
        </div>
      )}
      {problem && <p role="alert" className="text-sm text-coral">{problem}</p>}
    </Panel>
  );
}
