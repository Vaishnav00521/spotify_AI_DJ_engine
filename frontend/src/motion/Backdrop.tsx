import { AnimatePresence, m, useMotionValue, useSpring } from "motion/react";
import { useEffect, useRef } from "react";

import { freeBeat, type BeatSource } from "./beat";
import { subscribeFrame } from "./clock";
import { breathBeat, burstRings, contractRings, createFieldState, drawField, roomOrigin, type FieldState } from "./fields";
import { useMotionLevel, useQuality } from "./level";
import { onSignal, scene } from "./signals";
import { dur } from "./tokens";
import { moodBlobs, variants, type Blob, type Mood, type VariantName } from "./variants";

const DEFAULT_TEMPO: Partial<Record<VariantName, number>> = { stage: 124, entry: 72 };
const COMPACT_WIDTH = 640;

function BlobLayer({ blob, still = false }: { blob: Blob; still?: boolean }) {
  const half = blob.size / 2;
  return (
    <div
      aria-hidden="true"
      className={still ? "aurora-blob" : `aurora-blob aurora-drift-${blob.drift}`}
      style={{
        width: `${blob.size}vmax`,
        height: `${blob.size}vmax`,
        left: `calc(${blob.x}% - ${half}vmax)`,
        top: `calc(${blob.y}% - ${half}vmax)`,
        background: `radial-gradient(closest-side, color-mix(in srgb, ${blob.color} ${Math.round(blob.alpha * 100)}%, transparent), transparent)`,
      }}
    />
  );
}

function PointerLight() {
  const x = useMotionValue(-600);
  const y = useMotionValue(-600);
  const sx = useSpring(x, { stiffness: 120, damping: 20 });
  const sy = useSpring(y, { stiffness: 120, damping: 20 });
  useEffect(() => {
    const move = (event: PointerEvent) => {
      x.set(event.clientX - 210);
      y.set(event.clientY - 210);
    };
    window.addEventListener("pointermove", move, { passive: true });
    return () => window.removeEventListener("pointermove", move);
  }, [x, y]);
  return <m.div aria-hidden="true" className="pointer-light" style={{ x: sx, y: sy }} />;
}

function FieldCanvas({ variant, beat }: { variant: VariantName; beat: BeatSource | null | undefined }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const quality = useQuality();
  const config = variants[variant];
  const field = config.field;
  const inward = config.inward ?? false;
  const alpha = config.fieldAlpha;

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas || (field !== "signal" && field !== "dots" && field !== "rings")) return;
    const context = canvas.getContext("2d");
    if (!context) return;
    const ctx: CanvasRenderingContext2D = context;
    const compact = window.innerWidth < COMPACT_WIDTH;
    const state: FieldState = createFieldState(canvas.clientWidth || 1, canvas.clientHeight || 1, alpha, Math.random);
    state.quality = compact ? Math.min(quality, 0.5) : quality;
    const tempo = DEFAULT_TEMPO[variant];
    const source = beat ?? (tempo ? freeBeat(tempo) : null);
    let tintTarget = 0;

    function place() {
      state.origin = variant === "room" ? roomOrigin(state.width, state.height) : null;
    }

    function resize() {
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      const width = canvas?.clientWidth ?? 1;
      const height = canvas?.clientHeight ?? 1;
      if (!canvas) return;
      canvas.width = Math.max(1, Math.round(width * ratio));
      canvas.height = Math.max(1, Math.round(height * ratio));
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      state.width = width;
      state.height = height;
      place();
    }
    resize();
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(resize);
    observer?.observe(canvas);

    const move = (event: PointerEvent) => {
      const rect = canvas.getBoundingClientRect();
      state.pointer.x = event.clientX - rect.left;
      state.pointer.y = event.clientY - rect.top;
      state.pointer.active = true;
    };
    const leave = () => {
      state.pointer.active = false;
    };
    window.addEventListener("pointermove", move, { passive: true });
    document.addEventListener("pointerleave", leave);

    const offSignal = onSignal((signal) => {
      if (signal === "keystroke") {
        state.rings.push({ born: state.time, strong: false, colorIndex: state.rings.length + 1 });
        if (state.rings.length > 12) state.rings.shift();
      } else if (signal === "error") {
        tintTarget = 1;
        state.tint = 1;
      } else if (signal === "success") {
        burstRings(state, 4);
      } else if (signal === "end") {
        contractRings(state, 6);
      }
    });

    const stop = subscribeFrame((time, delta) => {
      state.time = time;
      if (source) {
        const frame = source.frame(Date.now());
        if (Number.isNaN(state.lastBeat)) state.lastBeat = frame.index;
        state.beat = frame;
        state.energy = source.energy;
        state.warmth = (source.valence - 0.5) * 2;
      } else if (variant === "room") {
        state.beat = breathBeat(time);
        state.lastBeat = 0;
      }
      state.calm += ((scene.calm ? 1 : 0) - state.calm) * Math.min(delta / 400, 1);
      tintTarget = Math.max(0, tintTarget - delta / 600);
      state.tint = tintTarget;
      drawField(ctx, state, field, inward);
    });

    return () => {
      stop();
      offSignal();
      observer?.disconnect();
      window.removeEventListener("pointermove", move);
      document.removeEventListener("pointerleave", leave);
    };
  }, [field, inward, alpha, quality, beat, variant]);

  return <canvas ref={ref} aria-hidden="true" className="absolute inset-0 h-full w-full" />;
}

