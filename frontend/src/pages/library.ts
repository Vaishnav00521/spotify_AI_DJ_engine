import type { TrackQuery } from "../api/endpoints";

const KEY = /^(1[0-2]|[1-9])[AB]$/;

export const ALL_KEYS: readonly string[] = ["A", "B"].flatMap((letter) =>
  Array.from({ length: 12 }, (_, i) => `${i + 1}${letter}`),
);

function number(value: string | null, low: number, high: number): number | undefined {
  if (value === null || value.trim() === "") return undefined;
  const parsed = Number(value);
  if (!Number.isFinite(parsed) || parsed < low || parsed > high) return undefined;
  return parsed;
}

export function parseLibraryQuery(params: URLSearchParams): TrackQuery {
  const query: TrackQuery = {};
  const q = params.get("q")?.trim();
  if (q) query.q = q.slice(0, 100);
  const bpmMin = number(params.get("bpmMin"), 0, 300);
  const bpmMax = number(params.get("bpmMax"), 0, 300);
  const energyMin = number(params.get("energyMin"), 0, 1);
  const energyMax = number(params.get("energyMax"), 0, 1);
  if (bpmMin !== undefined) query.bpmMin = bpmMin;
  if (bpmMax !== undefined) query.bpmMax = bpmMax;
  if (energyMin !== undefined) query.energyMin = energyMin;
  if (energyMax !== undefined) query.energyMax = energyMax;
  const keys = [...new Set(params.getAll("key").map((k) => k.toUpperCase()).filter((k) => KEY.test(k)))];
  if (keys.length > 0) query.keys = keys;
  return query;
}

export function libraryHref(query: TrackQuery): string {
  const params = new URLSearchParams();
  if (query.q) params.set("q", query.q);
  if (query.bpmMin !== undefined) params.set("bpmMin", String(query.bpmMin));
  if (query.bpmMax !== undefined) params.set("bpmMax", String(query.bpmMax));
  for (const key of query.keys ?? []) params.append("key", key);
  if (query.energyMin !== undefined) params.set("energyMin", String(query.energyMin));
  if (query.energyMax !== undefined) params.set("energyMax", String(query.energyMax));
  const text = params.toString();
  return text ? `/library?${text}` : "/library";
}

export function hasFilters(query: TrackQuery): boolean {
  return Object.keys(query).length > 0;
}

const round = (value: number, places = 2) => Number(value.toFixed(places));

export function aroundBpm(bpm: number, spread = 4): TrackQuery {
  return { bpmMin: Math.max(0, Math.floor(bpm - spread)), bpmMax: Math.min(300, Math.ceil(bpm + spread)) };
}

export function aroundEnergy(energy: number, spread = 0.1): TrackQuery {
  return { energyMin: round(Math.max(0, energy - spread)), energyMax: round(Math.min(1, energy + spread)) };
}

export function formatClock(totalSeconds: number): string {
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = Math.floor(totalSeconds % 60);
  return `${minutes}:${String(seconds).padStart(2, "0")}`;
}
