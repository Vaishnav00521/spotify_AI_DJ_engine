import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";

import { endLounge, fetchLounge, startLounge } from "../api/endpoints";
import { ApiError } from "../api/http";
import type { Lounge } from "../api/types";
import { buttonSecondary } from "../components/Field";
import { atLeast, roleLabel } from "../room/roles";
import { useRoom } from "../room/store";
import { RoomClientProvider } from "../room/useRoomClient";
import { AiPanel } from "../room/ui/AiPanel";
import { ChatPanel } from "../room/ui/ChatPanel";
import { MoodPanel } from "../room/ui/MoodPanel";
import { SoundclashPanel } from "../room/ui/SoundclashPanel";
import { NowPlayingPanel } from "../room/ui/NowPlayingPanel";
import { CreatedCeremony } from "../room/ui/CreatedCeremony";
import { LoungeSettingsPanel } from "../room/ui/LoungeSettingsPanel";
import { PeoplePanel } from "../room/ui/PeoplePanel";
import { QueuePanel } from "../room/ui/QueuePanel";
import { RoomBanner } from "../room/ui/RoomBanner";
import { useHandoff } from "../room/ui/useHandoff";
import { WaitingRoom } from "../room/ui/WaitingRoom";
import { useAuth } from "../state/auth";
import { LogoMark } from "../motion/LogoMark";
import { useMotionLevel } from "../motion/level";
import { Presence } from "../motion/Presence";
import { emit } from "../motion/signals";
import { Skeleton } from "../motion/Skeleton";
import { SplitText } from "../motion/SplitText";
import { showToast } from "../motion/toast";

type State =
  | { kind: "loading" }
  | { kind: "ready"; lounge: Lounge }
  | { kind: "blocked"; message: string }
  | { kind: "error" };

function blockedMessage(error: ApiError): string | null {
  switch (error.code) {
    case "NOT_FOUND":
      return "This lounge doesn't exist.";
    case "NOT_A_PARTICIPANT":
      return "You haven't joined this lounge. Ask the host for its code.";
    case "REMOVED_FROM_LOUNGE":
      return "You were removed from this lounge.";
    default:
      return null;
  }
}

