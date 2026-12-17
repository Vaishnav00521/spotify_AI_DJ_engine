import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { fetchDashboard, fetchRecommendations } from "../api/endpoints";
import type { Dashboard, Recommendations, TasteProfile } from "../api/types";
import CreateLoungeDialog from "../components/CreateLoungeDialog";
import { buttonPrimary, buttonSecondary, Field } from "../components/Field";
import StatusPanel from "../components/StatusPanel";
import { useAuth } from "../state/auth";

type DashboardState =
  | { kind: "loading" }
  | { kind: "ready"; data: Dashboard }
  | { kind: "error" };

const roleLabel: Record<string, string> = {
  host: "Host",
  co_dj: "Co-DJ",
  listener: "Listener",
  admin: "Admin",
};

function formatDate(iso: string | null): string {
  return iso ? new Date(iso).toLocaleDateString(undefined, { dateStyle: "medium" }) : "";
}

function Skeleton() {
  return (
    <div role="status" aria-label="Loading your lounges" className="space-y-3">
      <div className="h-20 animate-pulse rounded-(--radius-panel) bg-surface" />
      <div className="h-20 animate-pulse rounded-(--radius-panel) bg-surface" />
    </div>
  );
}

export function extractInviteCode(raw: string): string {
  const text = raw.trim();
  const fromLink = /\/join\/([^/?#\s]+)/.exec(text);
  return (fromLink?.[1] ?? text).trim();
}

function JoinWithCode() {
  const navigate = useNavigate();
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | undefined>();

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    const code = extractInviteCode(value);
    if (!code) {
      setError("Enter the code your host shared, like SP-9X2L.");
      return;
    }
    navigate(`/join/${encodeURIComponent(code)}`);
  }

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-wrap items-end gap-3">
      <div className="min-w-48 flex-1">
        <Field
          label="Join with a code"
          placeholder="SP-9X2L"
          autoCapitalize="characters"
          autoComplete="off"
          value={value}
          onChange={(e) => {
            setValue(e.target.value);
            setError(undefined);
          }}
          error={error}
        />
      </div>
      <button type="submit" className={buttonSecondary}>
        Join
      </button>
    </form>
  );
}

function TastePanel({ taste }: { taste: TasteProfile | null }) {
  if (!taste) {
    return (
      <p className="text-sm text-muted">
        Listen to a few tracks and your taste profile appears here.
      </p>
    );
  }
  return (
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      <div className="rounded-(--radius-control) bg-raised p-3">
        <dt className="text-xs text-muted">Usual tempo</dt>
        <dd className="font-mono">{taste.bpmRange.min} to {taste.bpmRange.max} BPM</dd>
      </div>
      <div className="rounded-(--radius-control) bg-raised p-3">
        <dt className="text-xs text-muted">Favourite keys</dt>
        <dd className="font-mono">{taste.topKeys.map((k) => k.camelotKey).join(", ") || "None yet"}</dd>
      </div>
      <div className="rounded-(--radius-control) bg-raised p-3">
        <dt className="text-xs text-muted">Average energy</dt>
        <dd className="font-mono">{taste.avgEnergy.toFixed(2)}</dd>
      </div>
      <div className="rounded-(--radius-control) bg-raised p-3">
        <dt className="text-xs text-muted">Average mood</dt>
        <dd className="font-mono">{taste.avgValence.toFixed(2)}</dd>
      </div>
    </dl>
  );
}

function RecommendationsPanel() {
  const [recs, setRecs] = useState<Recommendations | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    fetchRecommendations(6, controller.signal).then(setRecs, () => !controller.signal.aborted && setFailed(true));
    return () => controller.abort();
  }, []);
  if (failed) return <p className="text-sm text-muted">Suggestions aren&apos;t available right now.</p>;
  if (!recs) return <p role="status" className="text-sm text-muted">Finding tracks you might like...</p>;
  if (recs.items.length === 0) return <p className="text-sm text-muted">No suggestions yet.</p>;
  return (
    <ul className="space-y-2">
      {recs.items.map((r) => (
        <li key={r.trackId} className="rounded-(--radius-control) bg-raised p-3">
          <p className="font-medium">{r.title} <span className="font-normal text-muted">· {r.artist}</span></p>
          <p className="text-sm text-muted">{r.reason.text}</p>
        </li>
      ))}
    </ul>
  );
}

