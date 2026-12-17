import { useCallback, useEffect, useRef, useState } from "react";

import { expectedPosition, needsSeek } from "./sync";
import { useRoom } from "./store";

const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export function useSyncedAudio() {
  const nowPlaying = useRoom((s) => s.nowPlaying);
  const audioUrl = useRoom((s) => (s.nowPlaying ? (s.tracks[s.nowPlaying.trackId]?.audioUrl ?? null) : null));
  const offset = useRoom((s) => s.clockOffsetMs);
  const ref = useRef<HTMLAudioElement | null>(null);
  const [enabled, setEnabled] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const startedAt = nowPlaying?.startedAt ?? null;
  const trackId = nowPlaying?.trackId ?? null;

  const syncNow = useCallback(() => {
    const audio = ref.current;
    const np = useRoom.getState().nowPlaying;
    if (!audio || !np) return;
    const want = expectedPosition(np, Date.now(), useRoom.getState().clockOffsetMs);
    if (needsSeek(audio.currentTime, want)) audio.currentTime = want;
  }, []);

  useEffect(() => {
    const audio = ref.current;
    if (!audio) return;
    if (!audioUrl) {
      audio.removeAttribute("src");
      return;
    }
    audio.src = new URL(audioUrl, API_URL).href;
    audio.load();
    syncNow();
    if (enabled) audio.play().then(() => setBlocked(false), () => setBlocked(true));
  }, [trackId, startedAt, audioUrl, enabled, syncNow]);

  useEffect(() => {
    if (!enabled) return;
    const timer = setInterval(syncNow, 500);
    return () => clearInterval(timer);
  }, [enabled, syncNow, offset]);

  const enable = useCallback(() => {
    setEnabled(true);
    const audio = ref.current;
    if (!audio) return;
    syncNow();
    audio.play().then(() => setBlocked(false), () => setBlocked(true));
  }, [syncNow]);

  return { ref, enabled, blocked, hasAudio: audioUrl !== null, enable };
}
