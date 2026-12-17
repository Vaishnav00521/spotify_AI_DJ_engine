import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { joinLounge } from "../api/endpoints";
import { ApiError } from "../api/http";
import { buttonSecondary } from "../components/Field";

export function joinErrorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return "Something went wrong. Try again.";
  switch (error.code) {
    case "NOT_FOUND":
      return "No lounge matches that code. Check it with whoever invited you.";
    case "LOUNGE_FULL":
      return "This room is full. Ask the host to make space, or try again in a moment.";
    case "LOUNGE_LOCKED":
      return "The host has locked this room, so no one new can join right now.";
    case "LOUNGE_ENDED":
      return "This lounge has ended.";
    case "REMOVED_FROM_LOUNGE":
      return "You were removed from this lounge, so you can't rejoin it.";
    case "RATE_LIMITED":
      return "You're trying too fast. Wait a moment, then try again.";
    default:
      return error.message;
  }
}

type State = { kind: "joining" } | { kind: "failed"; message: string };

export default function JoinPage() {
  const { code = "" } = useParams();
  const navigate = useNavigate();
  const [state, setState] = useState<State>({ kind: "joining" });
  const [attempt, setAttempt] = useState(0);
  const started = useRef(-1);

  useEffect(() => {
    if (started.current === attempt) return;
    started.current = attempt;
    setState({ kind: "joining" });
    joinLounge(code)
      .then((result) => navigate(`/lounge/${result.loungeId}`, { replace: true }))
      .catch((error: unknown) => setState({ kind: "failed", message: joinErrorMessage(error) }));
  }, [code, attempt, navigate]);

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-5 px-5 py-12">
      <p className="font-display text-sm text-violet">AI DJ Studio</p>
      {state.kind === "joining" ? (
        <div role="status" aria-label="Joining the lounge" className="space-y-3">
          <h1 className="font-display text-2xl font-semibold">Joining {decodeURIComponent(code)}…</h1>
          <div className="h-5 w-48 animate-pulse rounded bg-raised" />
        </div>
      ) : (
        <div className="space-y-4">
          <h1 className="font-display text-2xl font-semibold">Couldn&apos;t join</h1>
          <p role="alert">{state.message}</p>
          <div className="flex gap-3">
            <button type="button" className={buttonSecondary} onClick={() => setAttempt((n) => n + 1)}>
              Try again
            </button>
            <Link to="/" className={`${buttonSecondary} inline-flex items-center`}>
              Back to the dashboard
            </Link>
          </div>
        </div>
      )}
    </main>
  );
}