export default function DashboardPage() {
  const user = useAuth((s) => s.user);
  const signOut = useAuth((s) => s.signOut);
  const navigate = useNavigate();
  const [state, setState] = useState<DashboardState>({ kind: "loading" });
  const [creating, setCreating] = useState(false);

  const load = useCallback(async () => {
    setState({ kind: "loading" });
    try {
      setState({ kind: "ready", data: await fetchDashboard() });
    } catch {
      setState({ kind: "error" });
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <main className="mx-auto max-w-3xl space-y-10 px-5 py-10">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="font-display text-sm text-violet">AI DJ Studio</p>
          <h1 className="font-display text-3xl font-semibold tracking-tight">
            Hi, {user?.displayName ?? "there"}
          </h1>
        </div>
        <button type="button" className={buttonSecondary} onClick={() => void signOut()}>
          Sign out
        </button>
      </header>

      <section aria-labelledby="live-heading" className="space-y-3">
        <h2 id="live-heading" className="text-sm font-medium text-muted">
          Your lounges
        </h2>
        {state.kind === "loading" && <Skeleton />}
        {state.kind === "error" && (
          <div role="alert" className="space-y-3 rounded-(--radius-panel) bg-surface p-5">
            <p>Couldn&apos;t load your lounges. Check your connection, then try again.</p>
            <button type="button" className={buttonSecondary} onClick={() => void load()}>
              Try again
            </button>
          </div>
        )}
        {state.kind === "ready" && state.data.activeLounges.length === 0 && (
          <p className="rounded-(--radius-panel) bg-surface p-5 text-muted">
            You&apos;re not in a lounge yet. Create one, or join with a code.
          </p>
        )}
        {state.kind === "ready" && state.data.activeLounges.length > 0 && (
          <ul className="space-y-3">
            {state.data.activeLounges.map((lounge) => (
              <li
                key={lounge.loungeId}
                className="flex flex-wrap items-center justify-between gap-3 rounded-(--radius-panel) bg-surface p-5"
              >
                <div>
                  <p className="font-medium">{lounge.vibeProfile}</p>
                  <p className="text-sm text-muted">
                    {roleLabel[lounge.loungeRole] ?? lounge.loungeRole} · {lounge.participantCount}{" "}
                    {lounge.participantCount === 1 ? "person" : "people"}
                  </p>
                </div>
                <Link to={`/lounge/${lounge.loungeId}`} className={`${buttonPrimary} inline-flex items-center`}>
                  Rejoin
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="start-heading" className="space-y-5 rounded-(--radius-panel) bg-surface p-5">
        <h2 id="start-heading" className="text-sm font-medium text-muted">
          Start listening
        </h2>
        <button type="button" className={buttonPrimary} onClick={() => setCreating(true)}>
          Create lounge
        </button>
        <JoinWithCode />
      </section>

      {state.kind === "ready" && state.data.pastLounges.length > 0 && (
        <section aria-labelledby="past-heading" className="space-y-3">
          <h2 id="past-heading" className="text-sm font-medium text-muted">
            Past lounges
          </h2>
          <ul className="space-y-2">
            {state.data.pastLounges.map((lounge) => (
              <li key={lounge.loungeId} className="flex justify-between gap-4 text-sm">
                <span>{lounge.vibeProfile}</span>
                <span className="flex gap-3 text-muted">
                  <Link to={`/lounges/${lounge.loungeId}/analytics`} className="text-violet underline">
                    Summary
                  </Link>
                  {formatDate(lounge.endedAt)}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby="taste-heading" className="space-y-3 rounded-(--radius-panel) bg-surface p-5">
        <h2 id="taste-heading" className="text-sm font-medium text-muted">Your taste</h2>
        {state.kind === "ready" ? <TastePanel taste={state.data.tasteProfile} /> : <p className="text-sm text-muted">Loading...</p>}
        <h3 className="pt-2 text-sm font-medium text-muted">Suggested for you</h3>
        <RecommendationsPanel />
      </section>

      {user?.role === "admin" && (
        <p>
          <Link to="/admin" className="text-sm text-violet underline">Admin tools</Link>
        </p>
      )}

      <StatusPanel />

      <CreateLoungeDialog
        open={creating}
        onClose={() => setCreating(false)}
        onCreated={(loungeId) => {
          setCreating(false);
          navigate(`/lounge/${loungeId}`);
        }}
      />
    </main>
  );
}
