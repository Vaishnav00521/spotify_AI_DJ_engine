import { useEffect, useState } from "react";

const settled = new Map<string, boolean>();
const pending = new Map<string, Promise<boolean>>();

export function coverSrc(trackId: string): string {
  return `/covers/${encodeURIComponent(trackId)}.webp`;
}

export function tinySrc(trackId: string): string {
  return `/covers/tiny/${encodeURIComponent(trackId)}.webp`;
}

export function resetCoverCache(): void {
  settled.clear();
  pending.clear();
}

export function rememberCover(trackId: string, available: boolean | null): void {
  if (available === null) {
    settled.delete(trackId);
    pending.delete(trackId);
  } else {
    settled.set(trackId, available);
  }
}

export function loadCover(trackId: string): Promise<boolean> {
  const known = settled.get(trackId);
  if (known !== undefined) return Promise.resolve(known);
  const running = pending.get(trackId);
  if (running) return running;
  const attempt = new Promise<boolean>((resolve) => {
    const image = new Image();
    image.onload = () => resolve(true);
    image.onerror = () => resolve(false);
    image.src = coverSrc(trackId);
  }).then((available) => {
    settled.set(trackId, available);
    pending.delete(trackId);
    return available;
  });
  pending.set(trackId, attempt);
  return attempt;
}

export function useCover(trackId: string | undefined): string | null {
  const [available, setAvailable] = useState<boolean>(trackId ? (settled.get(trackId) ?? false) : false);
  useEffect(() => {
    if (!trackId) {
      setAvailable(false);
      return;
    }
    let live = true;
    const known = settled.get(trackId);
    if (known !== undefined) setAvailable(known);
    else {
      setAvailable(false);
      void loadCover(trackId).then((ok) => {
        if (live) setAvailable(ok);
      });
    }
    return () => {
      live = false;
    };
  }, [trackId]);
  return trackId && available ? coverSrc(trackId) : null;
}
