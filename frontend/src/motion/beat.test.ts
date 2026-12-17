import { renderHook } from "@testing-library/react";
import { act } from "react";
import { beforeEach, describe, expect, it } from "vitest";

import type { NowPlaying } from "../room/protocol";
import { resetRoom, useRoom } from "../room/store";
import { beatFrame, beatIndex, beatPhase, flashBpm, freeBeat, pulseCurve, useBeatSource } from "./beat";

describe("beat maths", () => {
  it("has phase 0 on the beat and half a beat in between", () => {
    expect(beatPhase(0, 120)).toBeCloseTo(0);
    expect(beatPhase(0.25, 120)).toBeCloseTo(0.5);
    expect(beatPhase(0.5, 120)).toBeCloseTo(0);
  });

  it("counts beats and wraps the bar at four", () => {
    expect(beatIndex(2, 120)).toBe(4);
    expect(beatFrame(2, 120).bar).toBe(0);
    expect(beatFrame(2.5, 120).bar).toBe(1);
    expect(beatFrame(3.5, 120).bar).toBe(3);
  });

  it("peaks on the beat and fades away", () => {
    expect(pulseCurve(0)).toBe(1);
    expect(pulseCurve(0.5)).toBeLessThan(0.1);
    expect(pulseCurve(0.2)).toBeLessThan(pulseCurve(0.1));
  });

  it("halves the flash rate above 160 BPM so nothing flashes more than three times a second", () => {
    expect(flashBpm(124)).toBe(124);
    expect(flashBpm(160)).toBe(160);
    expect(flashBpm(172)).toBe(86);
    const flashesPerSecond = (bpm: number) => {
      let flashes = 0;
      let last = beatFrame(0, bpm).index;
      for (let t = 0.001; t <= 10; t += 0.001) {
        const index = beatFrame(t, bpm).index;
        if (index !== last) flashes += 1;
        last = index;
      }
      return flashes / 10;
    };
    for (const bpm of [60, 124, 160, 172, 200, 240]) expect(flashesPerSecond(bpm)).toBeLessThanOrEqual(3);
  });

  it("gives every client the same frame for the same clock reading", () => {
    const a = freeBeat(124);
    const b = freeBeat(124);
    expect(a.frame(123456)).toEqual(b.frame(123456));
  });
});

function playing(over: Partial<NowPlaying> = {}): NowPlaying {
  return { trackId: "t1", startedAt: 10_000, durationSeconds: 200, currentTs: 0, phase: "playing", stateVersion: 1, ...over };
}

function setRoom(nowPlaying: NowPlaying | null, connection: "live" | "closed" = "live", offset = 0) {
  act(() => {
    useRoom.setState({
      nowPlaying,
      connection,
      clockOffsetMs: offset,
      tracks: { t1: { title: "Night Drive", artist: "Nova Circuit", durationSeconds: 200, audioUrl: null, acoustic: { bpm: 120, camelotKey: "8A", energy: 0.8, valence: 0.6 } } },
    });
  });
}

describe("useBeatSource", () => {
  beforeEach(() => resetRoom());

  it("is null when nothing is playing, the socket is not live, or the DJ is still choosing", () => {
    const { result } = renderHook(() => useBeatSource());
    expect(result.current).toBeNull();
    setRoom(playing(), "closed");
    expect(result.current).toBeNull();
    setRoom(playing({ phase: "awaiting_selection" }));
    expect(result.current).toBeNull();
  });

  it("follows the synced position, so a client with a different clock offset still agrees", () => {
    setRoom(playing(), "live", 0);
    const { result, rerender } = renderHook(() => useBeatSource());
    expect(result.current?.bpm).toBe(120);
    expect(result.current?.energy).toBe(0.8);
    const server = result.current?.frame(10_000 + 2250);
    expect(server?.index).toBe(4);
    setRoom(playing(), "live", 500);
    rerender();
    const skewed = result.current?.frame(10_000 + 2250 - 500);
    expect(skewed).toEqual(server);
  });
});
