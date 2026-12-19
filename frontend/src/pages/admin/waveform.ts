export const WAVE_BARS = 56;

function hash(text: string): number {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function generator(seed: number): () => number {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function waveformBars(seed: string, count = WAVE_BARS): number[] {
  const random = generator(hash(seed));
  const bars: number[] = [];
  let previous = 0.5;
  for (let i = 0; i < count; i++) {
    const swing = (random() - 0.5) * 0.7;
    previous = Math.min(Math.max(previous * 0.55 + (0.5 + swing) * 0.45 + (random() - 0.5) * 0.25, 0.12), 1);
    bars.push(Math.round(previous * 100));
  }
  return bars;
}

export function playedBars(progress: number, count = WAVE_BARS): number {
  return Math.min(count, Math.max(0, Math.floor(progress * count)));
}
