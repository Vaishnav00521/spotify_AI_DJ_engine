import { useMemo } from "react";

import { useRoom } from "../room/store";
import { expectedPosition } from "../room/sync";

export const FAST_TEMPO_BPM = 160;

export interface BeatFrame {
  phase: number;
  index: number;
  bar: number;
  pulse: number;
}

export interface BeatSource {
  bpm: number;
  energy: number;
  valence: number;
  frame: (nowMs: number) => BeatFrame;
}

export function flashBpm(bpm: number): number {
  return bpm > FAST_TEMPO_BPM ? bpm / 2 : bpm;
}

export function beatPhase(positionSeconds: number, bpm: number): number {
  const beats = (positionSeconds * bpm) / 60;
  return beats - Math.floor(beats);
}

export function beatIndex(positionSeconds: number, bpm: number): number {
  return Math.floor((positionSeconds * bpm) / 60);
}

export function pulseCurve(phase: number): number {
  return Math.exp(-phase * 5);
}

export function beatFrame(positionSeconds: number, bpm: number): BeatFrame {
  const rate = flashBpm(bpm);
  const index = beatIndex(positionSeconds, rate);
  const phase = beatPhase(positionSeconds, rate);
  return { phase, index, bar: ((index % 4) + 4) % 4, pulse: pulseCurve(phase) };
}

export function freeBeat(bpm: number, energy = 0.7, valence = 0.6): BeatSource {
  return { bpm, energy, valence, frame: (nowMs) => beatFrame(nowMs / 1000, bpm) };
}

export function useBeatSource(): BeatSource | null {
  const nowPlaying = useRoom((s) => s.nowPlaying);
  const track = useRoom((s) => (s.nowPlaying ? s.tracks[s.nowPlaying.trackId] : undefined));
  const offset = useRoom((s) => s.clockOffsetMs);
  const live = useRoom((s) => s.connection === "live");

  return useMemo(() => {
    if (!nowPlaying || !track || !live || nowPlaying.phase === "awaiting_selection") return null;
    const { bpm, energy, valence } = track.acoustic;
    return {
      bpm,
      energy,
      valence,
      frame: (nowMs) => beatFrame(expectedPosition(nowPlaying, nowMs, offset), bpm),
    };
  }, [nowPlaying, track, offset, live]);
}
