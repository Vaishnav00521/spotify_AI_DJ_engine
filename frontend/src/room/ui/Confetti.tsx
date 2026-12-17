import { useEffect, useRef } from "react";

import { subscribeFrame } from "../../motion/clock";
import { useMotionLevel } from "../../motion/level";
import { CONFETTI_MS, confettiAlpha, createConfetti, stepConfetti } from "./confettiMath";

export function Confetti() {
  const level = useMotionLevel();
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas || level !== "full") return;
    const context = canvas.getContext("2d");
    if (!context) return;
    const ctx: CanvasRenderingContext2D = context;
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    const width = canvas.clientWidth || 1;
    const height = canvas.clientHeight || 1;
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    const pieces = createConfetti(width, height, Math.random);
    let age = 0;
    const stop = subscribeFrame((_time, delta) => {
      age += delta;
      stepConfetti(pieces, delta);
      ctx.clearRect(0, 0, width, height);
      ctx.globalAlpha = confettiAlpha(age);
      for (const piece of pieces) {
        ctx.save();
        ctx.translate(piece.x, piece.y);
        ctx.rotate(piece.rotation);
        ctx.fillStyle = piece.color;
        ctx.fillRect(-piece.size / 2, -piece.size / 4, piece.size, piece.size / 2);
        ctx.restore();
      }
      if (age >= CONFETTI_MS) {
        ctx.clearRect(0, 0, width, height);
        stop();
      }
    });
    return stop;
  }, [level]);
  if (level !== "full") return null;
  return <canvas ref={ref} aria-hidden="true" data-testid="confetti" className="pointer-events-none absolute inset-0 h-full w-full" />;
}
