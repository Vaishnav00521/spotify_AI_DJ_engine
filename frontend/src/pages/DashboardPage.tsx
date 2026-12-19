import { useCallback, useEffect, useState, type CSSProperties, type FormEvent } from "react";
import { PhotoBanner } from "../components/PhotoBanner";
import { Link, useNavigate } from "react-router";

import { fetchDashboard, fetchRecommendations } from "../api/endpoints";
import { ApiError } from "../api/http";
import type { Dashboard } from "../api/types";
import { buttonPrimary, buttonSecondary, Field } from "../components/Field";
import { TasteTiles } from "../components/TasteTiles";
import { TrackCard } from "../components/tracks/TrackCard";
import { EmptyRecord } from "../motion/EmptyRecord";
import { Panel } from "../motion/Panel";
import { useRise } from "../motion/rise";
import { Skeleton } from "../motion/Skeleton";
import { SplitText } from "../motion/SplitText";
import { showToast } from "../motion/toast";
import { useAuth } from "../state/auth";
import { useStartLounge } from "../state/startLounge";
import { REASON_LABEL, REASON_TEXT, REASON_TONE, summarySentence } from "./dashboard";
import { libraryHref } from "./library";
import { runItBack } from "./runItBack";
import { resolveSuggestions, type Suggestion } from "./suggestions";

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

const FIRST_PAGE = 6;
const MORE_PAGE = 24;

type SuggestionState = { kind: "loading" } | { kind: "failed" } | { kind: "ready"; items: Suggestion[]; asked: number };

function RecommendationsPanel() {
  const [state, setState] = useState<SuggestionState>({ kind: "loading" });
  const [asked, setAsked] = useState(FIRST_PAGE);
  const slide = useRise(0, "x");
  useEffect(() => {
    const controller = new AbortController();
    fetchRecommendations(asked, controller.signal).then(
      async (recs) => {
        const items = await resolveSuggestions(recs.items, controller.signal);
        if (!controller.signal.aborted) setState({ kind: "ready", items, asked });
      },
      () => !controller.signal.aborted && setState({ kind: "failed" }),
    );
    return () => controller.abort();
  }, [asked]);
  if (state.kind === "failed") return <p className="text-sm text-muted">Suggestions aren&apos;t available right now.</p>;
  if (state.kind === "loading") return <p role="status" className="text-sm text-muted">Finding tracks you might like...</p>;
  if (state.items.length === 0) {
    return (
      <div className="flex items-center gap-4">
        <EmptyRecord size={56} />
        <p className="text-sm text-muted">
          No suggestions yet. <Link to="/library" className="text-violet underline">Browse the library</Link> and like a few tracks.
        </p>
      </div>
    );
  }
  return (
    <div className="space-y-3">
      <ul className="space-y-2">
        {state.items.map(({ rec, track }, i) => (
          <TrackCard
            key={rec.trackId}
            track={track}
            className={`tone-card ${slide(i).className ?? ""}`}
            style={{ ...slide(i).style, "--tone": REASON_TONE[rec.reason.type] } as CSSProperties}
          >
            <p className="mt-1 text-sm text-muted">{rec.reason.text}</p>
            <p className={`mt-1 text-xs font-medium ${REASON_TEXT[rec.reason.type]}`}>{REASON_LABEL[rec.reason.type]}</p>
          </TrackCard>
        ))}
      </ul>
      <div className="flex flex-wrap gap-3">
        {state.asked < MORE_PAGE && state.items.length >= Math.min(state.asked, FIRST_PAGE) && (
          <button type="button" className={buttonSecondary} onClick={() => setAsked(MORE_PAGE)}>
            Show more suggestions
          </button>
        )}
        <Link to="/library" className={`${buttonSecondary} inline-flex items-center`}>
          Browse the whole library
        </Link>
      </div>
    </div>
  );
}

