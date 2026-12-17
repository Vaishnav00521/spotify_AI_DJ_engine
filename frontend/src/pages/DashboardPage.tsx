import { useCallback, useEffect, useMemo, useState, type CSSProperties, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { fetchDashboard, fetchRecommendations } from "../api/endpoints";
import type { Dashboard, Recommendations, TasteProfile } from "../api/types";
import CreateLoungeDialog from "../components/CreateLoungeDialog";
import { buttonPrimary, buttonSecondary, Field } from "../components/Field";
import StatusPanel from "../components/StatusPanel";
import { AnimatedNumber } from "../motion/AnimatedNumber";
import { EmptyRecord } from "../motion/EmptyRecord";
import { Equaliser } from "../motion/Equaliser";
import { Panel } from "../motion/Panel";
import { useRise } from "../motion/rise";
import { Skeleton } from "../motion/Skeleton";
import { SplitText } from "../motion/SplitText";
import { useAuth } from "../state/auth";
import { partOfDay, REASON_LABEL, REASON_TEXT, REASON_TONE } from "./dashboard";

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

function DashboardSkeleton() {
  return (
    <div role="status" aria-label="Loading your lounges" className="space-y-3">
      <Skeleton className="h-20 rounded-(--radius-panel)" />
      <Skeleton className="h-20 rounded-(--radius-panel)" />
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
  const rise = useRise();
  if (!taste) {
    return (
      <p className="text-sm text-muted">
        Listen to a few tracks and your taste profile appears here.
      </p>
    );
  }
  return (
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      <div {...rise(0)} className={`rounded-(--radius-control) bg-raised p-3 ${rise(0).className ?? ""}`}>
        <dt className="text-xs text-muted">Usual tempo</dt>
        <dd className="font-mono">{taste.bpmRange.min} to {taste.bpmRange.max} BPM</dd>
      </div>
      <div {...rise(1)} className={`rounded-(--radius-control) bg-raised p-3 ${rise(1).className ?? ""}`}>
        <dt className="text-xs text-muted">Favourite keys</dt>
        <dd className="font-mono">{taste.topKeys.map((k) => k.camelotKey).join(", ") || "None yet"}</dd>
      </div>
      <div {...rise(2)} className={`rounded-(--radius-control) bg-raised p-3 ${rise(2).className ?? ""}`}>
        <dt className="text-xs text-muted">Average energy</dt>
        <dd className="font-mono"><AnimatedNumber value={taste.avgEnergy} digits={2} /></dd>
      </div>
      <div {...rise(3)} className={`rounded-(--radius-control) bg-raised p-3 ${rise(3).className ?? ""}`}>
        <dt className="text-xs text-muted">Average mood</dt>
        <dd className="font-mono"><AnimatedNumber value={taste.avgValence} digits={2} /></dd>
      </div>
    </dl>
  );
}

function RecommendationsPanel() {
  const [recs, setRecs] = useState<Recommendations | null>(null);
  const [failed, setFailed] = useState(false);
  const slide = useRise(0, "x");
  useEffect(() => {
    const controller = new AbortController();
    fetchRecommendations(6, controller.signal).then(setRecs, () => !controller.signal.aborted && setFailed(true));
    return () => controller.abort();
  }, []);
  if (failed) return <p className="text-sm text-muted">Suggestions aren&apos;t available right now.</p>;
  if (!recs) return <p role="status" className="text-sm text-muted">Finding tracks you might like...</p>;
  if (recs.items.length === 0) {
    return (
      <div className="flex items-center gap-4">
        <EmptyRecord size={56} />
        <p className="text-sm text-muted">No suggestions yet.</p>
      </div>
    );
  }
  return (
    <ul className="space-y-2">
      {recs.items.map((r, i) => (
        <li
          key={r.trackId}
          {...slide(i)}
          className={`tone-card rounded-(--radius-control) bg-raised p-3 ${slide(i).className ?? ""}`}
          style={{ ...slide(i).style, "--tone": REASON_TONE[r.reason.type] } as CSSProperties}
        >
          <p className="font-medium">{r.title} <span className="font-normal text-muted">· {r.artist}</span></p>
          <p className="text-sm text-muted">{r.reason.text}</p>
          <p className={`mt-1 text-xs font-medium ${REASON_TEXT[r.reason.type]}`}>{REASON_LABEL[r.reason.type]}</p>
        </li>
      ))}
    </ul>
  );
}

export default function DashboardPage() {
  const user = useAuth((s) => s.user);
  const navigate = useNavigate();
  const [state, setState] = useState<DashboardState>({ kind: "loading" });
  const [creating, setCreating] = useState(false);
  const rise = useRise();
  const greeting = useMemo(() => partOfDay(new Date().getHours()), []);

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
      <header className="space-y-1">
        <p {...rise(0)} className={`text-sm text-muted ${rise(0).className ?? ""}`}>{greeting}</p>
        <h1 className="font-display text-3xl font-semibold tracking-tight">
          <SplitText text={`Hi, ${user?.displayName ?? "there"}`} />
        </h1>
      </header>

      <section aria-labelledby="live-heading" className="space-y-3">
        <h2 id="live-heading" className="text-sm font-medium text-muted">
          Your lounges
        </h2>
        {state.kind === "loading" && <DashboardSkeleton />}
        {state.kind === "error" && (
          <div role="alert" className="space-y-3 rounded-(--radius-panel) bg-surface p-5">
            <p>Couldn&apos;t load your lounges. Check your connection, then try again.</p>
            <button type="button" className={buttonSecondary} onClick={() => void load()}>
              Try again
            </button>
          </div>
        )}
        {state.kind === "ready" && state.data.activeLounges.length === 0 && (
          <div className="flex items-center gap-5 rounded-(--radius-panel) bg-surface p-5">
            <EmptyRecord />
            <p className="text-muted">You&apos;re not in a lounge yet. Create one, or join with a code.</p>
          </div>
        )}
        {state.kind === "ready" && state.data.activeLounges.length > 0 && (
          <ul className="space-y-3">
            {state.data.activeLounges.map((lounge, i) => (
              <li
                key={lounge.loungeId}
                {...rise(i)}
                className={`card-lift flex flex-wrap items-center justify-between gap-3 rounded-(--radius-panel) bg-surface p-5 ${rise(i).className ?? ""}`}
              >
                <div>
                  <p className="flex items-center gap-3 font-medium">
                    {lounge.vibeProfile}
                    <Equaliser moving={false} bars={4} bpm={124} className="h-4" />
                  </p>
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

      <Panel labelledBy="start-heading" className="space-y-5">
        <h2 id="start-heading" className="text-sm font-medium text-muted">
          Start listening
        </h2>
        <button type="button" className={buttonPrimary} onClick={() => setCreating(true)}>
          Create lounge
        </button>
        <JoinWithCode />
      </Panel>

      {state.kind === "ready" && state.data.pastLounges.length > 0 && (
        <section aria-labelledby="past-heading" className="space-y-3">
          <h2 id="past-heading" className="text-sm font-medium text-muted">
            Past lounges
          </h2>
          <ul className="space-y-2">
            {state.data.pastLounges.map((lounge, i) => (
              <li key={lounge.loungeId} {...rise(i)} className={`flex justify-between gap-4 text-sm ${rise(i).className ?? ""}`}>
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

      <Panel labelledBy="taste-heading" className="space-y-3">
        <h2 id="taste-heading" className="text-sm font-medium text-muted">Your taste</h2>
        {state.kind === "ready" ? <TastePanel taste={state.data.tasteProfile} /> : <p className="text-sm text-muted">Loading...</p>}
        <h3 className="pt-2 text-sm font-medium text-muted">Suggested for you</h3>
        <RecommendationsPanel />
      </Panel>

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
