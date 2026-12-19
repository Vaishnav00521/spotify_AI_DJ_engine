import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router";

import { fetchDashboard, updateProfile } from "../api/endpoints";
import { ApiError } from "../api/http";
import type { Dashboard } from "../api/types";
import { buttonPrimary, buttonSecondary, Field } from "../components/Field";
import { MotionChoice } from "../components/MotionChoice";
import { TasteTiles } from "../components/TasteTiles";
import { Panel } from "../motion/Panel";
import { showToast } from "../motion/toast";
import { useAuth } from "../state/auth";
import { useLikes } from "../state/likes";
import { roleLabel } from "../room/roles";

export default function ProfilePage() {
  const user = useAuth((s) => s.user);
  const signOut = useAuth((s) => s.signOut);
  const [name, setName] = useState(user?.displayName ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | undefined>();
  const [saved, setSaved] = useState(false);
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const likedCount = useLikes((s) => Object.keys(s.liked).length);
  const likesReady = useLikes((s) => s.status === "ready");
  const loadLikes = useLikes((s) => s.load);

  useEffect(() => {
    const controller = new AbortController();
    void loadLikes();
    fetchDashboard().then(
      (d) => !controller.signal.aborted && setDashboard(d),
      () => undefined,
    );
    return () => controller.abort();
  }, [loadLikes]);

  if (!user) return null;
  const unchanged = name.trim() === user.displayName;

  async function save(event: FormEvent) {
    event.preventDefault();
    setError(undefined);
    setSaved(false);
    const next = name.trim();
    if (next.length < 1 || next.length > 40) {
      setError("Use 1 to 40 characters.");
      return;
    }
    setBusy(true);
    try {
      const updated = await updateProfile(next);
      useAuth.setState({ user: updated });
      setName(updated.displayName);
      setSaved(true);
      showToast(`Your name is now ${updated.displayName}`, "success");
    } catch (failure) {
      setError(failure instanceof ApiError ? (failure.fields.displayName ?? failure.message) : "Couldn't save. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto max-w-3xl space-y-6 px-5 py-10">
      <header className="space-y-1">
        <h1 className="font-display text-3xl font-semibold tracking-tight">Profile and settings</h1>
        <p className="text-muted">{user.email} · {roleLabel(user.role)}</p>
      </header>

      <Panel labelledBy="name-heading" className="space-y-4">
        <h2 id="name-heading" className="text-sm font-medium text-muted">Display name</h2>
        <form onSubmit={(e) => void save(e)} noValidate className="space-y-3">
          <Field label="Name shown to other people" value={name} onChange={(e) => { setName(e.target.value); setSaved(false); }} maxLength={40} error={error} hint="1 to 40 characters" />
          <div className="flex flex-wrap items-center gap-3">
            <button type="submit" className={buttonPrimary} disabled={busy || unchanged}>
              {busy ? "Saving..." : "Save name"}
            </button>
            {saved && <p role="status" className="rise-in text-sm text-cyan">Saved.</p>}
          </div>
        </form>
      </Panel>

      <Panel labelledBy="activity-heading" className="space-y-3">
        <h2 id="activity-heading" className="text-sm font-medium text-muted">Your activity</h2>
        <ul className="grid gap-2 sm:grid-cols-3">
          <li>
            <Link to="/liked" className="block rounded-(--radius-control) bg-raised p-3 hover:bg-surface">
              <span className="block text-xs text-muted">Liked tracks</span>
              <span className="font-display text-xl">{likesReady ? likedCount : "Open"}</span>
            </Link>
          </li>
          <li>
            <Link to="/" className="block rounded-(--radius-control) bg-raised p-3 hover:bg-surface">
              <span className="block text-xs text-muted">Live lounges</span>
              <span className="font-display text-xl">{dashboard ? dashboard.activeLounges.length : "Open"}</span>
            </Link>
          </li>
          <li>
            <Link to="/" className="block rounded-(--radius-control) bg-raised p-3 hover:bg-surface">
              <span className="block text-xs text-muted">Past lounges</span>
              <span className="font-display text-xl">{dashboard ? dashboard.pastLounges.length : "Open"}</span>
            </Link>
          </li>
        </ul>
      </Panel>

      {dashboard?.tasteProfile && (
        <Panel labelledBy="taste-heading" className="space-y-3">
          <h2 id="taste-heading" className="text-sm font-medium text-muted">Your taste</h2>
          <TasteTiles taste={dashboard.tasteProfile} />
        </Panel>
      )}

      <Panel labelledBy="motion-heading" className="space-y-3">
        <h2 id="motion-heading" className="sr-only">Motion</h2>
        <MotionChoice />
      </Panel>

      <div>
        <button type="button" className={buttonSecondary} onClick={() => void signOut()}>
          Sign out
        </button>
      </div>
    </main>
  );
}
