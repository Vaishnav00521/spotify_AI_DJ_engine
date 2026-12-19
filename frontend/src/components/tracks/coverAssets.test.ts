import { existsSync, readFileSync, statSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { palette } from "../../motion/tokens";

const HERE = dirname(fileURLToPath(import.meta.url));
const PUBLIC = resolve(HERE, "../../../public");
const TRACKS = resolve(HERE, "../../../../backend/data/tracks.json");

type Credit = { title: string; creator: string; license: string; foreign_landing_url: string; license_url: string | null };

const raw = JSON.parse(readFileSync(TRACKS, "utf-8")) as { id: string }[] | { tracks: { id: string }[] };
const ids = (Array.isArray(raw) ? raw : raw.tracks).map((t) => t.id);
const credits = JSON.parse(readFileSync(resolve(PUBLIC, "covers/credits.json"), "utf-8")) as Record<string, Credit>;

describe("cover assets", () => {
  it("cover every seeded track with a full image and a tiny one", () => {
    expect(ids.length).toBeGreaterThan(0);
    for (const id of ids) {
      expect(existsSync(resolve(PUBLIC, `covers/${id}.webp`)), id).toBe(true);
      expect(existsSync(resolve(PUBLIC, `covers/tiny/${id}.webp`)), id).toBe(true);
    }
  });

  it("stay small enough to load a library page quickly", () => {
    for (const id of ids) {
      expect(statSync(resolve(PUBLIC, `covers/${id}.webp`)).size, id).toBeLessThan(60 * 1024);
      expect(statSync(resolve(PUBLIC, `covers/tiny/${id}.webp`)).size, id).toBeLessThan(2 * 1024);
    }
  });

  it("are real WebP files", () => {
    for (const id of ids) {
      const head = readFileSync(resolve(PUBLIC, `covers/${id}.webp`)).subarray(0, 12);
      expect(head.subarray(0, 4).toString("ascii"), id).toBe("RIFF");
      expect(head.subarray(8, 12).toString("ascii"), id).toBe("WEBP");
    }
  });

  it("are credited, each under an open licence with a source page", () => {
    for (const id of ids) {
      const entry = credits[id];
      expect(entry, id).toBeDefined();
      expect(entry?.license, id).toMatch(/^(CC0|Public domain)/i);
      expect(entry?.foreign_landing_url, id).toMatch(/^https:\/\/commons\.wikimedia\.org\/wiki\/File:/);
      expect(entry?.creator.length, id).toBeGreaterThan(0);
    }
  });

  it("use each photo for one track only", () => {
    const urls = ids.map((id) => credits[id]?.foreign_landing_url);
    expect(new Set(urls).size).toBe(urls.length);
  });

  it("carry no credit for a track that does not exist", () => {
    expect(Object.keys(credits).sort()).toEqual([...ids].sort());
  });
});

type Ambient = { tinyCap: number; opacity: number; overlayAlphaMin: number; background: number[]; surface: string; worstLuminance: number; tracks: Record<string, number> };
const ambient = JSON.parse(readFileSync(resolve(PUBLIC, "covers/manifest.json"), "utf-8")) as Ambient;
const css = readFileSync(resolve(HERE, "../../index.css"), "utf-8");

function channel(v: number): number {
  const s = v / 255;
  return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => Number.parseInt(hex.slice(i, i + 2), 16)) as [number, number, number];
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

describe("the ambient glow behind a cover", () => {
  it("was measured with the opacity and overlay the stylesheet uses", () => {
    const block = /\.ambient-cover \{[^}]*\}/.exec(css)?.[0] ?? "";
    expect(Number(/opacity: ([0-9.]+);/.exec(block)?.[1])).toBe(ambient.opacity);
    const overlay = /linear-gradient\(100deg, rgb\(14 13 20 \/ ([0-9.]+)\)/.exec(css);
    expect(Number(overlay?.[1])).toBe(ambient.overlayAlphaMin);
    expect(ambient.surface).toBe(palette.surface);
    expect(ambient.background).toEqual([14, 13, 20]);
  });

  it("is held to the same limit for an uploaded cover, whatever the image", () => {
    const block = /\.ambient-cover-uploaded \{[^}]*\}/.exec(css)?.[0] ?? "";
    const brightness = Number(/brightness\(([0-9.]+)\)/.exec(block)?.[1]);
    expect(brightness).toBeGreaterThan(0);
    expect(Math.floor(255 * brightness)).toBeLessThanOrEqual(ambient.tinyCap);
  });

  it("has a measurement for every track", () => {
    expect(Object.keys(ambient.tracks).sort()).toEqual([...ids].sort());
    expect(Math.max(...Object.values(ambient.tracks))).toBe(ambient.worstLuminance);
  });

  const TEXT: [string, string][] = [
    ["text", palette.text],
    ["muted", palette.muted],
    ["violet", palette.violet],
    ["cyan", palette.cyan],
    ["amber", palette.amber],
    ["coral", palette.coral],
  ];
  for (const [label, color] of TEXT) {
    it(`keeps ${label} text at 4.5:1 over the brightest glow`, () => {
      expect((luminance(color) + 0.05) / (ambient.worstLuminance + 0.05)).toBeGreaterThanOrEqual(4.5);
    });
  }
});
