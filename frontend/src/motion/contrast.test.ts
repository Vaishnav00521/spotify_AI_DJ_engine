import { describe, expect, it } from "vitest";

import { hexToRgb } from "./fields";
import { palette } from "./tokens";
import { moodBlobs, variants, type Blob } from "./variants";

type Rgb = [number, number, number];

function channel(v: number): number {
  const s = v / 255;
  return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
}

function luminance([r, g, b]: Rgb): number {
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

export function contrast(a: Rgb, b: Rgb): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}

function over(top: Rgb, bottom: Rgb, alpha: number): Rgb {
  return [0, 1, 2].map((i) => Math.round(top[i]! * alpha + bottom[i]! * (1 - alpha))) as Rgb;
}

function areaBackdrop(name: keyof typeof variants, extra: readonly Blob[] = []): Rgb {
  const variant = variants[name];
  let brightest = hexToRgb(palette.bg);
  for (const blob of [...variant.blobs, ...extra]) {
    const peak = over(hexToRgb(blob.color), hexToRgb(palette.bg), blob.alpha);
    if (luminance(peak) > luminance(brightest)) brightest = peak;
  }
  const grain = 0.045 * 128;
  return brightest.map((v) => Math.min(255, v + grain)) as Rgb;
}

function linePixel(name: keyof typeof variants, extra: readonly Blob[] = []): Rgb {
  const variant = variants[name];
  const base = areaBackdrop(name, extra);
  if (variant.field === "none" || variant.field === "grid") return base;
  const add = hexToRgb(palette.cyan);
  return [0, 1, 2].map((i) => Math.min(255, base[i]! + add[i]! * variant.fieldAlpha)) as Rgb;
}

const TEXT: [string, string][] = [
  ["text", palette.text],
  ["muted", palette.muted],
  ["violet", palette.violet],
  ["cyan", palette.cyan],
  ["amber", palette.amber],
  ["coral", palette.coral],
];

describe("text stays readable on the brightest area any backdrop can produce", () => {
  for (const name of Object.keys(variants) as (keyof typeof variants)[]) {
    for (const [label, color] of TEXT) {
      it(`${name}: ${label} text reaches 4.5:1`, () => {
        expect(contrast(hexToRgb(color), areaBackdrop(name))).toBeGreaterThanOrEqual(4.5);
      });
    }
  }
});

describe("a thin ribbon or ring behind a letter", () => {
  for (const name of Object.keys(variants) as (keyof typeof variants)[]) {
    it(`${name}: primary text keeps 3:1 against the brightest line pixel`, () => {
      expect(contrast(hexToRgb(palette.text), linePixel(name))).toBeGreaterThanOrEqual(3);
    });
  }
});

describe("the sign-in card", () => {
  it("keeps body text at 7:1 and muted text at 4.5:1 even where the stage is brightest", () => {
    const card = over(hexToRgb(palette.surface), linePixel("stage"), 0.88);
    expect(contrast(hexToRgb(palette.text), card)).toBeGreaterThanOrEqual(7);
    expect(contrast(hexToRgb(palette.muted), card)).toBeGreaterThanOrEqual(4.5);
  });
});

describe("the room under each mood layer", () => {
  for (const mood of Object.keys(moodBlobs) as (keyof typeof moodBlobs)[]) {
    for (const [label, color] of TEXT) {
      it(`${mood}: ${label} text reaches 4.5:1`, () => {
        expect(contrast(hexToRgb(color), areaBackdrop("room", moodBlobs[mood]))).toBeGreaterThanOrEqual(4.5);
      });
    }
    it(`${mood}: primary text keeps 3:1 against the brightest ring pixel`, () => {
      expect(contrast(hexToRgb(palette.text), linePixel("room", moodBlobs[mood]))).toBeGreaterThanOrEqual(3);
    });
  }
});

describe("the translucent Now Playing panel", () => {
  const SURFACE_ALPHA = 0.85;
  for (const mood of Object.keys(moodBlobs) as (keyof typeof moodBlobs)[]) {
    it(`${mood}: body text keeps 7:1 and muted text 4.5:1 with the brightest ring behind the panel`, () => {
      const behind = linePixel("room", moodBlobs[mood]);
      const panel = over(hexToRgb(palette.surface), behind, SURFACE_ALPHA);
      expect(contrast(hexToRgb(palette.text), panel)).toBeGreaterThanOrEqual(7);
      expect(contrast(hexToRgb(palette.muted), panel)).toBeGreaterThanOrEqual(4.5);
      expect(contrast(hexToRgb(palette.amber), panel)).toBeGreaterThanOrEqual(4.5);
    });
  }
});
