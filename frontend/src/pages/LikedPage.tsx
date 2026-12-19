import { useEffect, useState } from "react";
import { PhotoBanner } from "../components/PhotoBanner";
import { Link } from "react-router";

import { fetchLikes } from "../api/endpoints";
import type { Track } from "../api/types";
import { buttonSecondary } from "../components/Field";
import { TrackCard } from "../components/tracks/TrackCard";
import { Skeleton } from "../motion/Skeleton";
import { useLikes } from "../state/likes";

type State = { kind: "loading" } | { kind: "ready"; items: Track[] } | { kind: "error" };

export default function LikedPage() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const liked = useLikes((s) => s.liked);

  useEffect(() => {
    const controller = new AbortController();
    setState({ kind: "loading" });
    fetchLikes(controller.signal).then(
      (page) => {
        useLikes.setState({ liked: Object.fromEntries(page.items.map((t) => [t.trackId, true as const])), status: "ready" });
        setState({ kind: "ready", items: page.items });
      },
      () => !controller.signal.aborted && setState({ kind: "error" }),
    );
    return () => controller.abort();
  }, [attempt]);

  const shown = state.kind === "ready" ? state.items.filter((t) => liked[t.trackId] === true) : [];

  return (
    <main className="mx-auto max-w-4xl space-y-6 px-5 py-10">
      <header className="space-y-1">
        <h1 className="font-display text-3xl font-semibold tracking-tight">Liked tracks</h1>
        <p className="text-muted">Tracks you have liked, here or in a lounge. They also help shape your suggestions.</p>
      </header>
      {state.kind === "loading" && (
        <div role="status" aria-label="Loading your likes" className="space-y-2">
          <Skeleton className="h-[4.5rem] rounded-(--radius-control)" />
          <Skeleton className="h-[4.5rem] rounded-(--radius-control)" />
        </div>
      )}
      {state.kind === "error" && (
        <div role="alert" className="space-y-3 rounded-(--radius-panel) bg-surface p-5">
          <p>Couldn&apos;t load your liked tracks.</p>
          <button type="button" className={buttonSecondary} onClick={() => setAttempt((n) => n + 1)}>
            Try again
          </button>
        </div>
      )}
      {state.kind === "ready" && shown.length === 0 && (
        <PhotoBanner name="empty" className="space-y-3 bg-surface p-5">
          <p>You haven&apos;t liked any tracks yet.</p>
          <Link to="/library" className={`${buttonSecondary} inline-flex items-center`}>
            Browse the library
          </Link>
        </PhotoBanner>
      )}
      {shown.length > 0 && (
        <ul className="space-y-2">
          {shown.map((track, index) => (
            <TrackCard key={track.trackId} track={track} index={index} />
          ))}
        </ul>
      )}
    </main>
  );
}
