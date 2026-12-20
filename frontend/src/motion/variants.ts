import { palette } from "./tokens";

export type FieldKind = "signal" | "dots" | "rings" | "grid" | "none";
export type VariantName = "stage" | "lobby" | "entry" | "room" | "clash" | "report" | "console" | "calm";

export interface Blob {
  color: string;
  x: number;
  y: number;
  size: number;
  alpha: number;
  drift: 0 | 1 | 2 | 3;
}

export interface Variant {
  blobs: readonly Blob[];
  field: FieldKind;
  fieldAlpha: number;
  inward?: boolean;
  still?: boolean;
  grain: boolean;
}

export const variants: Record<VariantName, Variant> = {
  stage: {
    blobs: [
      { color: palette.violet, x: 12, y: 10, size: 62, alpha: 0.17, drift: 0 },
      { color: palette.cyan, x: 86, y: 86, size: 56, alpha: 0.13, drift: 1 },
      { color: palette.amber, x: 74, y: 22, size: 30, alpha: 0.07, drift: 2 },
      { color: palette.coral, x: 28, y: 90, size: 34, alpha: 0.07, drift: 3 },
    ],
    field: "signal",
    fieldAlpha: 0.42,
    grain: true,
  },
  lobby: {
    blobs: [
      { color: palette.violet, x: 18, y: 8, size: 54, alpha: 0.12, drift: 0 },
      { color: palette.cyan, x: 90, y: 70, size: 46, alpha: 0.08, drift: 1 },
    ],
    field: "dots",
    fieldAlpha: 0.22,
    grain: true,
  },
  entry: {
    blobs: [
      { color: palette.cyan, x: 50, y: 40, size: 58, alpha: 0.13, drift: 0 },
      { color: palette.violet, x: 12, y: 88, size: 40, alpha: 0.08, drift: 2 },
    ],
    field: "rings",
    fieldAlpha: 0.3,
    inward: true,
    grain: true,
  },
  room: {
    blobs: [
      { color: palette.violet, x: 20, y: 10, size: 60, alpha: 0.13, drift: 0 },
      { color: palette.cyan, x: 85, y: 80, size: 48, alpha: 0.08, drift: 1 },
    ],
    field: "rings",
    fieldAlpha: 0.45,
    grain: true,
  },
  clash: {
    blobs: [
      { color: palette.coral, x: 10, y: 50, size: 54, alpha: 0.12, drift: 0 },
      { color: palette.cyan, x: 90, y: 50, size: 54, alpha: 0.12, drift: 1 },
    ],
    field: "none",
    fieldAlpha: 0,
    grain: true,
  },
  report: {
    blobs: [{ color: palette.violet, x: 50, y: 0, size: 56, alpha: 0.09, drift: 0 }],
    field: "grid",
    fieldAlpha: 0.1,
    grain: true,
  },
  console: {
    blobs: [{ color: palette.violet, x: 50, y: 0, size: 50, alpha: 0.05, drift: 0 }],
    field: "none",
    fieldAlpha: 0,
    still: true,
    grain: true,
  },
  calm: {
    blobs: [{ color: palette.violet, x: 30, y: 0, size: 50, alpha: 0.07, drift: 0 }],
    field: "none",
    fieldAlpha: 0,
    grain: true,
  },
};

export type Mood = "hyped" | "steady" | "mellow";

export const moodBlobs: Record<Mood, readonly Blob[]> = {
  hyped: [
    { color: palette.amber, x: 80, y: 16, size: 44, alpha: 0.1, drift: 2 },
    { color: palette.cyan, x: 28, y: 72, size: 40, alpha: 0.09, drift: 1 },
  ],
  steady: [],
  mellow: [
    { color: palette.violet, x: 22, y: 72, size: 46, alpha: 0.12, drift: 3 },
    { color: palette.coral, x: 84, y: 30, size: 36, alpha: 0.07, drift: 0 },
  ],
};

export function variantForPath(pathname: string): VariantName {
  if (["/login", "/register", "/forgot-password", "/reset-password"].includes(pathname)) return "stage";
  if (pathname === "/") return "lobby";
  if (pathname.startsWith("/join/")) return "entry";
  if (/^\/lounges\/[^/]+\/analytics$/.test(pathname)) return "report";
  if (pathname.startsWith("/admin")) return "console";
  return "calm";
}
