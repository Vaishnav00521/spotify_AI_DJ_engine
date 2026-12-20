import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

beforeEach(() => {
  vi.resetModules();
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

describe("resolveApiUrl", () => {
  it("resolves against the configured API address", async () => {
    vi.stubEnv("VITE_API_URL", "https://api.example.test");
    const { resolveApiUrl } = await import("./base");
    expect(resolveApiUrl("/media/audio/a.ogg")).toBe("https://api.example.test/media/audio/a.ogg");
  });

  it("resolves against the page origin when the API address is empty", async () => {
    vi.stubEnv("VITE_API_URL", "");
    const { API_URL, resolveApiUrl } = await import("./base");
    expect(API_URL).toBe("");
    expect(resolveApiUrl("/media/audio/a.ogg")).toBe(`${window.location.origin}/media/audio/a.ogg`);
  });

  it("is same-origin in a production build with nothing configured", async () => {
    vi.stubEnv("VITE_API_URL", undefined as unknown as string);
    vi.stubEnv("DEV", false);
    const { API_URL } = await import("./base");
    expect(API_URL).toBe("");
  });

  it("falls back to the local API when nothing is configured", async () => {
    vi.stubEnv("VITE_API_URL", undefined as unknown as string);
    const { resolveApiUrl } = await import("./base");
    expect(resolveApiUrl("/media/x.ogg")).toBe("http://localhost:8000/media/x.ogg");
  });
});
