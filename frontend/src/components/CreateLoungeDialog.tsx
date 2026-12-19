import { useEffect, useRef, useState, type FormEvent } from "react";

import { createLounge, listTracks } from "../api/endpoints";
import { ApiError } from "../api/http";
import type { AiVerbosity, CreateLoungeRequest, Track } from "../api/types";
import { buttonPrimary, buttonSecondary, Field } from "./Field";
import { useMotionLevel } from "../motion/level";
import { Skeleton } from "../motion/Skeleton";

const CLOSE_MS = 170;

interface Props {
  open: boolean;
  seedTrackId?: string;
  onClose: () => void;
  onCreated: (loungeId: string) => void;
}

type Errors = Record<string, string>;
type TrackState =
  | { kind: "loading" }
  | { kind: "ready"; tracks: Track[] }
  | { kind: "error" };

const select =
  "min-h-11 w-full rounded-(--radius-control) border border-control bg-bg px-3 text-text";
const checkRow = "flex min-h-11 items-center gap-3 text-sm";

function whole(text: string): number {
  return /^\d+$/.test(text.trim()) ? Number(text) : Number.NaN;
}

export default function CreateLoungeDialog({ open, seedTrackId: preferred, onClose, onCreated }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [tracks, setTracks] = useState<TrackState>({ kind: "loading" });
  const [seedTrackId, setSeedTrackId] = useState("");
  const [vibe, setVibe] = useState("High-Energy EDM");
  const [maxParticipants, setMaxParticipants] = useState("40");
  const [tolerance, setTolerance] = useState("8");
  const [soundclash, setSoundclash] = useState(true);
  const [verbosity, setVerbosity] = useState<AiVerbosity>("normal");
  const [approval, setApproval] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const [general, setGeneral] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const level = useMotionLevel();
  useEffect(() => {
    const el = dialog.current;
    if (!el) return;
    if (open) {
      el.removeAttribute("data-closing");
      if (!el.open) el.showModal();
      return;
    }
    if (!el.open) return;
    if (level !== "full") {
      el.close();
      return;
    }
    el.setAttribute("data-closing", "true");
    const timer = window.setTimeout(() => {
      el.removeAttribute("data-closing");
      el.close();
    }, CLOSE_MS);
    return () => window.clearTimeout(timer);
  }, [open, level]);

  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    setTracks({ kind: "loading" });
    listTracks(100, controller.signal)
      .then((page) => {
        setTracks({ kind: "ready", tracks: page.items });
        setSeedTrackId((current) => preferred ?? (current || page.items[0]?.trackId || ""));
      })
      .catch(() => {
        if (!controller.signal.aborted) setTracks({ kind: "error" });
      });
    return () => controller.abort();
  }, [open, attempt, preferred]);

  function validate(): Errors {
    const next: Errors = {};
    if (!seedTrackId) next.seedTrackId = "Choose a track to start with.";
    const vibeText = vibe.trim();
    if (vibeText.length < 1 || vibeText.length > 60) next.vibeProfile = "Use 1 to 60 characters.";
    const max = whole(maxParticipants);
    if (!(max >= 2 && max <= 50)) next.maxParticipants = "Enter a whole number from 2 to 50.";
    const tol = whole(tolerance);
    if (!(tol >= 1 && tol <= 8)) next.bpmTolerancePct = "Enter a whole number from 1 to 8.";
    return next;
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const next = validate();
    setErrors(next);
    setGeneral(null);
    if (Object.keys(next).length > 0) return;

    const body: CreateLoungeRequest = {
      seedTrackId,
      vibeProfile: vibe.trim(),
      maxParticipants: Number(maxParticipants),
      bpmTolerancePct: Number(tolerance),
      soundclashEnabled: soundclash,
      aiVerbosity: verbosity,
      segueApprovalRequired: approval,
    };
    setBusy(true);
    try {
      const created = await createLounge(body);
      onCreated(created.loungeId);
    } catch (error) {
      if (error instanceof ApiError && Object.keys(error.fields).length > 0) {
        setErrors(error.fields);
      } else {
        setGeneral(error instanceof ApiError ? error.message : "Something went wrong. Try again.");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      onCancel={(event) => {
        if (level !== "full") return;
        event.preventDefault();
        onClose();
      }}
      aria-labelledby="create-lounge-title"
      className="m-auto w-[min(32rem,calc(100vw-2rem))] rounded-(--radius-panel) border border-border bg-surface p-0 text-text backdrop:bg-black/60"
    >
      <form onSubmit={onSubmit} noValidate className="space-y-4 p-6">
        <h2 id="create-lounge-title" className="font-display text-xl font-semibold">
          Create a lounge
        </h2>

        <div className="space-y-1.5">
          <label htmlFor="seed-track" className="block text-sm font-medium">
            Seed track
          </label>
          {tracks.kind === "loading" && (
            <Skeleton className="h-11 rounded" role="status" aria-label="Loading tracks" />
          )}
          {tracks.kind === "error" && (
            <div role="alert" className="space-y-2 text-sm">
              <p>Couldn&apos;t load the track list.</p>
              <button type="button" className={buttonSecondary} onClick={() => setAttempt((n) => n + 1)}>
                Try again
              </button>
            </div>
          )}
          {tracks.kind === "ready" && (
            <select
              id="seed-track"
              value={seedTrackId}
              onChange={(e) => setSeedTrackId(e.target.value)}
              aria-invalid={errors.seedTrackId ? true : undefined}
              className={select}
            >
              {tracks.tracks.map((t) => (
                <option key={t.trackId} value={t.trackId}>
                  {t.title} — {t.artist} · {t.acoustic.bpm} BPM · {t.acoustic.camelotKey}
                </option>
              ))}
            </select>
          )}
          {errors.seedTrackId && (
            <p role="alert" className="text-sm text-coral">
              {errors.seedTrackId}
            </p>
          )}
        </div>

        <Field
          label="Vibe"
          value={vibe}
          onChange={(e) => setVibe(e.target.value)}
          error={errors.vibeProfile}
        />
        <div className="grid grid-cols-2 gap-4">
          <Field
            label="Max people"
            inputMode="numeric"
            value={maxParticipants}
            onChange={(e) => setMaxParticipants(e.target.value)}
            error={errors.maxParticipants}
          />
          <Field
            label="BPM tolerance (%)"
            inputMode="numeric"
            value={tolerance}
            onChange={(e) => setTolerance(e.target.value)}
            error={errors.bpmTolerancePct}
            hint="8% is the widest allowed."
          />
        </div>

        <div className="space-y-1.5">
          <label htmlFor="ai-verbosity" className="block text-sm font-medium">
            AI DJ chatter
          </label>
          <select
            id="ai-verbosity"
            value={verbosity}
            onChange={(e) => setVerbosity(e.target.value as AiVerbosity)}
            className={select}
          >
            <option value="quiet">Quiet</option>
            <option value="normal">Normal</option>
            <option value="chatty">Chatty</option>
          </select>
        </div>

        <label className={checkRow}>
          <input type="checkbox" checked={soundclash} onChange={(e) => setSoundclash(e.target.checked)} />
          Allow Soundclash battles
        </label>
        <label className={checkRow}>
          <input type="checkbox" checked={approval} onChange={(e) => setApproval(e.target.checked)} />
          Ask me to approve the AI&apos;s next track
        </label>

        {general && (
          <p role="alert" className="text-sm text-coral">
            {general}
          </p>
        )}
        <div className="flex justify-end gap-3 pt-2">
          <button type="button" className={buttonSecondary} onClick={onClose}>
            Cancel
          </button>
          <button type="submit" disabled={busy || tracks.kind !== "ready"} className={buttonPrimary}>
            {busy ? "Creating…" : "Create lounge"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
