import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";

import {
  fetchCompatible,
  fetchDashboard,
  fetchTrack,
  fetchTrackProfile,
} from "../api/endpoints";
import { ApiError } from "../api/http";
import type { ActiveLounge, CompatibleTrack, TimelineItem, TrackDetail } from "../api/types";
import { buttonPrimary, buttonSecondary } from "../components/Field";
import { LikeButton, PlayButton } from "../components/tracks/TrackActions";
import { TrackCard } from "../components/tracks/TrackCard";
import { Panel } from "../motion/Panel";
import { Skeleton } from "../motion/Skeleton";
import { AmbientCover } from "../components/tracks/AmbientCover";
import { CoverArt } from "../room/ui/CoverArt";
import { usePreview } from "../state/preview";
import { useStartLounge } from "../state/startLounge";
import { aroundBpm, aroundEnergy, formatClock, libraryHref } from "./library";

const NOTE_LABEL: Record<TimelineItem["type"], string> = {
  sample_credit: "Sample credit",
  trivia: "Trivia",
  glossary: "Glossary",
  artist_bio: "Artist bio",
};

const RELATION_WORDS: Record<CompatibleTrack["keyRelation"], string> = {
  identical: "same key",
  adjacent: "neighbouring key",
  relative: "relative major or minor",
};

const TEMPO_WORDS: Record<CompatibleTrack["bpmRelation"], string> = {
  same: "tempo",
  half_time: "half-time tempo",
  double_time: "double-time tempo",
};

export function compatibleDetail(track: CompatibleTrack): string {
  return `${RELATION_WORDS[track.keyRelation]}, ${track.bpmDeltaPct}% off in ${TEMPO_WORDS[track.bpmRelation]}`;
}

const chip =
  "inline-flex min-h-11 items-center rounded-(--radius-control) bg-raised px-3 font-mono text-sm transition-colors hover:bg-surface";

type Load<T> = { kind: "loading" } | { kind: "ready"; value: T } | { kind: "error" };

const SHOWN_LOUNGES = 4;

function SendToLounge({ trackId, title }: { trackId: string; title: string }) {
  const [lounges, setLounges] = useState<Load<ActiveLounge[]>>({ kind: "loading" });
  const [all, setAll] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    fetchDashboard().then(
      (d) => !controller.signal.aborted && setLounges({ kind: "ready", value: d.activeLounges }),
      () => !controller.signal.aborted && setLounges({ kind: "error" }),
    );
    return () => controller.abort();
  }, []);
  if (lounges.kind === "loading") return <Skeleton className="h-11 w-64 rounded" role="status" aria-label="Looking for your lounges" />;
  if (lounges.kind === "error") return <p className="text-sm text-muted">Couldn&apos;t load your lounges.</p>;
  if (lounges.value.length === 0) return <p className="text-sm text-muted">You are not in a lounge right now. Start one with this track.</p>;
  const hidden = Math.max(0, lounges.value.length - SHOWN_LOUNGES);
  const visible = all ? lounges.value : lounges.value.slice(0, SHOWN_LOUNGES);
  return (
    <div className="space-y-2">
    <ul className="space-y-2">
      {visible.map((lounge) => {
        const canQueue = lounge.loungeRole !== "listener";
        const param = canQueue ? "add" : "challenge";
        return (
          <li key={lounge.loungeId} className="flex flex-wrap items-center justify-between gap-3 rounded-(--radius-control) bg-raised p-3">
            <span className="min-w-0">
              <span className="block truncate font-medium">{lounge.vibeProfile}</span>
              <span className="text-sm text-muted">{canQueue ? "You can queue tracks here" : "Listeners can challenge with a track"}</span>
            </span>
            <Link
              to={`/lounge/${encodeURIComponent(lounge.loungeId)}?${param}=${encodeURIComponent(trackId)}`}
              aria-label={`${canQueue ? "Add" : "Challenge with"} ${title} ${canQueue ? "to the queue in" : "in"} ${lounge.vibeProfile}`}
              className={buttonSecondary + " inline-flex items-center"}
            >
              {canQueue ? "Add to queue" : "Challenge with it"}
            </Link>
          </li>
        );
      })}
    </ul>
    {hidden > 0 && (
      <button type="button" className={buttonSecondary} onClick={() => setAll((v) => !v)} aria-expanded={all}>
        {all ? "Show fewer lounges" : `Show ${hidden} more ${hidden === 1 ? "lounge" : "lounges"}`}
      </button>
    )}
    </div>
  );
}

