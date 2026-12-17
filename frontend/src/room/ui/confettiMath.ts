import { palette } from "../../motion/tokens";

export const CONFETTI_COUNT = 40;
export const CONFETTI_MS = 1200;

const COLORS = [palette.violet, palette.cyan, palette.amber, palette.coral] as const;

export interface Piece {
  x: number;
  y: number;
  vx: number;
  vy: number;
  rotation: number;
  spin: number;
  size: number;
  color: string;
}

export function createConfetti(width: number, height: number, random: () => number): Piece[] {
  return Array.from({ length: CONFETTI_COUNT }, (_, index) => {
    const angle = -Math.PI / 2 + (random() - 0.5) * 2.2;
    const speed = 160 + random() * 260;
    return {
      x: width / 2,
      y: height * 0.55,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      rotation: random() * Math.PI * 2,
      spin: (random() - 0.5) * 12,
      size: 4 + random() * 4,
      color: COLORS[index % COLORS.length] ?? palette.violet,
    };
  });
}

export function stepConfetti(pieces: Piece[], dtMs: number): void {
  const dt = dtMs / 1000;
  for (const piece of pieces) {
    piece.vy += 520 * dt;
    piece.vx *= 1 - 1.2 * dt;
    piece.x += piece.vx * dt;
    piece.y += piece.vy * dt;
    piece.rotation += piece.spin * dt;
  }
}

export function confettiAlpha(ageMs: number): number {
  const left = 1 - ageMs / CONFETTI_MS;
  return Math.min(Math.max(left * 1.6, 0), 1);
}
