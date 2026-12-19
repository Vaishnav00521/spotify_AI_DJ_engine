import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";

import { resetActivity } from "../motion/activity";
import { resetCoverCache } from "../components/tracks/coverImage";
import { useMotion } from "../motion/level";
import { useToasts } from "../motion/toast";
import { useLikes } from "../state/likes";
import { usePreview } from "../state/preview";
import { useStartLounge } from "../state/startLounge";

if (!HTMLDialogElement.prototype.showModal) {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    if (!this.hasAttribute("open")) return;
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
}

beforeEach(() => {
  window.localStorage.clear();
  window.scrollTo = vi.fn();
  useMotion.setState({ setting: testLevel(), osReduced: false, quality: 1 });
  useToasts.setState({ toasts: [] });
  useLikes.getState().reset();
  usePreview.getState().stop();
  useStartLounge.getState().close();
  resetActivity();
  resetCoverCache();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

class InertWebSocket {
  static readonly OPEN = 1;
  readyState = 0;
  onopen = null;
  onmessage = null;
  onclose = null;
  onerror = null;
  send() {}
  close() {}
}
beforeEach(() => {
  vi.stubGlobal("WebSocket", InertWebSocket);
});

beforeEach(() => {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(() => Promise.resolve());
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => undefined);
  vi.spyOn(HTMLMediaElement.prototype, "load").mockImplementation(() => undefined);
});

function testLevel(): "off" | "reduced" {
  return process.env.MOTION_TEST_LEVEL === "reduced" ? "reduced" : "off";
}
