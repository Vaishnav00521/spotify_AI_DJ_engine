import { useState } from "react";

import { buttonPrimary, buttonSecondary } from "../../components/Field";
import { TrackLink } from "../../components/NewTabLink";
import { useNewKeys } from "../../motion/hooks";
import { useMotionLevel } from "../../motion/level";
import { Skeleton } from "../../motion/Skeleton";
import type { MatchReason, SelectionSource } from "../protocol";
import { RoomError } from "../client";
import { useRoom } from "../store";
import { useNow } from "../useNow";
import { useRoomActions } from "../useRoomClient";
import { describeError } from "./errors";
import { Panel } from "../../motion/Panel";

const SOURCE_LABEL: Record<SelectionSource, string> = {
  ai: "Chosen by the AI DJ",
  host_pin: "Pinned by a host",
  host_override: "Picked by a host (outside the mixing rules)",
  battle: "Won the battle",
};

const RELATION_WORDS: Record<string, string> = {
  identical: "same key",
  adjacent: "neighbouring key",
  relative: "relative major/minor",
};

function WhyThisTrack({ reason }: { reason: MatchReason }) {
  return (
    <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs text-muted">
      <dt>Tempo</dt>
      <dd>{reason.bpmDeltaPct}% apart ({reason.bpmRelation})</dd>
      <dt>Key</dt>
      <dd>{RELATION_WORDS[reason.camelotRelation] ?? reason.camelotRelation}</dd>
      <dt>Energy fit</dt>
      <dd>{reason.energyFit.toFixed(2)}</dd>
      <dt>Score</dt>
      <dd>{reason.score.toFixed(2)}</dd>
    </dl>
  );
}

function PendingSegue({ canApprove }: { canApprove: boolean }) {
  const segue = useRoom((s) => s.segue);
  const track = useRoom((s) => (s.segue ? s.tracks[s.segue.selectedTrackId] : undefined));
  const offset = useRoom((s) => s.clockOffsetMs);
  const actions = useRoomActions();
  const now = useNow(1000);
  const [problem, setProblem] = useState<string | null>(null);

  if (!segue || !segue.needsApproval) return null;
  const left = segue.autoApprovesAt === null ? null : Math.max(0, Math.round((segue.autoApprovesAt - (now + offset)) / 1000));

  async function decide(approve: boolean) {
    if (!actions || !segue) return;
    setProblem(null);
    try {
      await (approve ? actions.approve(segue.selectedTrackId) : actions.reject(segue.selectedTrackId));
    } catch (error) {
      setProblem(
        error instanceof RoomError && error.code === "STALE"
          ? "The choice changed. Look at the new one."
          : error instanceof RoomError && error.code === "ROOM_FROZEN"
            ? "The host is away, so this is paused."
            : "That didn't go through. Try again.",
      );
    }
  }

  return (
    <div className="rounded-(--radius-control) border border-amber p-3" data-testid="pending-segue">
      <p className="text-sm font-medium text-amber">Next track needs approval</p>
      <p className="font-medium">
        {track ? (
          <>
            <TrackLink trackId={segue.selectedTrackId} title={track.title} className="no-underline" />
            {` - ${track.artist}`}
          </>
        ) : (
          segue.selectedTrackId
        )}
      </p>
      {segue.transitionScript && <p className="mt-1 text-sm">&ldquo;{segue.transitionScript}&rdquo;</p>}
      {segue.matchReason && <WhyThisTrack reason={segue.matchReason} />}
      {canApprove ? (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button type="button" className={buttonPrimary} onClick={() => void decide(true)}>Approve</button>
          <button type="button" className={buttonSecondary} onClick={() => void decide(false)}>Choose another</button>
          {left !== null && <span className="text-xs text-muted">Approves itself in {left} s</span>}
        </div>
      ) : (
        <p className="mt-2 text-sm text-muted">Waiting for a Co-DJ or the host to approve.{left !== null && ` It goes ahead in ${left} s.`}</p>
      )}
      {problem && <p role="alert" className="mt-2 text-sm text-coral">{problem}</p>}
    </div>
  );
}

const WIPE_LIMIT = 240;

function wipeClass(fresh: boolean, text: string): string {
  return fresh && text.length <= WIPE_LIMIT ? "wipe-in" : "";
}

function popDelay(index: number): { animationDelay: string } {
  return { animationDelay: `${0.9 + index * 0.08}s` };
}

const CONFIDENCE_LABEL = {
  grounded: "Based on the track notes",
  partial: "Partly based on the track notes",
  no_data: "No notes cover this",
} as const;

