import type { BeatFrame } from "./beat";
import { palette } from "./tokens";

export interface RingBurst {
  born: number;
  strong: boolean;
  colorIndex: number;
  inward?: boolean;
}

export interface Dot {
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
}

export interface Particle {
  ribbon: number;
  u: number;
  speed: number;
  lift: number;
  phase: number;
}

export interface FieldState {
  width: number;
  height: number;
  time: number;
  beat: BeatFrame;
  pointer: { x: number; y: number; active: boolean };
  calm: number;
  tint: number;
  quality: number;
  alpha: number;
  rings: RingBurst[];
  lastBeat: number;
  origin: { x: number; y: number } | null;
  energy: number;
  warmth: number;
  dots: Dot[];
  particles: Particle[];
}

const RING_LIFE_MS = 1500;
const MAX_RINGS = 12;
const RIBBON_COUNT = 7;
const POINTER_RADIUS = 160;
const CYCLE = [palette.violet, palette.cyan, palette.violet, palette.amber] as const;

export function hexToRgb(hex: string): [number, number, number] {
  const value = Number.parseInt(hex.slice(1), 16);
  return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
}

export function mixColor(a: string, b: string, t: number): string {
  const [ar, ag, ab] = hexToRgb(a);
  const [br, bg, bb] = hexToRgb(b);
  const k = Math.min(Math.max(t, 0), 1);
  return `rgb(${Math.round(ar + (br - ar) * k)},${Math.round(ag + (bg - ag) * k)},${Math.round(ab + (bb - ab) * k)})`;
}

export function easeOutCubic(t: number): number {
  const k = 1 - Math.min(Math.max(t, 0), 1);
  return 1 - k * k * k;
}

export function ribbonCount(quality: number): number {
  return quality >= 1 ? RIBBON_COUNT : 4;
}

export function particleCount(quality: number): number {
  return quality >= 1 ? 70 : 30;
}

export function createParticles(count: number, ribbons: number, random: () => number): Particle[] {
  return Array.from({ length: count }, () => ({
    ribbon: Math.floor(random() * ribbons),
    u: random(),
    speed: 0.012 + random() * 0.02,
    lift: 6 + random() * 22,
    phase: random() * Math.PI * 2,
  }));
}

export function createDots(count: number, width: number, height: number, random: () => number): Dot[] {
  return Array.from({ length: count }, () => ({
    x: random() * width,
    y: random() * height,
    vx: (random() - 0.5) * 0.18,
    vy: (random() - 0.5) * 0.18,
    r: 1 + random() * 1.4,
  }));
}

export function ribbonY(index: number, x: number, state: FieldState, ribbons: number): number {
  const t = state.time / 1000;
  const base = state.height * (0.18 + (0.64 * index) / Math.max(ribbons - 1, 1));
  const lull = 1 - 0.55 * state.calm;
  const amp = (16 + (index % 3) * 11) * (1 + 0.4 * state.beat.pulse) * lull;
  const f1 = 0.0042 + index * 0.0006;
  const f2 = 0.0091 - index * 0.0003;
  let y =
    base +
    Math.sin(x * f1 + t * (0.5 + index * 0.07) + index * 1.7) * amp +
    Math.sin(x * f2 - t * (0.35 + index * 0.05)) * amp * 0.45;
  if (state.pointer.active) {
    const dx = x - state.pointer.x;
    const dy = y - state.pointer.y;
    const d = Math.hypot(dx, dy);
    if (d < POINTER_RADIUS) y += (dy >= 0 ? 1 : -1) * ((POINTER_RADIUS - d) / POINTER_RADIUS) * 28;
  }
  return y;
}

export function spawnRings(state: FieldState): void {
  if (state.beat.index === state.lastBeat) return;
  state.lastBeat = state.beat.index;
  state.rings.push({ born: state.time, strong: state.beat.bar === 0, colorIndex: state.beat.index });
  if (state.rings.length > MAX_RINGS) state.rings.shift();
}

