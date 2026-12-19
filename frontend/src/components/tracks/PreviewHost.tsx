import { useEffect, useRef } from "react";
import { useLocation } from "react-router";

import { mediaUrl } from "../../api/http";
import { usePreview } from "../../state/preview";

export function PreviewHost() {
  const current = usePreview((s) => s.current);
  const stop = usePreview((s) => s.stop);
  const audio = useRef<HTMLAudioElement>(null);
  const { pathname } = useLocation();

  useEffect(() => {
    const element = audio.current;
    if (!element) return;
    if (!current) {
      element.pause();
      element.removeAttribute("src");
      return;
    }
    element.src = mediaUrl(current.audioAssetUrl);
    const started = element.play();
    if (started && typeof started.catch === "function") started.catch(() => stop());
  }, [current, stop]);

  useEffect(() => {
    if (pathname.startsWith("/lounge/")) stop();
  }, [pathname, stop]);

  return <audio ref={audio} preload="none" onEnded={stop} onError={stop} className="hidden" />;
}
