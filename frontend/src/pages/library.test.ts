import { describe, expect, it } from "vitest";

import { trackQueryString } from "../api/endpoints";
import { ALL_KEYS, aroundBpm, aroundEnergy, formatClock, hasFilters, libraryHref, parseLibraryQuery } from "./library";

const parse = (text: string) => parseLibraryQuery(new URLSearchParams(text));

describe("reading the library address", () => {
  it("reads every filter", () => {
    expect(parse("q=night&bpmMin=118&bpmMax=132&key=8A&key=9A&energyMin=0.5&energyMax=0.9")).toEqual({
      q: "night",
      bpmMin: 118,
      bpmMax: 132,
      keys: ["8A", "9A"],
      energyMin: 0.5,
      energyMax: 0.9,
    });
  });

  it("ignores values the API would refuse", () => {
    expect(parse("bpmMin=abc&bpmMax=301&energyMin=-1&energyMax=7&key=13A&key=8C&key=")).toEqual({});
  });

  it("keeps zero as a real value and drops blanks", () => {
    expect(parse("bpmMin=0&energyMin=0&q=%20%20")).toEqual({ bpmMin: 0, energyMin: 0 });
  });

  it("upper-cases and de-duplicates keys", () => {
    expect(parse("key=8a&key=8A&key=9b").keys).toEqual(["8A", "9B"]);
  });

  it("caps a very long search", () => {
    expect(parse(`q=${"x".repeat(300)}`).q).toHaveLength(100);
  });
});

describe("building a library address", () => {
  it("round-trips a query", () => {
    const query = { q: "night drive", bpmMin: 118, bpmMax: 132, keys: ["8A", "9A"], energyMin: 0.5, energyMax: 0.9 };
    const [path, text] = libraryHref(query).split("?");
    expect(path).toBe("/library");
    expect(parse(text ?? "")).toEqual(query);
  });

  it("is the plain page for no filters", () => {
    expect(libraryHref({})).toBe("/library");
    expect(hasFilters({})).toBe(false);
    expect(hasFilters({ keys: ["8A"] })).toBe(true);
  });

  it("makes ranges around a tempo and an energy, kept inside the limits", () => {
    expect(aroundBpm(124)).toEqual({ bpmMin: 120, bpmMax: 128 });
    expect(aroundBpm(124.5, 2)).toEqual({ bpmMin: 122, bpmMax: 127 });
    expect(aroundBpm(2)).toEqual({ bpmMin: 0, bpmMax: 6 });
    expect(aroundBpm(299)).toEqual({ bpmMin: 295, bpmMax: 300 });
    expect(aroundEnergy(0.78)).toEqual({ energyMin: 0.68, energyMax: 0.88 });
    expect(aroundEnergy(0.05)).toEqual({ energyMin: 0, energyMax: 0.15 });
    expect(aroundEnergy(0.98)).toEqual({ energyMin: 0.88, energyMax: 1 });
  });

  it("offers all 24 Camelot keys", () => {
    expect(ALL_KEYS).toHaveLength(24);
    expect(ALL_KEYS[0]).toBe("1A");
    expect(ALL_KEYS.at(-1)).toBe("12B");
  });

  it("formats a length as minutes and seconds", () => {
    expect(formatClock(0)).toBe("0:00");
    expect(formatClock(75)).toBe("1:15");
    expect(formatClock(3600)).toBe("60:00");
  });
});

describe("the track search request", () => {
  it("sends only what is set, plus a page size", () => {
    expect(trackQueryString({})).toBe("limit=24");
    const text = trackQueryString({ q: " night ", bpmMin: 118, keys: ["8A", "9A"], energyMax: 0.9, cursor: "abc", limit: 10 });
    const params = new URLSearchParams(text);
    expect(params.get("q")).toBe("night");
    expect(params.get("bpmMin")).toBe("118");
    expect(params.getAll("key")).toEqual(["8A", "9A"]);
    expect(params.get("energyMax")).toBe("0.9");
    expect(params.get("cursor")).toBe("abc");
    expect(params.get("limit")).toBe("10");
  });
});
