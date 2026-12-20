import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router";

import {
  addTimelineEntry,
  createTrack,
  deleteTrack,
  issuePasswordReset,
  listTracks,
  removeTrackCover,
  replaceAcousticProfile,
  retrainRecommender,
  uploadTrackAudio,
  uploadTrackCover,
  type TimelineInput,
} from "../api/endpoints";
import { ApiError, mediaUrl } from "../api/http";
import type { PasswordResetIssued, Track } from "../api/types";
import { buttonPrimary, buttonSecondary, Field } from "../components/Field";
import StatusPanel from "../components/StatusPanel";
import { TrackCover } from "../components/tracks/TrackCover";
import { LogoMark } from "../motion/LogoMark";
import { Panel } from "../motion/Panel";
import { showToast } from "../motion/toast";
import { useAuth } from "../state/auth";
import { AudioPreview } from "./admin/AudioPreview";
import { MAX_COVER_BYTES, prepareCover } from "./admin/prepareCover";

const TYPES: TimelineInput["type"][] = ["sample_credit", "trivia", "glossary", "artist_bio"];
const TYPE_LABEL: Record<TimelineInput["type"], string> = {
  sample_credit: "Sample credit",
  trivia: "Trivia",
  glossary: "Glossary",
  artist_bio: "Artist bio",
};

const MAX_AUDIO_BYTES = 25 * 1024 * 1024;

function say(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

type Note = { ok: boolean; text: string } | null;

function FormMessage({ message }: { message: Note }) {
  if (!message) return null;
  return (
    <p role={message.ok ? "status" : "alert"} className={`rise-in text-sm ${message.ok ? "text-cyan" : "text-coral"}`}>
      {message.text}
    </p>
  );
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
      showToast(`Profile saved for ${track.title}`, "success");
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
        <FormMessage message={message} />
      </div>
    </form>
  );
}

function NewTrackForm({ onCreated }: { onCreated: (track: Track) => void }) {
  const blank = { title: "", artist: "", duration: "", bpm: "", key: "", energy: "", valence: "", bio: "" };
  const [values, setValues] = useState(blank);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const set = (name: keyof typeof blank) => (e: { target: { value: string } }) =>
    setValues((v) => ({ ...v, [name]: e.target.value }));

  async function create(event: FormEvent) {
    event.preventDefault();
    setMessage(null);
    setFieldErrors({});
    const durationSeconds = Number(values.duration);
    const acoustic = {
      bpm: Number(values.bpm),
      camelotKey: values.key.trim().toUpperCase(),
      energy: Number(values.energy),
      valence: Number(values.valence),
    };
    if (!values.duration.trim() || !Number.isInteger(durationSeconds)) {
      setFieldErrors({ durationSeconds: "Enter the length as a whole number of seconds." });
      return;
    }
    if ([values.bpm, values.energy, values.valence].some((v) => !v.trim()) || [acoustic.bpm, acoustic.energy, acoustic.valence].some((n) => !Number.isFinite(n))) {
      setMessage({ ok: false, text: "Tempo, energy and valence must be numbers." });
      return;
    }
    setBusy(true);
    try {
      const track = await createTrack({
        title: values.title.trim(),
        artist: values.artist.trim(),
        durationSeconds,
        acoustic,
        artistBio: values.bio.trim(),
      });
      onCreated(track);
      showToast(`Track created: ${track.title}`, "success");
      setValues(blank);
      setMessage({ ok: true, text: `Created ${track.title} (${track.trackId}). Add its audio below.` });
    } catch (error) {
      if (error instanceof ApiError) setFieldErrors(error.fields);
      setMessage({ ok: false, text: say(error, "Couldn't create the track. Try again.") });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void create(e)} noValidate className="grid grid-cols-2 gap-3 sm:grid-cols-5" aria-label="New track">
      <div className="col-span-2 sm:col-span-3">
        <Field label="Title" value={values.title} onChange={set("title")} maxLength={120} error={fieldErrors.title} />
      </div>
      <div className="col-span-2">
        <Field label="Artist" value={values.artist} onChange={set("artist")} maxLength={120} error={fieldErrors.artist} />
      </div>
      <Field label="Length (seconds)" inputMode="numeric" value={values.duration} onChange={set("duration")} hint="1 to 3600" error={fieldErrors.durationSeconds} />
      <Field label="BPM" inputMode="decimal" value={values.bpm} onChange={set("bpm")} error={fieldErrors["acoustic.bpm"]} />
      <Field label="Camelot key" value={values.key} onChange={set("key")} hint="1A to 12B" error={fieldErrors["acoustic.camelotKey"]} />
      <Field label="Energy" inputMode="decimal" value={values.energy} onChange={set("energy")} hint="0 to 1" error={fieldErrors["acoustic.energy"]} />
      <Field label="Valence" inputMode="decimal" value={values.valence} onChange={set("valence")} hint="0 to 1" error={fieldErrors["acoustic.valence"]} />
      <div className="col-span-full">
        <Field label="Artist bio (optional)" value={values.bio} onChange={set("bio")} maxLength={1000} error={fieldErrors.artistBio} />
      </div>
      <div className="col-span-full flex flex-wrap items-center gap-3">
        <button type="submit" className={buttonPrimary} disabled={busy}>Create track</button>
        <FormMessage message={message} />
      </div>
    </form>
  );
}

