import { useEffect, useState } from "react";

import { mediaUrl } from "../../api/http";

const settled = new Map<string, boolean>();
const pending = new Map<string, Promise<boolean>>();

export function coverSrc(trackId: string): string {
  return `/covers/${encodeURIComponent(trackId)}.webp`;
}

export function tinySrc(trackId: string): string {
  return `/covers/tiny/${encodeURIComponent(trackId)}.webp`;
}

export function coverAddress(trackId: string, coverUrl?: string | null): string {
  return coverUrl ? mediaUrl(coverUrl) : coverSrc(trackId);
}

export function resetCoverCache(): void {
  settled.clear();
  pending.clear();
}

export function rememberCover(key: string, available: boolean | null): void {
  if (available === null) {
    settled.delete(key);
    pending.delete(key);
  } else {
    settled.set(key, available);
  }
}

export function loadCover(trackId: string, coverUrl?: string | null): Promise<boolean> {
  const key = coverUrl ? mediaUrl(coverUrl) : trackId;
  const known = settled.get(key);
  if (known !== undefined) return Promise.resolve(known);
  const running = pending.get(key);
  if (running) return running;
  const attempt = new Promise<boolean>((resolve) => {
    const image = new Image();
    image.onload = () => resolve(true);
    image.onerror = () => resolve(false);
    image.src = coverAddress(trackId, coverUrl);
  }).then((available) => {
    settled.set(key, available);
    pending.delete(key);
    return available;
  });
  pending.set(key, attempt);
  return attempt;
}

export function useCover(trackId: string | undefined, coverUrl?: string | null): string | null {
  const key = trackId ? (coverUrl ? mediaUrl(coverUrl) : trackId) : "";
  const [available, setAvailable] = useState<boolean>(trackId ? (settled.get(key) ?? false) : false);
  useEffect(() => {
    if (!trackId) {
      setAvailable(false);
      return;
    }
    let live = true;
    const known = settled.get(key);
    if (known !== undefined) setAvailable(known);
    else {
      setAvailable(false);
      void loadCover(trackId, coverUrl).then((ok) => {
        if (live) setAvailable(ok);
      });
    }
    return () => {
      live = false;
    };
  }, [trackId, coverUrl, key]);
  return trackId && available ? coverAddress(trackId, coverUrl) : null;
}