function Scene({ variant, beat, mood, lean }: { variant: VariantName; beat: BeatSource | null | undefined; mood: Mood | undefined; lean: number }) {
  const level = useMotionLevel();
  const quality = useQuality();
  const config = variants[variant];
  const runCanvas =
    level === "full" && quality > 0 && (config.field === "signal" || config.field === "dots" || config.field === "rings");
  return (
    <>
      <div className="blob-lean" style={{ transform: lean === 0 ? undefined : `translateX(${(lean * 5).toFixed(2)}vw)` }}>
        {config.blobs.map((blob, index) => (
          <BlobLayer key={index} blob={blob} still={config.still === true} />
        ))}
      </div>
      {variant === "room" &&
        (Object.keys(moodBlobs) as Mood[]).map((key) => (
          <div key={key} className="mood-layer" data-mood={key} data-active={mood === key ? "true" : "false"}>
            {moodBlobs[key].map((blob, index) => (
              <BlobLayer key={index} blob={blob} />
            ))}
          </div>
        ))}
      {config.field === "grid" && <div aria-hidden="true" className="report-grid" />}
      {runCanvas && <FieldCanvas variant={variant} beat={beat} />}
      {config.grain && <div aria-hidden="true" className="grain" />}
      <div aria-hidden="true" className="vignette" />
      {level === "full" && (variant === "stage" || variant === "lobby") && <PointerLight />}
    </>
  );
}

export function Backdrop({
  variant,
  beat,
  mood,
  lean = 0,
}: {
  variant: VariantName;
  beat?: BeatSource | null;
  mood?: Mood;
  lean?: number;
}) {
  const level = useMotionLevel();
  if (level === "off") {
    return (
      <div aria-hidden="true" data-testid="backdrop" data-variant={variant} data-mood={mood} data-lean={lean} className="backdrop">
        <Scene variant={variant} beat={beat} mood={mood} lean={lean} />
      </div>
    );
  }
  return (
    <div aria-hidden="true" data-testid="backdrop" data-variant={variant} data-mood={mood} data-lean={lean} className="backdrop">
      <AnimatePresence initial={false}>
        <m.div
          key={variant}
          className="absolute inset-0"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: dur.scene }}
        >
          <Scene variant={variant} beat={beat} mood={mood} lean={lean} />
        </m.div>
      </AnimatePresence>
    </div>
  );
}