export function contractRings(state: FieldState, count: number): void {
  for (let i = 0; i < count; i++) {
    state.rings.push({ born: state.time + i * 110, strong: true, colorIndex: i, inward: true });
  }
  while (state.rings.length > MAX_RINGS) state.rings.shift();
}

export function breathBeat(timeMs: number): BeatFrame {
  return { phase: 0, index: 0, bar: 0, pulse: 0.5 + 0.5 * Math.sin(timeMs / 1400) };
}

export function roomOrigin(width: number, height: number): { x: number; y: number } {
  const content = Math.min(width, 1152);
  const wide = width >= 1024;
  const left = (width - content) / 2;
  return wide ? { x: left + content * 0.3, y: Math.min(height * 0.4, 340) } : { x: width / 2, y: Math.min(height * 0.3, 250) };
}

export function burstRings(state: FieldState, count: number): void {
  for (let i = 0; i < count; i++) {
    state.rings.push({ born: state.time + i * 90, strong: true, colorIndex: i });
  }
  while (state.rings.length > MAX_RINGS) state.rings.shift();
}

export function ringColor(colorIndex: number, tint: number, warmth = 0): string {
  const base = CYCLE[((colorIndex % CYCLE.length) + CYCLE.length) % CYCLE.length] ?? palette.violet;
  const shifted = warmth >= 0 ? mixColor(base, palette.amber, warmth * 0.4) : mixColor(base, palette.cyan, -warmth * 0.4);
  return tint === 0 ? shifted : mixColor(rgbToHex(shifted), palette.coral, tint);
}

function rgbToHex(rgb: string): string {
  const parts = rgb.match(/\d+/g) ?? ["0", "0", "0"];
  return `#${parts.map((v) => Number(v).toString(16).padStart(2, "0")).join("")}`;
}

export function energyGain(energy: number): number {
  return (0.6 + 0.8 * Math.min(Math.max(energy, 0), 1)) / 1.16;
}

export function drawRings(
  ctx: CanvasRenderingContext2D,
  state: FieldState,
  cx: number,
  cy: number,
  maxRadius: number,
  inward: boolean,
): void {
  spawnRings(state);
  state.rings = state.rings.filter((ring) => state.time - ring.born < RING_LIFE_MS);
  ctx.save();
  ctx.globalCompositeOperation = "lighter";
  for (const ring of state.rings) {
    const age = (state.time - ring.born) / RING_LIFE_MS;
    if (age < 0) continue;
    const grow = easeOutCubic(age);
    const radius = ((ring.inward ?? inward) ? 1 - grow : grow) * maxRadius;
    ctx.globalAlpha = (1 - age) * (ring.strong ? 0.5 : 0.26) * state.alpha * energyGain(state.energy);
    ctx.strokeStyle = ringColor(ring.colorIndex, state.tint, state.warmth);
    ctx.lineWidth = ring.strong ? 2.2 : 1.4;
    ctx.beginPath();
    ctx.arc(cx, cy, Math.max(radius, 0), 0, Math.PI * 2);
    ctx.stroke();
  }
  const core = 26 + 8 * state.beat.pulse;
  ctx.globalAlpha = 0.18 * state.alpha * (0.6 + 0.4 * state.beat.pulse);
  ctx.strokeStyle = mixColor(palette.violet, palette.coral, state.tint);
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  ctx.arc(cx, cy, core, 0, Math.PI * 2);
  ctx.stroke();
  ctx.restore();
}

