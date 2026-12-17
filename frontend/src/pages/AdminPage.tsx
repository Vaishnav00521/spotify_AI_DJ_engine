import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router";

import { addTimelineEntry, listTracks, replaceAcousticProfile, retrainRecommender, type TimelineInput } from "../api/endpoints";
import { ApiError } from "../api/http";
import type { Track } from "../api/types";
import { buttonPrimary, buttonSecondary, Field } from "../components/Field";
import { useAuth } from "../state/auth";

const TYPES: TimelineInput["type"][] = ["sample_credit", "trivia", "glossary", "artist_bio"];
const TYPE_LABEL: Record<TimelineInput["type"], string> = {
  sample_credit: "Sample credit",
  trivia: "Trivia",
  glossary: "Glossary",
  artist_bio: "Artist bio",
};

function say(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

function AcousticForm({ track, onSaved }: { track: Track; onSaved: (t: Track) => void }) {
  const [bpm, setBpm] = useState(String(track.acoustic.bpm));
  const [key, setKey] = useState(track.acoustic.camelotKey);
  const [energy, setEnergy] = useState(String(track.acoustic.energy));
  const [valence, setValence] = useState(String(track.acoustic.valence));
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  async function save(event: FormEvent) {
    event.preventDefault();
    setMessage(null);
    setFieldErrors({});
    const next = { bpm: Number(bpm), camelotKey: key.trim().toUpperCase(), energy: Number(energy), valence: Number(valence) };
    if ([next.bpm, next.energy, next.valence].some((n) => !Number.isFinite(n))) {
      setMessage({ ok: false, text: "Tempo, energy and valence must be numbers." });
      return;
    }
    try {
      const saved = await replaceAcousticProfile(track.trackId, next);
      onSaved({ ...track, acoustic: saved });
      setMessage({ ok: true, text: "Saved." });
    } catch (error) {
      if (error instanceof ApiError) setFieldErrors(error.fields);
      setMessage({ ok: false, text: say(error, "Couldn't save. Try again.") });
    }
  }

  return (
    <form onSubmit={(e) => void save(e)} noValidate className="grid grid-cols-2 gap-3 sm:grid-cols-4" aria-label={`Acoustic profile for ${track.title}`}>
      <Field label="BPM" inputMode="decimal" value={bpm} onChange={(e) => setBpm(e.target.value)} error={fieldErrors.bpm} />
      <Field label="Camelot key" value={key} onChange={(e) => setKey(e.target.value)} hint="1A to 12B" error={fieldErrors.camelotKey} />
      <Field label="Energy" inputMode="decimal" value={energy} onChange={(e) => setEnergy(e.target.value)} hint="0 to 1" error={fieldErrors.energy} />
      <Field label="Valence" inputMode="decimal" value={valence} onChange={(e) => setValence(e.target.value)} hint="0 to 1" error={fieldErrors.valence} />
      <div className="col-span-full flex flex-wrap items-center gap-3">
        <button type="submit" className={buttonPrimary}>Save profile</button>
        {message && <p role={message.ok ? "status" : "alert"} className={message.ok ? "text-sm text-cyan" : "text-sm text-coral"}>{message.text}</p>}
      </div>
    </form>
  );
}

function TimelineForm({ track }: { track: Track }) {
  const [ts, setTs] = useState("0");
  const [type, setType] = useState<TimelineInput["type"]>("trivia");
  const [text, setText] = useState("");
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  async function add(event: FormEvent) {
    event.preventDefault();
    setMessage(null);
    const seconds = Number(ts);
    if (!Number.isInteger(seconds) || seconds < 0 || seconds > track.durationSeconds) {
      setMessage({ ok: false, text: `The time must be a whole number of seconds from 0 to ${track.durationSeconds}.` });
      return;
    }
    if (!text.trim()) {
      setMessage({ ok: false, text: "Write the note first." });
      return;
    }
    try {
      await addTimelineEntry(track.trackId, { ts: seconds, type, text: text.trim() });
      setText("");
      setMessage({ ok: true, text: "Note added." });
    } catch (error) {
      setMessage({ ok: false, text: say(error, "Couldn't add the note. Try again.") });
    }
  }

  return (
    <form onSubmit={(e) => void add(e)} noValidate className="space-y-3" aria-label={`Add a note to ${track.title}`}>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-[8rem_12rem_1fr]">
        <Field label="At (seconds)" inputMode="numeric" value={ts} onChange={(e) => setTs(e.target.value)} />
        <div className="space-y-1.5">
          <label className="block text-sm font-medium" htmlFor={`type-${track.trackId}`}>Type</label>
          <select
            id={`type-${track.trackId}`}
            value={type}
            onChange={(e) => setType(e.target.value as TimelineInput["type"])}
            className="min-h-11 w-full rounded-(--radius-control) border border-control bg-bg px-3"
          >
            {TYPES.map((t) => (
              <option key={t} value={t}>{TYPE_LABEL[t]}</option>
            ))}
          </select>
        </div>
        <Field label="Note" value={text} onChange={(e) => setText(e.target.value)} maxLength={500} />
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className={buttonSecondary}>Add note</button>
        {message && <p role={message.ok ? "status" : "alert"} className={message.ok ? "text-sm text-cyan" : "text-sm text-coral"}>{message.text}</p>}
      </div>
    </form>
  );
}

export default function AdminPage() {
  const user = useAuth((s) => s.user);
  const [tracks, setTracks] = useState<Track[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [selected, setSelected] = useState<string>("");
  const [retrain, setRetrain] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    if (user?.role !== "admin") return;
    const controller = new AbortController();
    listTracks(100, controller.signal).then(
      (page) => setTracks(page.items),
      () => !controller.signal.aborted && setFailed(true),
    );
    return () => controller.abort();
  }, [user?.role]);

  if (user?.role !== "admin") {
    return (
      <main className="mx-auto max-w-md space-y-4 px-5 py-16">
        <h1 className="font-display text-2xl font-semibold">Admins only</h1>
        <p role="alert">You don&apos;t have access to this page.</p>
        <Link to="/" className={`${buttonSecondary} inline-flex items-center`}>Back to the dashboard</Link>
      </main>
    );
  }

  const track = tracks?.find((t) => t.trackId === selected);

  async function startRetrain() {
    setRetrain(null);
    try {
      const result = await retrainRecommender();
      setRetrain({ ok: true, text: result.status === "already_running" ? "A retrain is already running." : "Retraining started. New suggestions appear when it finishes." });
    } catch (error) {
      setRetrain({ ok: false, text: say(error, "Couldn't start the retrain.") });
    }
  }

  return (
    <main className="mx-auto max-w-4xl space-y-8 px-5 py-10">
      <Link to="/" className="text-sm text-violet underline">← Dashboard</Link>
      <h1 className="font-display text-3xl font-semibold tracking-tight">Admin</h1>

      <section aria-labelledby="tracks-heading" className="space-y-4 rounded-(--radius-panel) bg-surface p-5">
        <h2 id="tracks-heading" className="text-sm font-medium text-muted">Tracks</h2>
        {failed && <p role="alert" className="text-coral">Couldn&apos;t load the tracks.</p>}
        {!tracks && !failed && <p role="status">Loading tracks...</p>}
        {tracks && (
          <>
            <div className="space-y-1.5">
              <label htmlFor="admin-track" className="block text-sm font-medium">Track</label>
              <select
                id="admin-track"
                value={selected}
                onChange={(e) => setSelected(e.target.value)}
                className="min-h-11 w-full rounded-(--radius-control) border border-control bg-bg px-3"
              >
                <option value="">Choose a track</option>
                {tracks.map((t) => (
                  <option key={t.trackId} value={t.trackId}>
                    {t.title} - {t.artist}
                  </option>
                ))}
              </select>
            </div>
            {track && (
              <div className="space-y-6">
                <p className="text-sm text-muted">
                  {track.acoustic.bpm} BPM · {track.acoustic.camelotKey} · energy {track.acoustic.energy} · valence {track.acoustic.valence}
                </p>
                <AcousticForm key={`a-${track.trackId}`} track={track} onSaved={(t) => setTracks((list) => list?.map((x) => (x.trackId === t.trackId ? t : x)) ?? null)} />
                <TimelineForm key={`t-${track.trackId}`} track={track} />
              </div>
            )}
          </>
        )}
      </section>

      <section aria-labelledby="rec-heading" className="space-y-3 rounded-(--radius-panel) bg-surface p-5">
        <h2 id="rec-heading" className="text-sm font-medium text-muted">Recommender</h2>
        <p className="text-sm">Retrains on the latest listening history. It runs in the background and never interrupts a lounge.</p>
        <button type="button" className={buttonSecondary} onClick={() => void startRetrain()}>Retrain now</button>
        {retrain && <p role={retrain.ok ? "status" : "alert"} className={retrain.ok ? "text-sm text-cyan" : "text-sm text-coral"}>{retrain.text}</p>}
      </section>
    </main>
  );
}