function Notes({ notes }: { notes: Load<TimelineItem[]> }) {
  if (notes.kind === "loading") return <Skeleton className="h-16 rounded-(--radius-control)" role="status" aria-label="Loading the notes" />;
  if (notes.kind === "error") return <p className="text-sm text-muted">Couldn&apos;t load the notes.</p>;
  if (notes.value.length === 0) return <p className="text-sm text-muted">No notes have been written for this track yet.</p>;
  return (
    <ol className="space-y-2">
      {notes.value.map((note) => (
        <li key={note.id} className="flex gap-3 rounded-(--radius-control) bg-raised p-3 text-sm">
          <span className="w-10 shrink-0 font-mono text-muted">{formatClock(note.ts)}</span>
          <span className="space-y-0.5">
            <span className="block text-xs font-medium text-cyan">{NOTE_LABEL[note.type]}</span>
            <span className="block">{note.text}</span>
          </span>
        </li>
      ))}
    </ol>
  );
}

export default function TrackPage() {
  const { id = "" } = useParams();
  const [track, setTrack] = useState<Load<TrackDetail> | { kind: "missing" }>({ kind: "loading" });
  const [notes, setNotes] = useState<Load<TimelineItem[]>>({ kind: "loading" });
  const [mixes, setMixes] = useState<Load<CompatibleTrack[]>>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const playing = usePreview((s) => s.current?.trackId === id);
  const startLounge = useStartLounge((s) => s.open);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    setTrack({ kind: "loading" });
    setNotes({ kind: "loading" });
    setMixes({ kind: "loading" });
    fetchTrack(id, signal).then(
      (value) => setTrack({ kind: "ready", value }),
      (error: unknown) => {
        if (signal.aborted) return;
        setTrack(error instanceof ApiError && error.status === 404 ? { kind: "missing" } : { kind: "error" });
      },
    );
    fetchTrackProfile(id, signal).then(
      (profile) => setNotes({ kind: "ready", value: profile.timeline }),
      () => !signal.aborted && setNotes({ kind: "error" }),
    );
    fetchCompatible(id, 12, signal).then(
      (page) => setMixes({ kind: "ready", value: page.items }),
      () => !signal.aborted && setMixes({ kind: "error" }),
    );
    return () => controller.abort();
  }, [id, attempt]);

  if (track.kind === "loading") {
    return (
      <main role="status" aria-label="Loading the track" className="mx-auto max-w-3xl space-y-4 px-5 py-10">
        <Skeleton className="h-9 w-64 rounded" />
        <Skeleton className="h-40 rounded-(--radius-panel)" />
      </main>
    );
  }
  if (track.kind === "missing" || track.kind === "error") {
    return (
      <main className="mx-auto max-w-md space-y-4 px-5 py-16">
        <h1 className="font-display text-2xl font-semibold">{track.kind === "missing" ? "No such track" : "Can't open this track"}</h1>
        <p role="alert">{track.kind === "missing" ? "That track doesn't exist in the library." : "Something went wrong loading the track."}</p>
        <div className="flex gap-3">
          {track.kind === "error" && (
            <button type="button" className={buttonSecondary} onClick={() => setAttempt((n) => n + 1)}>
              Try again
            </button>
          )}
          <Link to="/library" className={`${buttonSecondary} inline-flex items-center`}>
            Back to the library
          </Link>
        </div>
      </main>
    );
  }

  const t = track.value;
  const a = t.acoustic;
  return (
    <main className="mx-auto max-w-4xl space-y-6 px-5 py-10">
      <Link to="/library" className="text-sm text-violet underline">← Library</Link>

      <header className="relative isolate flex flex-wrap items-center gap-6 overflow-hidden rounded-(--radius-panel) p-5">
        <AmbientCover trackId={t.trackId} coverUrl={t.coverAssetUrl} />
        <CoverArt track={a} trackId={t.trackId} coverUrl={t.coverAssetUrl} playing={playing} />
        <div className="min-w-0 grow space-y-3">
          <div>
            <h1 className="font-display text-3xl font-semibold tracking-tight">{t.title}</h1>
            <p className="text-muted">
              <Link to={libraryHref({ q: t.artist })} className="underline">{t.artist}</Link> · {formatClock(t.durationSeconds)}
            </p>
          </div>
          <ul aria-label="Track details" className="flex flex-wrap gap-2">
            <li>
              <Link to={libraryHref(aroundBpm(a.bpm))} className={chip} aria-label={`${a.bpm} BPM. Find tracks around this tempo`}>
                {a.bpm} BPM
              </Link>
            </li>
            <li>
              <Link to={libraryHref({ keys: [a.camelotKey] })} className={chip} aria-label={`Key ${a.camelotKey}. Find tracks in this key`}>
                Key {a.camelotKey}
              </Link>
            </li>
            <li>
              <Link to={libraryHref(aroundEnergy(a.energy))} className={chip} aria-label={`Energy ${a.energy}. Find tracks with similar energy`}>
                Energy {a.energy}
              </Link>
            </li>
          </ul>
          <div className="flex flex-wrap items-center gap-2">
            <PlayButton track={t} />
            <LikeButton track={t} />
            <button type="button" className={buttonPrimary} onClick={() => startLounge(t.trackId)}>
              Start a lounge with this track
            </button>
          </div>
          {!t.audioAssetUrl && <p className="text-sm text-muted">This track has no audio file yet, so it can&apos;t be played here.</p>}
        </div>
      </header>

      <Panel labelledBy="lounge-heading" className="space-y-3">
        <h2 id="lounge-heading" className="text-sm font-medium text-muted">Send it to a lounge</h2>
        <SendToLounge trackId={t.trackId} title={t.title} />
      </Panel>

      {t.artistBio && (
        <Panel labelledBy="bio-heading" className="space-y-2">
          <h2 id="bio-heading" className="text-sm font-medium text-muted">About {t.artist}</h2>
          <p>{t.artistBio}</p>
        </Panel>
      )}

      <Panel labelledBy="notes-heading" className="space-y-3">
        <h2 id="notes-heading" className="text-sm font-medium text-muted">Notes</h2>
        <p className="text-sm text-muted">The AI DJ draws on these when it talks about this track.</p>
        <Notes notes={notes} />
      </Panel>

      <Panel labelledBy="mix-heading" className="space-y-3">
        <h2 id="mix-heading" className="text-sm font-medium text-muted">Mixes well with</h2>
        <p className="text-sm text-muted">Tracks the AI DJ is allowed to play after this one: within 8% in tempo, and a key that matches, neighbours or is relative.</p>
        {mixes.kind === "loading" && <Skeleton className="h-20 rounded-(--radius-control)" role="status" aria-label="Finding tracks that mix well" />}
        {mixes.kind === "error" && <p className="text-sm text-muted">Couldn&apos;t load the matching tracks.</p>}
        {mixes.kind === "ready" && mixes.value.length === 0 && <p className="text-sm text-muted">No track in the library fits after this one.</p>}
        {mixes.kind === "ready" && mixes.value.length > 0 && (
          <ul className="space-y-2">
            {mixes.value.map((m, index) => (
              <TrackCard key={m.trackId} track={m} index={index}>
                <p className="text-xs text-cyan">{compatibleDetail(m)}</p>
              </TrackCard>
            ))}
          </ul>
        )}
      </Panel>
    </main>
  );
}
