import { useEffect, useMemo, useRef, useState } from "react";
import { PhotoBanner } from "../components/PhotoBanner";
import { useSearchParams } from "react-router";

import { searchTracks, type TrackQuery } from "../api/endpoints";
import type { Track } from "../api/types";
import { buttonSecondary, Field } from "../components/Field";
import { TrackCard } from "../components/tracks/TrackCard";
import { Panel } from "../motion/Panel";
import { Skeleton } from "../motion/Skeleton";
import { ALL_KEYS, hasFilters, libraryHref, parseLibraryQuery } from "./library";

const PAGE = 24;

type State =
  | { kind: "loading" }
  | { kind: "ready"; items: Track[]; next: string | null; more: boolean }
  | { kind: "error" };

function numberInput(value: number | undefined): string {
  return value === undefined ? "" : String(value);
}

export default function LibraryPage() {
  const [params, setParams] = useSearchParams();
  const query = useMemo(() => parseLibraryQuery(params), [params]);
  const [text, setText] = useState(query.q ?? "");
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const apply = useRef<(next: TrackQuery) => void>(() => undefined);
  apply.current = (next) => setParams(new URLSearchParams(libraryHref(next).split("?")[1] ?? ""), { replace: true });

  useEffect(() => {
    setText(query.q ?? "");
  }, [query.q]);

  useEffect(() => {
    if (text.trim() === (query.q ?? "")) return;
    const timer = window.setTimeout(() => {
      const { q: _drop, ...rest } = query;
      apply.current(text.trim() ? { ...rest, q: text.trim() } : rest);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [text, query]);

  useEffect(() => {
    const controller = new AbortController();
    setState({ kind: "loading" });
    searchTracks({ ...query, limit: PAGE }, controller.signal).then(
      (page) => setState({ kind: "ready", items: page.items, next: page.nextCursor, more: false }),
      () => !controller.signal.aborted && setState({ kind: "error" }),
    );
    return () => controller.abort();
  }, [query, attempt]);

  async function loadMore() {
    if (state.kind !== "ready" || !state.next) return;
    const { items, next } = state;
    setState({ kind: "ready", items, next, more: true });
    try {
      const page = await searchTracks({ ...query, limit: PAGE, cursor: next });
      setState({ kind: "ready", items: [...items, ...page.items], next: page.nextCursor, more: false });
    } catch {
      setState({ kind: "ready", items, next, more: false });
    }
  }

  const toggleKey = (key: string) => {
    const keys = query.keys ?? [];
    const next = keys.includes(key) ? keys.filter((k) => k !== key) : [...keys, key];
    const { keys: _old, ...rest } = query;
    apply.current(next.length > 0 ? { ...rest, keys: next } : rest);
  };
  const numeric = (name: "bpmMin" | "bpmMax" | "energyMin" | "energyMax") => (event: { target: { value: string } }) => {
    const { [name]: _old, ...rest } = query;
    const value = event.target.value.trim();
    apply.current(value === "" || !Number.isFinite(Number(value)) ? rest : { ...rest, [name]: Number(value) });
  };

  return (
    <main className="mx-auto max-w-4xl space-y-6 px-5 py-10">
      <PhotoBanner as="header" name="library" className="space-y-1 p-6">
        <h1 className="font-display text-3xl font-semibold tracking-tight">Library</h1>
        <p className="text-muted">Every track in the catalogue. Open one to play it, read its notes, or start a lounge from it.</p>
      </PhotoBanner>

      <Panel labelledBy="filters-heading" className="space-y-4">
        <h2 id="filters-heading" className="text-sm font-medium text-muted">Search and filter</h2>
        <Field label="Search by title or artist" type="search" value={text} onChange={(e) => setText(e.target.value)} maxLength={100} />
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <Field label="Tempo from (BPM)" inputMode="numeric" value={numberInput(query.bpmMin)} onChange={numeric("bpmMin")} />
          <Field label="Tempo to (BPM)" inputMode="numeric" value={numberInput(query.bpmMax)} onChange={numeric("bpmMax")} />
          <Field label="Energy from (0 to 1)" inputMode="decimal" value={numberInput(query.energyMin)} onChange={numeric("energyMin")} />
          <Field label="Energy to (0 to 1)" inputMode="decimal" value={numberInput(query.energyMax)} onChange={numeric("energyMax")} />
        </div>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">Key (Camelot)</legend>
          <div className="flex flex-wrap gap-1.5">
            {ALL_KEYS.map((key) => {
              const on = query.keys?.includes(key) === true;
              return (
                <button
                  key={key}
                  type="button"
                  aria-pressed={on}
                  onClick={() => toggleKey(key)}
                  className={`min-h-11 min-w-11 rounded-(--radius-control) border px-2 font-mono text-sm transition-colors ${on ? "border-violet bg-violet text-bg" : "border-control hover:bg-raised"}`}
                >
                  {key}
                </button>
              );
            })}
          </div>
        </fieldset>
        {hasFilters(query) && (
          <button type="button" className={buttonSecondary} onClick={() => apply.current({})}>
            Clear all filters
          </button>
        )}
      </Panel>

      <section aria-labelledby="results-heading" className="space-y-3">
        <h2 id="results-heading" className="text-sm font-medium text-muted">
          {state.kind === "ready" ? `${state.items.length}${state.next ? "+" : ""} ${state.items.length === 1 ? "track" : "tracks"}` : "Tracks"}
        </h2>
        {state.kind === "loading" && (
          <div role="status" aria-label="Loading tracks" className="space-y-2">
            {Array.from({ length: 5 }, (_, i) => (
              <Skeleton key={i} className="h-[4.5rem] rounded-(--radius-control)" />
            ))}
          </div>
        )}
        {state.kind === "error" && (
          <div role="alert" className="space-y-3 rounded-(--radius-panel) bg-surface p-5">
            <p>Couldn&apos;t load the tracks.</p>
            <button type="button" className={buttonSecondary} onClick={() => setAttempt((n) => n + 1)}>
              Try again
            </button>
          </div>
        )}
        {state.kind === "ready" && state.items.length === 0 && (
          <div className="space-y-3 rounded-(--radius-panel) bg-surface p-5">
            <p>No track matches these filters.</p>
            {hasFilters(query) && (
              <button type="button" className={buttonSecondary} onClick={() => apply.current({})}>
                Clear all filters
              </button>
            )}
          </div>
        )}
        {state.kind === "ready" && state.items.length > 0 && (
          <ul className="space-y-2">
            {state.items.map((track, index) => (
              <TrackCard key={track.trackId} track={track} index={index} />
            ))}
          </ul>
        )}
        {state.kind === "ready" && state.next && (
          <button type="button" className={buttonSecondary} onClick={() => void loadMore()} disabled={state.more}>
            {state.more ? "Loading..." : "Load more tracks"}
          </button>
        )}
      </section>
    </main>
  );
}
