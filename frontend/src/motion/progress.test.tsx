import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { getAccessToken } from "../api/http";
import { mockApi } from "../test/api";
import { activityCount, beginActivity, endActivity } from "./activity";
import { useMotion } from "./level";
import { SHOW_AFTER_MS, TopProgress } from "./TopProgress";

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("TopProgress", () => {
  it("never appears for a request that finishes quickly", () => {
    act(() => useMotion.setState({ setting: "full" }));
    render(<TopProgress />);
    act(() => beginActivity());
    act(() => void vi.advanceTimersByTime(SHOW_AFTER_MS - 50));
    act(() => endActivity());
    act(() => void vi.advanceTimersByTime(500));
    expect(screen.queryByTestId("top-progress")).toBeNull();
  });

  it("appears for a slow request and goes away when it finishes", () => {
    act(() => useMotion.setState({ setting: "full" }));
    render(<TopProgress />);
    act(() => beginActivity());
    act(() => void vi.advanceTimersByTime(SHOW_AFTER_MS + 10));
    expect(screen.getByTestId("top-progress")).toHaveAttribute("aria-hidden", "true");
    act(() => endActivity());
    expect(screen.queryByTestId("top-progress")).toBeNull();
  });

  it("stays out of the way entirely when motion is off", () => {
    render(<TopProgress />);
    act(() => beginActivity());
    act(() => void vi.advanceTimersByTime(2000));
    expect(screen.queryByTestId("top-progress")).toBeNull();
  });

  it("counts several requests and never goes below zero", () => {
    beginActivity();
    beginActivity();
    expect(activityCount()).toBe(2);
    endActivity();
    endActivity();
    endActivity();
    expect(activityCount()).toBe(0);
  });
});

describe("request tracking", () => {
  it("counts a real API call while it is in flight and releases it afterwards, even on failure", async () => {
    vi.useRealTimers();
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => (release = resolve));
    mockApi({
      "GET /users/me/dashboard": async () => {
        await gate;
        return { json: { activeLounges: [], pastLounges: [], tasteProfile: null } };
      },
    });
    const { fetchDashboard } = await import("../api/endpoints");
    const pending = fetchDashboard();
    await Promise.resolve();
    expect(activityCount()).toBe(1);
    release();
    await pending;
    expect(activityCount()).toBe(0);

    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("down")));
    await expect(fetchDashboard()).rejects.toBeDefined();
    expect(activityCount()).toBe(0);
    expect(getAccessToken()).toBeNull();
  });
});
