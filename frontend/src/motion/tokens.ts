export const dur = {
  instant: 0.09,
  control: 0.12,
  panel: 0.28,
  scene: 0.52,
  hero: 0.9,
} as const;

export const ease = {
  out: [0.22, 1, 0.36, 1],
  inOut: [0.65, 0, 0.35, 1],
} as const;

export const spring = {
  snappy: { type: "spring", stiffness: 420, damping: 34 },
  soft: { type: "spring", stiffness: 180, damping: 24 },
} as const;

export const STAGGER_STEP = 0.04;
export const STAGGER_MAX_ITEMS = 8;

export function staggerDelay(index: number, step = STAGGER_STEP): number {
  return Math.min(index, STAGGER_MAX_ITEMS) * step;
}

export const palette = {
  bg: "#0e0d14",
  surface: "#171521",
  raised: "#211e2e",
  text: "#f3f1fa",
  muted: "#aaa5bd",
  faint: "#8f8aa6",
  violet: "#a78bfa",
  cyan: "#3ddcf0",
  amber: "#f5b84a",
  coral: "#ff7a90",
} as const;