export default function LoungePage() {
  const { id = "" } = useParams();
  const [state, setState] = useState<State>({ kind: "loading" });

  const load = useCallback(
    async (signal?: AbortSignal) => {
      setState({ kind: "loading" });
      try {
        setState({ kind: "ready", lounge: await fetchLounge(id, signal) });
      } catch (error) {
        if (signal?.aborted) return;
        const message = error instanceof ApiError ? blockedMessage(error) : null;
        setState(message ? { kind: "blocked", message } : { kind: "error" });
      }
    },
    [id],
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  if (state.kind === "loading") {
    return (
      <main role="status" aria-label="Loading the lounge" className="mx-auto max-w-2xl space-y-4 px-5 py-12">
        <Skeleton className="h-9 w-64 rounded" />
        <Skeleton className="h-40 rounded-(--radius-panel)" />
      </main>
    );
  }

  if (state.kind === "blocked" || state.kind === "error") {
    return (
      <main className="mx-auto max-w-md space-y-4 px-5 py-16">
        <LogoMark size={44} idle={false} skip />
        <h1 className="font-display text-2xl font-semibold">Can&apos;t open this lounge</h1>
        <p role="alert">
          {state.kind === "blocked"
            ? state.message
            : "Something went wrong loading the lounge. Try again."}
        </p>
        <div className="flex gap-3">
          {state.kind === "error" && (
            <button type="button" className={buttonSecondary} onClick={() => void load()}>
              Try again
            </button>
          )}
          <Link to="/" className={`${buttonSecondary} inline-flex items-center`}>
            Back to the dashboard
          </Link>
        </div>
      </main>
    );
  }

  const { lounge } = state;
  return (
    <RoomClientProvider loungeId={lounge.loungeId}>
      <Console lounge={lounge} onLoungeChange={(next) => setState({ kind: "ready", lounge: next })} />
    </RoomClientProvider>
  );
}

function Console({ lounge, onLoungeChange }: { lounge: Lounge; onLoungeChange: (lounge: Lounge) => void }) {
  const user = useAuth((s) => s.user);
  const liveRole = useRoom((s) => s.participants.find((p) => p.userId === user?.id)?.loungeRole);
  const status = useRoom((s) => s.status);
  const closed = useRoom((s) => s.closedReason);
  const myRole = user?.role === "admin" ? "admin" : (liveRole ?? lounge.loungeRole);
  const canManage = atLeast(myRole, "co_dj");
  const isHost = atLeast(myRole, "host");
  const live = useRoom((s) => s.settings);
  useHandoff(canManage);
  const [params, setParams] = useSearchParams();
  const asked = params.get("new") === "1";
  const [ceremony, setCeremony] = useState(() => asked && myRole === "host" && lounge.status === "scheduled");
  const finishCeremony = useCallback(() => {
    setCeremony(false);
    setParams(
      (previous) => {
        const next = new URLSearchParams(previous);
        next.delete("new");
        return next;
      },
      { replace: true },
    );
  }, [setParams]);
  useEffect(() => {
    if (asked && !ceremony) finishCeremony();
  }, [asked, ceremony, finishCeremony]);
  const [busy, setBusy] = useState<"start" | "end" | null>(null);
  const [confirmEnd, setConfirmEnd] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const inviteLink = `${window.location.origin}/join/${lounge.inviteCode}`;
  const level = useMotionLevel();
  const [inviteOpen, setInviteOpen] = useState(false);
  const ended = status === "ended" || closed === "ended";
  const loaded = useRoom((s) => s.loaded);
  const nowPlaying = useRoom((s) => s.nowPlaying);
  const waiting = loaded && status === "scheduled" && !nowPlaying && !closed;
  const wasPlaying = useRef(false);
  const armedLive = useRef(false);
  const playing = nowPlaying !== null;
  useEffect(() => {
    if (!armedLive.current) {
      wasPlaying.current = playing;
      armedLive.current = loaded;
      return;
    }
    if (playing && !wasPlaying.current) {
      emit("success");
      showToast("The lounge is live", "success");
    }
    wasPlaying.current = playing;
  }, [playing, loaded]);
  const wasEnded = useRef(ended);
  const armed = useRef(false);
  useEffect(() => {
    if (!armed.current) {
      wasEnded.current = ended;
      armed.current = loaded;
      return;
    }
    if (ended && !wasEnded.current) emit("end");
    wasEnded.current = ended;
  }, [ended, loaded]);

  async function run(kind: "start" | "end") {
    setBusy(kind);
    setProblem(null);
    try {
      await (kind === "start" ? startLounge(lounge.loungeId) : endLounge(lounge.loungeId));
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : "That didn't work. Try again.");
    } finally {
      setBusy(null);
      setConfirmEnd(false);
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(inviteLink);
      setCopied(true);
      showToast("Invite link copied", "success");
    } catch {
      setCopied(false);
    }
  }

  return (
    <main className="mx-auto max-w-6xl space-y-5 px-5 py-8">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <Link to="/" className="text-sm text-violet underline">
            ← Dashboard
          </Link>
          {(status === "ended" || closed === "ended") && (
            <Link to={`/lounges/${lounge.loungeId}/analytics`} className="ml-4 text-sm text-violet underline">
              See the session summary
            </Link>
          )}
          <h1 className={`font-display text-3xl font-semibold tracking-tight ${level === "full" ? "rise-in" : ""}`}>{lounge.vibeProfile}</h1>
          <p className="text-muted">
            {roleLabel(myRole)} · BPM tolerance {live?.bpmTolerancePct ?? lounge.bpmTolerancePct}% · AI DJ {live?.aiVerbosity ?? lounge.aiVerbosity}
          </p>
        </div>
        {isHost && status !== "ended" && !closed && (
          <div key={confirmEnd ? "confirm" : "idle"} className={`flex items-center gap-2 ${level === "full" ? "fade-in" : ""}`}>
            {confirmEnd ? (
              <>
                <span className="text-sm">End the lounge for everyone?</span>
                <button type="button" className={buttonSecondary} onClick={() => void run("end")} disabled={busy !== null}>
                  Yes, end it
                </button>
                <button type="button" className={buttonSecondary} onClick={() => setConfirmEnd(false)}>
                  Keep going
                </button>
              </>
            ) : (
              <button type="button" className={buttonSecondary} onClick={() => setConfirmEnd(true)}>
                End lounge
              </button>
            )}
          </div>
        )}
      </header>

      {ceremony && <CreatedCeremony code={lounge.inviteCode} onDone={finishCeremony} />}
      <RoomBanner myRole={myRole} />
      <Presence>{waiting && <WaitingRoom key="waiting" inviteCode={lounge.inviteCode} inviteLink={inviteLink} vibe={lounge.vibeProfile} isHost={isHost} />}</Presence>
      {problem && (
        <p role="alert" className="text-coral">
          {problem}
        </p>
      )}

      <div className="grid gap-5 lg:grid-cols-[3fr_2fr]">
        <div className="space-y-5">
          <NowPlayingPanel canStart={isHost} onStart={() => void run("start")} starting={busy === "start"} />
          <QueuePanel canManage={canManage} />
          <SoundclashPanel canManage={canManage} isHost={isHost} />
          <ChatPanel loungeId={lounge.loungeId} />
        </div>
        <div className="space-y-5">
          <AiPanel canApprove={canManage} />
          <MoodPanel />
          <PeoplePanel />
          {isHost && status !== "ended" && !closed && <LoungeSettingsPanel lounge={lounge} onSaved={onLoungeChange} />}
          <details className="unfold rounded-(--radius-panel) bg-surface p-5" onToggle={(event) => setInviteOpen(event.currentTarget.open)}>
            <summary className="cursor-pointer list-none text-sm font-medium text-muted">
              <span aria-hidden="true" className="chevron mr-2">▸</span>
              Invite people
            </summary>
            <div className="mt-3 space-y-2">
              <p className="font-mono text-2xl tracking-wider">
                <SplitText key={inviteOpen ? "open" : "closed"} text={lounge.inviteCode} by="char" baseDelay={0.05} step={0.06} />
              </p>
              <p className="break-all text-sm text-muted">{inviteLink}</p>
              <button type="button" className={buttonSecondary} onClick={() => void copy()}>
                {copied && level === "full" && (
                  <svg aria-hidden="true" viewBox="0 0 16 16" className="mr-1 inline h-4 w-4 text-cyan" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M3 8.5l3.2 3.2L13 4.8" pathLength={1} className="draw-in" />
                  </svg>
                )}
                {copied ? "Link copied" : "Copy invite link"}
              </button>
              <span role="status" className="sr-only">
                {copied ? "Invite link copied" : ""}
              </span>
            </div>
          </details>
        </div>
      </div>
    </main>
  );
}
