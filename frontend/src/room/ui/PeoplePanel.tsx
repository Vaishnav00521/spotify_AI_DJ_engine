import { m } from "motion/react";
import { useEffect, useRef, useState } from "react";

import type { LoungeRole } from "../../api/types";
import { buttonSecondary } from "../../components/Field";
import { useChanged, useNewKeys } from "../../motion/hooks";
import { useMotionLevel } from "../../motion/level";
import { Presence } from "../../motion/Presence";
import { Roll } from "../../motion/Roll";
import { useAuth } from "../../state/auth";
import { atLeast, roleLabel } from "../roles";
import { useRoom } from "../store";
import { useRoomActions } from "../useRoomClient";
import { describeError } from "./errors";
import { Panel } from "../../motion/Panel";

const QUALITY: Record<string, string> = { good: "Good connection", fair: "Fair connection", poor: "Poor connection", lost: "Connection lost" };
const SHAPE: Record<string, string> = { good: "●", fair: "◐", poor: "○", lost: "✕" };

const SPEAKING_MS = 2500;

function useSpeaking(): ReadonlySet<string> {
  const chat = useRoom((s) => s.chat);
  const loaded = useRoom((s) => s.loaded);
  const seen = useRef(chat.length);
  const armed = useRef(false);
  const [speaking, setSpeaking] = useState<ReadonlySet<string>>(new Set());
  useEffect(() => {
    if (!armed.current) {
      seen.current = chat.length;
      armed.current = loaded;
      return;
    }
    const added = chat.slice(seen.current);
    seen.current = chat.length;
    const voices = added.filter((message) => message.type === "chat" && message.userId).map((message) => message.userId as string);
    if (voices.length === 0) return;
    setSpeaking((before) => new Set([...before, ...voices]));
    const timer = window.setTimeout(() => setSpeaking((before) => new Set([...before].filter((id) => !voices.includes(id)))), SPEAKING_MS);
    return () => window.clearTimeout(timer);
  }, [chat, loaded]);
  return speaking;
}

function RoleBadge({ role }: { role: LoungeRole }) {
  const changed = useChanged(role, 1800);
  return <span className={`rounded border border-control px-1.5 text-xs text-muted ${changed ? "shimmer-badge text-bg" : ""}`}>{roleLabel(role)}</span>;
}