function PastLounge({ lounge, index }: { lounge: Dashboard["pastLounges"][number]; index: number }) {
  const rise = useRise();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  async function again() {
    setBusy(true);
    setProblem(null);
    try {
      const id = await runItBack(lounge.loungeId);
      showToast(`Started a new lounge like ${lounge.vibeProfile}`, "success");
      navigate(`/lounge/${id}?new=1`);
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : "Couldn't start it again. Try again.");
      setBusy(false);
    }
  }
  return (
    <li {...rise(index)} className={`space-y-1 text-sm ${rise(index).className ?? ""}`}>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <span>{lounge.vibeProfile}</span>
        <span className="flex flex-wrap items-center gap-3 text-muted">
          <Link to={`/lounges/${lounge.loungeId}/analytics`} className="text-violet underline">
            Summary
          </Link>
          <button type="button" className="min-h-11 text-violet underline disabled:opacity-60" disabled={busy} onClick={() => void again()} aria-label={`Run back ${lounge.vibeProfile}`}>
            {busy ? "Starting..." : "Run it back"}
          </button>
          {formatDate(lounge.endedAt)}
        </span>
      </div>
      {problem && <p role="alert" className="text-coral">{problem}</p>}
    </li>
  );
}

export default function DashboardPage() {
  const user = useAuth((s) => s.user);
  const [state, setState] = useState<DashboardState>({ kind: "loading" });
  const openCreate = useStartLounge((s) => s.open);
  const rise = useRise();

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
      <PhotoBanner as="header" name="dashboard" className="space-y-1 p-6">
        <h1 className="font-display text-3xl font-semibold tracking-tight">
          <SplitText text={`Hi, ${user?.displayName ?? "there"}`} />
        </h1>
        {state.kind === "ready" && (
          <p className="text-sm text-muted">{summarySentence(state.data.activeLounges.length, state.data.pastLounges.length)}</p>
        )}
      </PhotoBanner>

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
                className={`card-lift relative flex flex-wrap items-center justify-between gap-3 rounded-(--radius-panel) bg-surface p-5 ${rise(i).className ?? ""}`}
              >
                <div>
                  <p className="font-medium">{lounge.vibeProfile}</p>
                  <p className="text-sm text-muted">
                    {roleLabel[lounge.loungeRole] ?? lounge.loungeRole} · {lounge.participantCount}{" "}
                    {lounge.participantCount === 1 ? "person" : "people"}
                  </p>
                </div>
                <Link
                  to={`/lounge/${lounge.loungeId}`}
                  className={`${buttonPrimary} inline-flex items-center after:absolute after:inset-0 after:rounded-(--radius-panel) after:content-['']`}
                >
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
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" className={buttonPrimary} onClick={() => openCreate()}>
            Create lounge
          </button>
          <Link to="/library" className={`${buttonSecondary} inline-flex items-center`}>
            Pick the first track in the library
          </Link>
        </div>
        <JoinWithCode />
      </Panel>

      {state.kind === "ready" && state.data.pastLounges.length > 0 && (
        <section aria-labelledby="past-heading" className="space-y-3">
          <h2 id="past-heading" className="text-sm font-medium text-muted">
            Past lounges
          </h2>
          <ul className="space-y-2">
            {state.data.pastLounges.map((lounge, i) => (
              <PastLounge key={lounge.loungeId} lounge={lounge} index={i} />
            ))}
          </ul>
        </section>
      )}

      <Panel labelledBy="taste-heading" className="space-y-3">
        <h2 id="taste-heading" className="text-sm font-medium text-muted">Your taste</h2>
        {state.kind !== "ready" ? (
          <p className="text-sm text-muted">Loading...</p>
        ) : state.data.tasteProfile ? (
          <TasteTiles taste={state.data.tasteProfile} />
        ) : (
          <p className="text-sm text-muted">
            Listen to a few tracks and your taste profile appears here. <Link to={libraryHref({})} className="text-violet underline">Browse the library</Link> to start.
          </p>
        )}
        <h3 className="pt-2 text-sm font-medium text-muted">Suggested for you</h3>
        <RecommendationsPanel />
      </Panel>
    </main>
  );
}