export function drawSignal(ctx: CanvasRenderingContext2D, state: FieldState): void {
  const ribbons = ribbonCount(state.quality);
  const step = 12;
  ctx.save();
  ctx.globalCompositeOperation = "lighter";
  ctx.lineWidth = 1.5;
  ctx.lineJoin = "round";
  const gradient = ctx.createLinearGradient(0, 0, state.width, 0);
  gradient.addColorStop(0, mixColor(palette.violet, palette.coral, state.tint));
  gradient.addColorStop(1, mixColor(palette.cyan, palette.coral, state.tint * 0.6));
  ctx.strokeStyle = gradient;
  ctx.globalAlpha = state.alpha * (1 - 0.3 * state.calm);
  for (let i = 0; i < ribbons; i++) {
    ctx.beginPath();
    for (let x = 0; x <= state.width + step; x += step) {
      const y = ribbonY(i, x, state, ribbons);
      if (x === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }
  ctx.fillStyle = mixColor(palette.cyan, palette.coral, state.tint);
  const count = Math.min(state.particles.length, particleCount(state.quality));
  for (let i = 0; i < count; i++) {
    const p = state.particles[i];
    if (!p) continue;
    p.u = (p.u + p.speed * 0.016 * (1 - 0.5 * state.calm)) % 1;
    const x = p.u * state.width;
    const y = ribbonY(p.ribbon % ribbons, x, state, ribbons) - p.lift * (0.5 + 0.5 * Math.sin(state.time / 1700 + p.phase));
    ctx.globalAlpha = state.alpha * (0.35 + 0.35 * Math.sin(state.time / 900 + p.phase));
    ctx.beginPath();
    ctx.arc(x, y, 1.3, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

export function drawDots(ctx: CanvasRenderingContext2D, state: FieldState): void {
  const link = 110;
  ctx.save();
  ctx.fillStyle = palette.violet;
  ctx.strokeStyle = palette.violet;
  ctx.lineWidth = 1;
  for (const dot of state.dots) {
    dot.x += dot.vx;
    dot.y += dot.vy;
    if (dot.x < 0 || dot.x > state.width) dot.vx *= -1;
    if (dot.y < 0 || dot.y > state.height) dot.vy *= -1;
    ctx.globalAlpha = state.alpha * 0.9;
    ctx.beginPath();
    ctx.arc(dot.x, dot.y, dot.r, 0, Math.PI * 2);
    ctx.fill();
  }
  for (let i = 0; i < state.dots.length; i++) {
    const a = state.dots[i];
    if (!a) continue;
    for (let j = i + 1; j < state.dots.length; j++) {
      const b = state.dots[j];
      if (!b) continue;
      const d = Math.hypot(a.x - b.x, a.y - b.y);
      if (d >= link) continue;
      ctx.globalAlpha = (1 - d / link) * state.alpha * 0.5;
      ctx.beginPath();
      ctx.moveTo(a.x, a.y);
      ctx.lineTo(b.x, b.y);
      ctx.stroke();
    }
  }
  ctx.restore();
}

export function drawField(
  ctx: CanvasRenderingContext2D,
  state: FieldState,
  kind: "signal" | "dots" | "rings",
  inward = false,
): void {
  ctx.clearRect(0, 0, state.width, state.height);
  if (kind === "signal") {
    const wide = state.width >= 1024;
    const cx = wide ? state.width * 0.71 : state.width * 0.5;
    const cy = wide ? state.height * 0.5 : state.height * 0.32;
    drawRings(ctx, state, cx, cy, Math.min(state.width, state.height) * 0.62, false);
    drawSignal(ctx, state);
  } else if (kind === "rings") {
    const origin = state.origin ?? { x: state.width * 0.5, y: state.height * 0.38 };
    drawRings(ctx, state, origin.x, origin.y, Math.min(state.width, state.height) * 0.6, inward);
  } else {
    drawDots(ctx, state);
  }
}

export function createFieldState(width: number, height: number, alpha: number, random: () => number): FieldState {
  return {
    width,
    height,
    time: 0,
    beat: { phase: 0, index: 0, bar: 0, pulse: 0 },
    pointer: { x: -1000, y: -1000, active: false },
    calm: 0,
    tint: 0,
    quality: 1,
    alpha,
    rings: [],
    lastBeat: Number.NaN,
    origin: null,
    energy: 0.7,
    warmth: 0,
    dots: createDots(Math.max(18, Math.round((width * height) / 24000)), width, height, random),
    particles: createParticles(particleCount(1), RIBBON_COUNT, random),
  };
}