export function PeoplePanel() {
  const people = useRoom((s) => s.participants);
  const locked = useRoom((s) => s.settings?.locked ?? false);
  const connection = useRoom((s) => s.connection);
  const me = useAuth((s) => s.user);
  const myRole = people.find((p) => p.userId === me?.id)?.loungeRole;
  const isHost = (myRole !== undefined && atLeast(myRole, "host")) || me?.role === "admin";
  const actions = useRoomActions();
  const [confirm, setConfirm] = useState<{ userId: string; kind: "remove" | "transfer" } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const offline = connection !== "live" || !actions;
  const level = useMotionLevel();
  const loaded = useRoom((s) => s.loaded);
  const fresh = useNewKeys(people.map((p) => p.userId), 1100, loaded);
  const speaking = useSpeaking();

  async function run(work: () => Promise<unknown>) {
    setProblem(null);
    try {
      await work();
    } catch (error) {
      setProblem(describeError(error, "That didn't go through."));
    } finally {
      setConfirm(null);
    }
  }

  return (
    <Panel labelledBy="people-heading" className="space-y-3" delay={0.16}>
      <div className="flex items-center justify-between gap-2">
        <h2 id="people-heading" className="text-sm font-medium text-muted">
          People{" "}
          <span className="font-mono">
            (<Roll value={people.length} />)
          </span>
        </h2>
        {isHost && (
          <button
            type="button"
            className={buttonSecondary}
            aria-pressed={locked}
            disabled={offline}
            onClick={() => actions && void run(() => actions.lock(!locked))}
          >
            {locked ? "Unlock the lounge" : "Lock the lounge"}
          </button>
        )}
      </div>
      {locked && <p className="text-xs text-amber">Locked: nobody new can join.</p>}
      <ul className="space-y-2">
        <Presence>
        {people.map((p) => {
          const isMe = p.userId === me?.id;
          const target = confirm?.userId === p.userId ? confirm.kind : null;
          return (
            <m.li key={p.userId} layout={level === "full" ? "position" : false} exit={level === "full" ? { opacity: 0, scale: 0.95 } : undefined} className="space-y-1">
              <div className="flex items-center gap-2 text-sm">
                <span
                  aria-hidden="true"
                  data-testid={`avatar-${p.userId}`}
                  className={`grid h-6 w-6 shrink-0 place-items-center rounded-full bg-raised text-xs font-semibold ${fresh.has(p.userId) && level === "full" ? "pop-in" : ""} ${speaking.has(p.userId) && level !== "off" ? "speaking" : ""}`}
                >
                  {p.displayName.slice(0, 1).toUpperCase()}
                </span>
                <span aria-label={QUALITY[p.connectionQuality]} role="img" className="w-4 text-center text-cyan">
                  {SHAPE[p.connectionQuality]}
                </span>
                <span className="truncate">{p.displayName}</span>
                {p.loungeRole !== "listener" && <RoleBadge role={p.loungeRole} />}
                {p.muted && <span className="rounded border border-amber px-1.5 text-xs text-amber">Muted</span>}
              </div>
              {isHost && !isMe && p.loungeRole !== "host" && (
                <div className="flex flex-wrap gap-1.5 pl-6">
                  <button
                    type="button"
                    className="min-h-8 rounded border border-control px-2 text-xs hover:bg-raised disabled:opacity-60"
                    disabled={offline}
                    aria-label={`${p.muted ? "Unmute" : "Mute"} ${p.displayName}`}
                    onClick={() => actions && void run(() => actions.mute(p.userId, !p.muted))}
                  >
                    {p.muted ? "Unmute" : "Mute"}
                  </button>
                  <button
                    type="button"
                    className="min-h-8 rounded border border-control px-2 text-xs hover:bg-raised disabled:opacity-60"
                    disabled={offline}
                    aria-label={`${p.loungeRole === "co_dj" ? "Remove Co-DJ role from" : "Make Co-DJ"} ${p.displayName}`}
                    onClick={() => actions && void run(() => actions.setCoDj(p.userId, p.loungeRole !== "co_dj"))}
                  >
                    {p.loungeRole === "co_dj" ? "Remove Co-DJ" : "Make Co-DJ"}
                  </button>
                  <button
                    type="button"
                    className="min-h-8 rounded border border-control px-2 text-xs hover:bg-raised disabled:opacity-60"
                    disabled={offline}
                    aria-label={`Make ${p.displayName} the host`}
                    onClick={() => setConfirm({ userId: p.userId, kind: "transfer" })}
                  >
                    Make host
                  </button>
                  <button
                    type="button"
                    className="min-h-8 rounded border border-coral px-2 text-xs text-coral hover:bg-raised disabled:opacity-60"
                    disabled={offline}
                    aria-label={`Remove ${p.displayName} from the lounge`}
                    onClick={() => setConfirm({ userId: p.userId, kind: "remove" })}
                  >
                    Remove
                  </button>
                </div>
              )}
              {target && (
                <div role="alertdialog" aria-label="Confirm" className={`ml-6 flex ${level === "full" ? "pop-in" : ""} flex-wrap items-center gap-2 rounded-(--radius-control) border border-amber p-2 text-sm`}>
                  <span>
                    {target === "remove"
                      ? `Remove ${p.displayName}? They can't rejoin.`
                      : `Hand the lounge to ${p.displayName}? You become a Co-DJ.`}
                  </span>
                  <button
                    type="button"
                    className={buttonSecondary}
                    onClick={() => actions && void run(() => (target === "remove" ? actions.removePerson(p.userId) : actions.transferHost(p.userId)))}
                  >
                    {target === "remove" ? "Yes, remove" : "Yes, hand over"}
                  </button>
                  <button type="button" className={buttonSecondary} onClick={() => setConfirm(null)}>
                    Cancel
                  </button>
                </div>
              )}
            </m.li>
          );
        })}
        </Presence>
      </ul>
      {problem && <p role="alert" className="text-sm text-coral">{problem}</p>}
    </Panel>
  );
}
