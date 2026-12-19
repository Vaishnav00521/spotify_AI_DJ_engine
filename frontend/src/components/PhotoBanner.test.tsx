import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { palette } from "../motion/tokens";
import { PhotoBanner, PhotoLayer, PHOTO_SHADE, SCENES } from "./PhotoBanner";

const HERE = dirname(fileURLToPath(import.meta.url));
const PUBLIC = resolve(HERE, "../../public");
const read = (path: string) => readFileSync(resolve(PUBLIC, path), "utf-8");
const manifest = JSON.parse(read("scenes/manifest.json")) as {
  shade: number;
  grain: number;
  background: number[];
  worstLuminance: number;
  scenes: Record<string, number>;
};

function channel(v: number): number {
  const s = v / 255;
  return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => Number.parseInt(hex.slice(i, i + 2), 16)) as [number, number, number];
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

describe("the photo layer", () => {
  it("is decorative: an image with no alt text, hidden from assistive technology", () => {
    render(<PhotoLayer name="login" />);
    const img = screen.getByTestId("photo-layer");
    expect(img).toHaveAttribute("src", "/scenes/login.webp");
    expect(img).toHaveAttribute("alt", "");
    expect(img).toHaveAttribute("aria-hidden", "true");
    expect(img).toHaveAttribute("loading", "lazy");
  });
});

describe("the photo banner", () => {
  it("renders its content over the photo, in the tag it is given", () => {
    const { container } = render(
      <PhotoBanner as="header" name="dashboard" label="Welcome">
        <h1>Hi, Sam</h1>
      </PhotoBanner>,
    );
    expect(container.querySelector("header")).toHaveAttribute("aria-label", "Welcome");
    expect(screen.getByRole("heading", { name: "Hi, Sam" })).toBeInTheDocument();
    expect(screen.getByTestId("photo-layer")).toHaveAttribute("data-scene", "dashboard");
  });

  it("is a plain div with no label by default", () => {
    const { container } = render(
      <PhotoBanner name="empty">
        <p>Nothing here yet</p>
      </PhotoBanner>,
    );
    expect(container.firstElementChild?.tagName).toBe("DIV");
    expect(container.firstElementChild).not.toHaveAttribute("aria-label");
  });
});

describe("text on the photo banners stays readable", () => {
  it("uses the same shade in the stylesheet, the component and the measurement", () => {
    const css = readFileSync(resolve(HERE, "../index.css"), "utf-8");
    const match = /\.photo-shade \{\s*background: rgb\(14 13 20 \/ ([0-9.]+)\);/.exec(css);
    expect(match).not.toBeNull();
    expect(Number(match![1])).toBe(PHOTO_SHADE);
    expect(manifest.shade).toBe(PHOTO_SHADE);
  });

  it("was measured against the page background colour", () => {
    expect(manifest.background).toEqual([14, 13, 20]);
    expect(palette.bg).toBe("#0e0d14");
  });

  it("has a measurement for every scene and every scene has a file", () => {
    for (const name of SCENES) {
      expect(manifest.scenes[name], name).toBeGreaterThan(0);
      expect(() => readFileSync(resolve(PUBLIC, `scenes/${name}.webp`)), name).not.toThrow();
    }
    expect(Object.keys(manifest.scenes).sort()).toEqual([...SCENES].sort());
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
    it(`${label} text reaches 4.5:1 on the brightest pixel of every scene`, () => {
      const worst = Math.max(...Object.values(manifest.scenes));
      expect(worst).toBe(manifest.worstLuminance);
      expect((luminance(color) + 0.05) / (worst + 0.05)).toBeGreaterThanOrEqual(4.5);
    });
  }
});

describe("credits", () => {
  it("name an open licence and a source for every scene", () => {
    const credits = JSON.parse(read("scenes/credits.json")) as Record<string, { license: string; foreign_landing_url: string; creator: string }>;
    for (const name of SCENES) {
      expect(credits[name]?.license, name).toMatch(/^(CC0|Public domain)/i);
      expect(credits[name]?.foreign_landing_url, name).toMatch(/^https:\/\//);
    }
  });
});