function AudioForm({ track, onUploaded }: { track: Track; onUploaded: (url: string) => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [round, setRound] = useState(0);
  const [busy, setBusy] = useState(false);
  const [fileError, setFileError] = useState<string | undefined>();
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  async function upload(event: FormEvent) {
    event.preventDefault();
    setMessage(null);
    setFileError(undefined);
    if (!file) {
      setFileError("Choose an audio file first.");
      return;
    }
    if (file.size > MAX_AUDIO_BYTES) {
      setFileError("That file is over 25 MB.");
      return;
    }
    setBusy(true);
    try {
      const saved = await uploadTrackAudio(track.trackId, file);
      onUploaded(saved.audioAssetUrl);
      showToast(`Audio uploaded for ${track.title}`, "success");
      setFile(null);
      setRound((n) => n + 1);
      setMessage({ ok: true, text: "Audio saved." });
    } catch (error) {
      if (error instanceof ApiError && error.fields.file) setFileError(error.fields.file);
      setMessage({ ok: false, text: say(error, "Couldn't upload the audio. Try again.") });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void upload(e)} noValidate className="space-y-3" aria-label={`Audio for ${track.title}`}>
      {track.audioAssetUrl ? (
        <div className="space-y-2">
          <p className="text-sm text-muted">Current audio: {track.audioAssetUrl}</p>
          <AudioPreview src={mediaUrl(track.audioAssetUrl)} seed={track.trackId} />
        </div>
      ) : (
        <p className="text-sm text-muted">No audio yet.</p>
      )}
      <Field
        key={round}
        label="Audio file"
        type="file"
        accept=".ogg,.wav,.mp3,audio/ogg,audio/wav,audio/mpeg"
        hint="WAV, OGG or MP3, up to 25 MB. A new file replaces the current one."
        error={fileError}
        onChange={(e) => setFile(e.target.files?.[0] ?? null)}
      />
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className={buttonSecondary} disabled={busy}>Upload audio</button>
        <FormMessage message={message} />
      </div>
    </form>
  );
}

function CoverForm({ track, onChanged }: { track: Track; onChanged: (url: string | null) => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [round, setRound] = useState(0);
  const [busy, setBusy] = useState(false);
  const [fileError, setFileError] = useState<string | undefined>();
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  async function upload(event: FormEvent) {
    event.preventDefault();
    setMessage(null);
    setFileError(undefined);
    if (!file) {
      setFileError("Choose an image first.");
      return;
    }
    setBusy(true);
    try {
      const ready = await prepareCover(file);
      if (ready.size > MAX_COVER_BYTES) {
        setFileError("That image is over 5 MB.");
        return;
      }
      const saved = await uploadTrackCover(track.trackId, ready);
      onChanged(saved.coverAssetUrl);
      showToast(`Cover saved for ${track.title}`, "success");
      setFile(null);
      setRound((n) => n + 1);
      setMessage({ ok: true, text: "Cover saved." });
    } catch (error) {
      if (error instanceof ApiError && error.fields.file) setFileError(error.fields.file);
      setMessage({ ok: false, text: say(error, "Couldn't upload the cover. Try again.") });
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setMessage(null);
    setBusy(true);
    try {
      await removeTrackCover(track.trackId);
      onChanged(null);
      showToast(`Cover removed from ${track.title}`, "info");
      setMessage({ ok: true, text: "Cover removed." });
    } catch (error) {
      setMessage({ ok: false, text: say(error, "Couldn't remove the cover. Try again.") });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void upload(e)} noValidate className="space-y-3" aria-label={`Cover for ${track.title}`}>
      <div className="flex flex-wrap items-center gap-4">
        <TrackCover trackId={track.trackId} coverUrl={track.coverAssetUrl} acoustic={track.acoustic} size={96} />
        <p className="text-sm text-muted">
          {track.coverAssetUrl ? "This track has an uploaded cover." : "Showing the built-in cover, or generated art if there is none."}
        </p>
      </div>
      <Field
        key={round}
        label="Cover image"
        type="file"
        accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp"
        hint="PNG, JPEG or WebP, up to 5 MB. It is cropped to a square and shrunk before it is sent. A new image replaces the current one."
        error={fileError}
        onChange={(e) => setFile(e.target.files?.[0] ?? null)}
      />
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className={buttonSecondary} disabled={busy}>Upload cover</button>
        {track.coverAssetUrl && (
          <button type="button" className={buttonSecondary} disabled={busy} onClick={() => void remove()}>Remove cover</button>
        )}
        <FormMessage message={message} />
      </div>
    </form>
  );
}

function DeleteTrackForm({ track, onDeleted }: { track: Track; onDeleted: (trackId: string) => void }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function remove() {
    setBusy(true);
    setProblem(null);
    try {
      const result = await deleteTrack(track.trackId);
      showToast(`Deleted ${track.title}`, "success");
      if (result.removedInteractions > 0) {
        showToast(`${result.removedInteractions} ${result.removedInteractions === 1 ? "like or play" : "likes and plays"} of it were removed too`, "info");
      }
      onDeleted(track.trackId);
    } catch (error) {
      setProblem(say(error, "Couldn't delete the track. Try again."));
      setAsking(false);
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3 border-t border-control pt-4" aria-label={`Delete ${track.title}`} role="group">
      {asking ? (
        <div role="alertdialog" aria-label="Confirm delete" className="pop-in space-y-3 rounded-(--radius-control) border border-coral p-3">
          <p className="text-sm">
            Delete <strong>{track.title}</strong>? Its notes, audio file and cover are removed, and so are the likes and plays people have of it. This can&apos;t be undone.
          </p>
          <div className="flex flex-wrap gap-3">
            <button type="button" className={`${buttonSecondary} border-coral text-coral`} disabled={busy} onClick={() => void remove()}>
              {busy ? "Deleting..." : "Yes, delete it"}
            </button>
            <button type="button" className={buttonSecondary} disabled={busy} onClick={() => setAsking(false)}>
              Keep it
            </button>
          </div>
        </div>
      ) : (
        <button type="button" className={`${buttonSecondary} border-coral text-coral`} onClick={() => { setProblem(null); setAsking(true); }}>
          Delete this track
        </button>
      )}
      {problem && <p role="alert" className="rise-in text-sm text-coral">{problem}</p>}
    </div>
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
      showToast(`Note added to ${track.title}`, "success");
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
        <FormMessage message={message} />
      </div>
    </form>
  );
}

function PasswordResetForm() {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Note>(null);
  const [issued, setIssued] = useState<{ link: string; expiresAt: string } | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setMessage(null);
    setIssued(null);
    setBusy(true);
    try {
      const result: PasswordResetIssued = await issuePasswordReset(email.trim());
      setIssued({ link: `${window.location.origin}${result.path}`, expiresAt: result.expiresAt });
    } catch (error) {
      setMessage({ ok: false, text: say(error, "Couldn't create the link.") });
    } finally {
      setBusy(false);
    }
  }

  async function copy(link: string) {
    try {
      await navigator.clipboard.writeText(link);
      showToast("Reset link copied", "success");
    } catch {
      setMessage({ ok: false, text: "Couldn't copy. Select the link and copy it by hand." });
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="space-y-3">
      <Field label="Account email" floating type="email" autoComplete="off" value={email} onChange={(e) => setEmail(e.target.value)} />
      <button type="submit" disabled={busy || !email.includes("@")} className={buttonSecondary}>
        {busy ? "Creating" : "Create reset link"}
      </button>
      <FormMessage message={message} />
      {issued && (
        <div className="space-y-2" role="status">
          <p className="text-sm">
            Send this link to the person. It works once and expires at {new Date(issued.expiresAt).toLocaleTimeString()}. Anyone who
            holds it can set that account&apos;s password, so share it privately.
          </p>
          <input
            readOnly
            aria-label="Reset link"
            value={issued.link}
            onFocus={(e) => e.currentTarget.select()}
            className="w-full rounded-(--radius-control) border border-control bg-transparent px-3 py-2 font-mono text-xs"
          />
          <button type="button" className={buttonSecondary} onClick={() => void copy(issued.link)}>
            Copy link
          </button>
        </div>
      )}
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
        <LogoMark size={44} idle={false} skip />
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
      if (result.status !== "already_running") showToast("Recommender retrain queued", "success");
    } catch (error) {
      setRetrain({ ok: false, text: say(error, "Couldn't start the retrain.") });
    }
  }

  return (
    <main className="mx-auto max-w-4xl space-y-8 px-5 py-10">
      <Link to="/" className="text-sm text-violet underline">← Dashboard</Link>
      <h1 className="font-display text-3xl font-semibold tracking-tight">Admin</h1>

      <Panel labelledBy="new-heading" className="space-y-4">
        <h2 id="new-heading" className="text-sm font-medium text-muted">New track</h2>
        <NewTrackForm
          onCreated={(created) => {
            setTracks((list) => [...(list ?? []).filter((t) => t.trackId !== created.trackId), created]);
            setSelected(created.trackId);
          }}
        />
      </Panel>

      <Panel labelledBy="tracks-heading" className="space-y-4">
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
                <p key={track.trackId} className="fade-in flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
                  <span>
                    {track.acoustic.bpm} BPM · {track.acoustic.camelotKey} · energy {track.acoustic.energy} · valence {track.acoustic.valence}
                  </span>
                  <Link to={`/tracks/${encodeURIComponent(track.trackId)}`} className="text-violet underline">
                    Open the track page
                  </Link>
                </p>
                <AcousticForm key={`a-${track.trackId}`} track={track} onSaved={(t) => setTracks((list) => list?.map((x) => (x.trackId === t.trackId ? t : x)) ?? null)} />
                <AudioForm
                  key={`u-${track.trackId}`}
                  track={track}
                  onUploaded={(url) => setTracks((list) => list?.map((x) => (x.trackId === track.trackId ? { ...x, audioAssetUrl: url } : x)) ?? null)}
                />
                <CoverForm
                  key={`c-${track.trackId}`}
                  track={track}
                  onChanged={(url) => setTracks((list) => list?.map((x) => (x.trackId === track.trackId ? { ...x, coverAssetUrl: url } : x)) ?? null)}
                />
                <TimelineForm key={`t-${track.trackId}`} track={track} />
                <DeleteTrackForm
                  key={`d-${track.trackId}`}
                  track={track}
                  onDeleted={(id) => {
                    setTracks((list) => list?.filter((x) => x.trackId !== id) ?? null);
                    setSelected("");
                  }}
                />
              </div>
            )}
          </>
        )}
      </Panel>

      <Panel labelledBy="reset-heading" className="space-y-3">
        <h2 id="reset-heading" className="text-sm font-medium text-muted">Password reset</h2>
        <p className="text-sm">Someone locked out? Create a one-time link for their account. Opening it signs them out everywhere and lets them choose a new password.</p>
        <PasswordResetForm />
      </Panel>

      <Panel labelledBy="rec-heading" className="space-y-3">
        <h2 id="rec-heading" className="text-sm font-medium text-muted">Recommender</h2>
        <p className="text-sm">Retrains on the latest listening history. It runs in the background and never interrupts a lounge.</p>
        <button type="button" className={buttonSecondary} onClick={() => void startRetrain()}>Retrain now</button>
        <FormMessage message={retrain} />
      </Panel>

      <StatusPanel />
    </main>
  );
}
