export interface CoverInput {
  bpm: number;
  camelotKey: string;
  energy: number;
  valence: number;
}

export interface CoverSpec {
  hue: number;
  hue2: number;
  saturation: number;
  lightness: number;
  rings: number;
  energy: number;
}

const FALLBACK_HUE = 262;

export function keyHue(camelotKey: string): { hue: number; minor: boolean } {
  const match = /^(1[0-2]|[1-9])([AB])$/.exec(camelotKey.trim().toUpperCase());
  if (!match) return { hue: FALLBACK_HUE, minor: true };
  return { hue: (Number(match[1]) - 1) * 30, minor: match[2] === "A" };
}

function clamp(value: number, low: number, high: number): number {
  return Math.min(Math.max(value, low), high);
}

export function coverSpec(input: CoverInput): CoverSpec {
  const { hue, minor } = keyHue(input.camelotKey);
  const energy = clamp(input.energy, 0, 1);
  const valence = clamp(input.valence, 0, 1);
  return {
    hue,
    hue2: (hue + 36 + valence * 44) % 360,
    saturation: Math.round(58 + energy * 24),
    lightness: minor ? 34 : 46,
    rings: clamp(Math.round((input.bpm - 60) / 14), 3, 9),
    energy,
  };
}

export function coverColors(spec: CoverSpec): { from: string; to: string } {
  return {
    from: `hsl(${spec.hue} ${spec.saturation}% ${spec.lightness}%)`,
    to: `hsl(${Math.round(spec.hue2)} ${spec.saturation}% ${Math.max(spec.lightness - 14, 16)}%)`,
  };
}
