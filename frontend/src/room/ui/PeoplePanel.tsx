import { useState } from "react";

import { buttonSecondary } from "../../components/Field";
import { useAuth } from "../../state/auth";
import { atLeast, roleLabel } from "../roles";
import { useRoom } from "../store";
import { useRoomActions } from "../useRoomClient";
import { describeError } from "./errors";

const QUALITY: Record<string, string> = { good: "Good connection", fair: "Fair connection", poor: "Poor connection", lost: "Connection lost" };
const SHAPE: Record<string, string> = { good: "●", fair: "◐", poor: "○", lost: "✕" };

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
    <section aria-labelledby="people-heading" className="space-y-3 rounded-(--radius-panel) bg-surface p-5">
      <div className="flex items-center justify-between gap-2">
        <h2 id="people-heading" className="text-sm font-medium text-muted">
          People <span className="font-mono">({people.length})</span>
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
        {people.map((p) => {
          const isMe = p.userId === me?.id;
          const target = confirm?.userId === p.userId ? confirm.kind : null;
          return (
            <li key={p.userId} className="space-y-1">
              <div className="flex items-center gap-2 text-sm">
                <span aria-label={QUALITY[p.connectionQuality]} role="img" className="w-4 text-center text-cyan">
                  {SHAPE[p.connectionQuality]}
                </span>
                <span className="truncate">{p.displayName}</span>
                {p.loungeRole !== "listener" && (
                  <span className="rounded border border-control px-1.5 text-xs text-muted">{roleLabel(p.loungeRole)}</span>
                )}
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
                <div role="alertdialog" aria-label="Confirm" className="ml-6 flex flex-wrap items-center gap-2 rounded-(--radius-control) border border-amber p-2 text-sm">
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
            </li>
          );
        })}
      </ul>
      {problem && <p role="alert" className="text-sm text-coral">{problem}</p>}
    </section>
  );
}
