import { useEffect, useMemo, useRef, useState } from "react";

import { playedBars, WAVE_BARS, waveformBars } from "./waveform";

export function AudioPreview({ src, seed }: { src: string; seed: string }) {
  const ref = useRef<HTMLAudioElement>(null);
  const [progress, setProgress] = useState(0);
  const bars = useMemo(() => waveformBars(seed), [seed]);
  const played = playedBars(progress, WAVE_BARS);

  useEffect(() => {
    const audio = ref.current;
    if (!audio) return;
    const update = () => setProgress(audio.duration > 0 ? audio.currentTime / audio.duration : 0);
    const reset = () => setProgress(0);
    audio.addEventListener("timeupdate", update);
    audio.addEventListener("seeked", update);
    audio.addEventListener("ended", reset);
    return () => {
      audio.removeEventListener("timeupdate", update);
      audio.removeEventListener("seeked", update);
      audio.removeEventListener("ended", reset);
    };
  }, [src]);

  return (
    <div className="space-y-2">
      <div aria-hidden="true" data-testid="waveform" data-played={played} className="flex h-10 items-center gap-0.5">
        {bars.map((height, index) => (
          <span key={index} className={`w-full rounded-full transition-colors duration-150 ${index < played ? "bg-violet" : "bg-raised"}`} style={{ height: `${height}%` }} />
        ))}
      </div>
      <audio ref={ref} controls preload="none" src={src} className="w-full rounded-full focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan" />
    </div>
  );
}
