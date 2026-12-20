import { render } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const instances: { start: ReturnType<typeof vi.fn>; stop: ReturnType<typeof vi.fn> }[] = [];

vi.mock("./client", () => ({
  RoomClient: class {
    start = vi.fn();
    stop = vi.fn();
    constructor() {
      instances.push(this);
    }
  },
}));

import { RoomClientProvider } from "./useRoomClient";

describe("RoomClientProvider", () => {
  beforeEach(() => {
    instances.length = 0;
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("opens one connection under StrictMode's double mount", () => {
    render(
      <StrictMode>
        <RoomClientProvider loungeId="lg_1">
          <div />
        </RoomClientProvider>
      </StrictMode>,
    );
    vi.advanceTimersByTime(10);
    expect(instances.length).toBe(2);
    expect(instances.filter((i) => i.start.mock.calls.length > 0).length).toBe(1);
    expect(instances.every((i) => i.stop.mock.calls.length === 0)).toBe(true);
  });

  it("stops the connection it started when the page closes", () => {
    const view = render(
      <RoomClientProvider loungeId="lg_1">
        <div />
      </RoomClientProvider>,
    );
    vi.advanceTimersByTime(10);
    view.unmount();
    expect(instances[0]!.start).toHaveBeenCalledTimes(1);
    expect(instances[0]!.stop).toHaveBeenCalledTimes(1);
  });

  it("never opens a connection for a page that closed at once", () => {
    const view = render(
      <RoomClientProvider loungeId="lg_1">
        <div />
      </RoomClientProvider>,
    );
    view.unmount();
    vi.advanceTimersByTime(10);
    expect(instances[0]!.start).not.toHaveBeenCalled();
  });
});
