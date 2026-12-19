import { m } from "motion/react";
import { PhotoLayer } from "../../components/PhotoBanner";
import { useState } from "react";

import { NewTabLink } from "../../components/NewTabLink";
import { buttonSecondary } from "../../components/Field";
import { useMotionLevel } from "../../motion/level";
import { Panel } from "../../motion/Panel";
import { SplitText } from "../../motion/SplitText";
import { showToast } from "../../motion/toast";
import { useRoom } from "../store";
import { OrbitRoom } from "./OrbitRoom";

export interface Step {
  label: string;
  done: boolean;
}

export function waitingSteps(queued: number, people: number, isHost: boolean): Step[] {
  if (!isHost) {
    return [
      { label: "Get comfortable and join the audio when it starts", done: false },
      { label: "Add your votes once tracks are queued", done: queued > 0 },
    ];
  }
  return [
    { label: "Add a track to the queue", done: queued > 0 },
    { label: "Share the invite so people can join", done: people > 1 },
    { label: "Press Start the lounge in the Now playing panel", done: false },
  ];
}

function Tick({ done, animate }: { done: boolean; animate: boolean }) {
  return (
    <span
      aria-hidden="true"
      className={`grid h-6 w-6 shrink-0 place-items-center rounded-full border text-cyan ${done ? "border-cyan bg-cyan/10" : "border-control text-transparent"}`}
    >
      {done && (
        <svg key="done" viewBox="0 0 16 16" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M3 8.5l3.2 3.2L13 4.8" pathLength={1} className={animate ? "draw-in" : ""} />
        </svg>
      )}
    </span>
  );
}

export function WaitingRoom({ inviteCode, inviteLink, vibe, isHost }: { inviteCode: string; inviteLink: string; vibe: string; isHost: boolean }) {
  const level = useMotionLevel();
  const people = useRoom((s) => s.participants);
  const queued = useRoom((s) => s.queue.length);
  const [shared, setShared] = useState(false);
  const steps = waitingSteps(queued, people.length, isHost);

  async function share() {
    try {
      if (typeof navigator.share === "function") {
        await navigator.share({ title: vibe, text: `Join my lounge ${vibe}`, url: inviteLink });
      } else {
        await navigator.clipboard.writeText(inviteLink);
        showToast("Invite link copied", "success");
      }
      setShared(true);
    } catch {
      setShared(false);
    }
  }

  const body = (
    <Panel labelledBy="waiting-heading" className="relative isolate overflow-hidden" live={level === "full"}>
      <PhotoLayer name="waiting" />
      <div className="flex flex-wrap items-center gap-6">
        <OrbitRoom people={people} />
        <div className="min-w-0 grow basis-64 space-y-4">
          <div>
            <h2 id="waiting-heading" className="font-display text-2xl font-semibold tracking-tight">
              {isHost ? "Your lounge is ready" : "You're in the waiting room"}
            </h2>
            <p className="text-sm text-muted">
              {isHost ? "People can join now. Music starts when you press Start the lounge." : "The host will begin soon. This page updates by itself."}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <p aria-hidden="true" data-testid="waiting-code" className="font-mono text-2xl tracking-[0.25em] text-violet">
              <SplitText text={inviteCode} by="char" baseDelay={0.15} step={0.07} />
            </p>
            <button type="button" className={buttonSecondary} onClick={() => void share()}>
              {shared ? "Shared" : "Share this lounge"}
            </button>
          </div>
          <ol aria-label="What to do next" className="space-y-2">
            {steps.map((step, index) => (
              <li key={step.label} className="flex items-center gap-3 text-sm" data-done={step.done ? "true" : "false"}>
                <Tick done={step.done} animate={level === "full"} />
                <span className={step.done ? "text-muted line-through decoration-cyan/60" : ""}>{step.label}</span>
                <span className="sr-only">{step.done ? " (done)" : " (to do)"}</span>
                {index === 0 && isHost && !step.done && (
                  <NewTabLink href="/library" label="Browse the library" className="ml-auto text-xs">
                    Browse the library
                  </NewTabLink>
                )}
              </li>
            ))}
          </ol>
        </div>
      </div>
    </Panel>
  );

  if (level !== "full") return body;
  return (
    <m.div initial={false} exit={{ opacity: 0, height: 0, marginBottom: 0, transition: { duration: 0.32 } }} className="overflow-hidden">
      {body}
    </m.div>
  );
}