function AskBox() {
  const actions = useRoomActions();
  const connection = useRoom((s) => s.connection);
  const chat = useRoom((s) => s.chat);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const answers = chat.filter((m) => m.type === "ai_answer").slice(-3).reverse();
  const level = useMotionLevel();
  const loaded = useRoom((s) => s.loaded);
  const freshAnswers = useNewKeys(answers.map((a) => a.messageId), 1100, loaded);
  const offline = connection !== "live" || !actions;

  async function ask(event: React.FormEvent) {
    event.preventDefault();
    const question = text.trim();
    if (!question || !actions) return;
    setBusy(true);
    setProblem(null);
    try {
      await actions.ask(question);
      setText("");
    } catch (error) {
      setProblem(describeError(error, "The DJ couldn't answer that. Try again."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3 border-t border-control pt-3">
      <form onSubmit={(e) => void ask(e)} className="space-y-2">
        <label className="block text-sm">
          <span className="mb-1 block font-medium">Ask the DJ about the music</span>
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={300}
            disabled={offline}
            placeholder="Who sampled this track?"
            className="min-h-11 w-full rounded-(--radius-control) border border-control bg-bg px-3 placeholder:text-faint"
          />
        </label>
        <button type="submit" className={buttonSecondary} disabled={offline || busy || !text.trim()}>
          {busy ? "Thinking..." : "Ask"}
        </button>
      </form>
      {problem && <p role="alert" className="text-sm text-coral">{problem}</p>}
      {busy && <Skeleton className="h-4 w-2/3 rounded" />}
      <div aria-live="polite" aria-relevant="additions" className="space-y-2">
        {answers.map((a) => (
          <article
            key={a.messageId}
            className={`rounded-(--radius-control) bg-raised p-3 ${a.confidence === "no_data" ? "border border-dashed border-control" : ""} ${level === "full" && freshAnswers.has(a.messageId) ? "rise-in" : ""}`}
            data-testid={`answer-${a.messageId}`}
          >
            <p className="text-xs text-muted">
              {a.askedByName} asked: {a.question}
            </p>
            <p className={`mt-1 ${level === "full" ? wipeClass(freshAnswers.has(a.messageId), a.body) : ""}`}>{a.body}</p>
            <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted">
              {a.confidence && <span>{CONFIDENCE_LABEL[a.confidence]}</span>}
              {a.generator === "template" && <span className="rounded border border-control px-1.5">Auto-written</span>}
              {(a.sourceEvents ?? []).map((id, index) => (
                <span
                  key={id}
                  className={`rounded border border-control px-1.5 font-mono ${level === "full" && freshAnswers.has(a.messageId) ? "slide-in" : ""}`}
                  style={level === "full" && freshAnswers.has(a.messageId) ? popDelay(index + 3) : undefined}
                >
                  {id}
                </span>
              ))}
            </p>
          </article>
        ))}
      </div>
    </div>
  );
}

export function AiPanel({ canApprove }: { canApprove: boolean }) {
  const feed = useRoom((s) => s.aiFeed);
  const tracks = useRoom((s) => s.tracks);
  const verbosity = useRoom((s) => s.settings?.aiVerbosity);
  const [open, setOpen] = useState<string | null>(null);
  const recent = [...feed].reverse();
  const level = useMotionLevel();
  const keyOf = (a: (typeof feed)[number]) => `${a.ts}-${a.relatedTrackId}`;
  const loaded = useRoom((s) => s.loaded);
  const fresh = useNewKeys(recent.map(keyOf), 1100, loaded);
  const deciding = useRoom((s) => s.nowPlaying?.phase === "awaiting_selection" || s.segue?.needsApproval === true);

  return (
    <Panel labelledBy="ai-heading" className="space-y-3" delay={0.04}>
      <h2 id="ai-heading" className="flex items-center gap-2 text-sm font-medium text-muted">
        AI DJ
        {deciding && level === "full" && <span aria-hidden="true" data-testid="ai-ring" className="ai-ring" />}
      </h2>
      <PendingSegue canApprove={canApprove} />
      <div aria-live="polite" aria-relevant="additions" className="space-y-3">
        {recent.length === 0 ? (
          <p className="text-sm text-muted">
            {verbosity === "quiet"
              ? "The AI DJ is on quiet mode. It speaks up for battles and problems."
              : "The AI DJ will introduce each next track here."}
          </p>
        ) : (
          recent.map((a) => {
            const key = keyOf(a);
            const isFresh = level === "full" && fresh.has(key);
            const chip = isFresh ? "pop-in" : "";
            let order = 0;
            return (
              <article key={key} className={`rounded-(--radius-control) bg-raised p-3 ${isFresh ? "rise-in" : ""}`}>
                <p className={isFresh ? wipeClass(true, a.text) : ""}>{a.text}</p>
                <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted">
                  <span>
                    {tracks[a.relatedTrackId] ? (
                      <TrackLink trackId={a.relatedTrackId} title={tracks[a.relatedTrackId]?.title ?? a.relatedTrackId} />
                    ) : (
                      a.relatedTrackId
                    )}
                  </span>
                  {a.generator === "template" && (
                    <span className={`rounded border border-control px-1.5 ${chip}`} style={isFresh ? popDelay(order++) : undefined}>
                      Auto-written
                    </span>
                  )}
                  {a.sourceEvents.length > 0 && (
                    <span className={`rounded border border-control px-1.5 ${chip}`} style={isFresh ? popDelay(order++) : undefined}>
                      {a.sourceEvents.length} {a.sourceEvents.length === 1 ? "note" : "notes"} cited
                    </span>
                  )}
                  {a.selectionSource && a.selectionSource !== "ai" && (
                    <span className={`rounded border border-amber px-1.5 text-amber ${chip}`} style={isFresh ? popDelay(order++) : undefined}>
                      {SOURCE_LABEL[a.selectionSource]}
                    </span>
                  )}
                </p>
                {a.matchReason && (
                  <>
                    <button
                      type="button"
                      className={`mt-1 text-xs text-violet underline ${isFresh ? "slide-in" : ""}`}
                      style={isFresh ? popDelay(order + 1) : undefined}
                      aria-expanded={open === key}
                      onClick={() => setOpen(open === key ? null : key)}
                    >
                      Why this track?
                    </button>
                    {open === key && <WhyThisTrack reason={a.matchReason} />}
                  </>
                )}
              </article>
            );
          })
        )}
      </div>
      <AskBox />
    </Panel>
  );
}
