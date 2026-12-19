import { useState, type FormEvent } from "react";

import { updateLoungeSettings } from "../../api/endpoints";
import { ApiError } from "../../api/http";
import type { AiVerbosity, Lounge, LoungeSettingsPatch } from "../../api/types";
import { buttonPrimary, Field } from "../../components/Field";
import { showToast } from "../../motion/toast";
import { useRoom } from "../store";

const select = "min-h-11 w-full rounded-(--radius-control) border border-control bg-bg px-3 text-text";
const checkRow = "flex min-h-11 items-center gap-3 text-sm";

function whole(text: string): number {
  return /^\d+$/.test(text.trim()) ? Number(text) : Number.NaN;
}

export function settingsPatch(
  before: { vibe: string; max: number; tolerance: number; battles: boolean; chatter: AiVerbosity; approval: boolean },
  next: { vibe: string; max: string; tolerance: string; battles: boolean; chatter: AiVerbosity; approval: boolean },
): { patch: LoungeSettingsPatch; errors: Record<string, string> } {
  const patch: LoungeSettingsPatch = {};
  const errors: Record<string, string> = {};
  const vibe = next.vibe.trim();
  if (vibe.length < 1 || vibe.length > 60) errors.vibeProfile = "Use 1 to 60 characters.";
  else if (vibe !== before.vibe) patch.vibeProfile = vibe;
  const max = whole(next.max);
  if (!(max >= 2 && max <= 50)) errors.maxParticipants = "Enter a whole number from 2 to 50.";
  else if (max !== before.max) patch.maxParticipants = max;
  const tolerance = whole(next.tolerance);
  if (!(tolerance >= 1 && tolerance <= 8)) errors.bpmTolerancePct = "Enter a whole number from 1 to 8.";
  else if (tolerance !== before.tolerance) patch.bpmTolerancePct = tolerance;
  if (next.battles !== before.battles) patch.soundclashEnabled = next.battles;
  if (next.chatter !== before.chatter) patch.aiVerbosity = next.chatter;
  if (next.approval !== before.approval) patch.segueApprovalRequired = next.approval;
  return { patch, errors };
}

export function LoungeSettingsPanel({ lounge, onSaved }: { lounge: Lounge; onSaved: (lounge: Lounge) => void }) {
  const live = useRoom((s) => s.settings);
  const [vibe, setVibe] = useState(lounge.vibeProfile);
  const [max, setMax] = useState(String(lounge.maxParticipants));
  const [tolerance, setTolerance] = useState(String(live?.bpmTolerancePct ?? lounge.bpmTolerancePct));
  const [battles, setBattles] = useState(live?.soundclashEnabled ?? lounge.soundclashEnabled);
  const [chatter, setChatter] = useState<AiVerbosity>(live?.aiVerbosity ?? lounge.aiVerbosity);
  const [approval, setApproval] = useState(live?.segueApprovalRequired ?? lounge.segueApprovalRequired);
  const [saved, setSaved] = useState<Lounge>(lounge);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [general, setGeneral] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  const before = {
    vibe: saved.vibeProfile,
    max: saved.maxParticipants,
    tolerance: saved.bpmTolerancePct,
    battles: saved.soundclashEnabled,
    chatter: saved.aiVerbosity,
    approval: saved.segueApprovalRequired,
  };
  const { patch, errors: found } = settingsPatch(before, { vibe, max, tolerance, battles, chatter, approval });
  const nothing = Object.keys(patch).length === 0;
  const untouched = nothing && Object.keys(found).length === 0;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setDone(false);
    setGeneral(null);
    setErrors(found);
    if (Object.keys(found).length > 0 || nothing) return;
    setBusy(true);
    try {
      const updated = await updateLoungeSettings(lounge.loungeId, patch);
      setSaved(updated);
      onSaved(updated);
      setDone(true);
      showToast("Lounge settings saved", "success");
    } catch (error) {
      if (error instanceof ApiError) {
        setErrors(error.fields);
        setGeneral(error.message);
      } else setGeneral("Couldn't save the settings. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="unfold rounded-(--radius-panel) bg-surface p-5">
      <summary className="cursor-pointer list-none text-sm font-medium text-muted">
        <span aria-hidden="true" className="chevron mr-2">▸</span>
        Lounge settings
      </summary>
      <form onSubmit={(e) => void submit(e)} noValidate aria-label="Lounge settings" className="mt-4 space-y-4">
        <Field label="Lounge name" value={vibe} onChange={(e) => setVibe(e.target.value)} maxLength={60} error={errors.vibeProfile} />
        <div className="grid grid-cols-2 gap-3">
          <Field label="Max people" inputMode="numeric" value={max} onChange={(e) => setMax(e.target.value)} error={errors.maxParticipants} />
          <Field label="BPM tolerance (%)" inputMode="numeric" value={tolerance} onChange={(e) => setTolerance(e.target.value)} hint="1 to 8" error={errors.bpmTolerancePct} />
        </div>
        <div className="space-y-1.5">
          <label htmlFor="settings-chatter" className="block text-sm font-medium">AI DJ chatter</label>
          <select id="settings-chatter" value={chatter} onChange={(e) => setChatter(e.target.value as AiVerbosity)} className={select}>
            <option value="quiet">Quiet</option>
            <option value="normal">Normal</option>
            <option value="chatty">Chatty</option>
          </select>
        </div>
        <label className={checkRow}>
          <input type="checkbox" checked={battles} onChange={(e) => setBattles(e.target.checked)} className="h-5 w-5 accent-violet" />
          Allow Soundclash battles
        </label>
        <label className={checkRow}>
          <input type="checkbox" checked={approval} onChange={(e) => setApproval(e.target.checked)} className="h-5 w-5 accent-violet" />
          Ask me to approve the AI&apos;s next track
        </label>
        <p className="text-xs text-muted">Changes apply to everyone in the room straight away.</p>
        {general && <p role="alert" className="text-sm text-coral">{general}</p>}
        <div className="flex flex-wrap items-center gap-3">
          <button type="submit" className={buttonPrimary} disabled={busy || untouched}>
            {busy ? "Saving..." : "Save settings"}
          </button>
          {done && <p role="status" className="rise-in text-sm text-cyan">Saved.</p>}
        </div>
      </form>
    </details>
  );
}
