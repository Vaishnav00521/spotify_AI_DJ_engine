import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiError, mockApi, resetAuth, session } from "../test/api";
import { ApiError, getAccessToken, onSessionChange, refreshSession, request, setAccessToken } from "./http";

beforeEach(() => {
  resetAuth();
});

describe("access token handling", () => {
  it("sends the token as a bearer header", async () => {
    const api = mockApi({ "GET /users/me": () => ({ json: { ok: true } }) });
    setAccessToken("tok-123");
    await request("/users/me");
    expect(api.calls[0]?.headers.get("Authorization")).toBe("Bearer tok-123");
  });

  it("sends no header when there is no token", async () => {
    const api = mockApi({ "GET /tracks": () => ({ json: {} }) });
    await request("/tracks");
    expect(api.calls[0]?.headers.has("Authorization")).toBe(false);
  });

  it("never writes the token to web storage or document.cookie", async () => {
    mockApi({
      "POST /auth/refresh": () => ({ json: session({ accessToken: "secret-access-token" }) }),
    });
    await refreshSession();
    expect(getAccessToken()).toBe("secret-access-token");
    const everything = JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage }) + document.cookie;
    expect(everything).not.toContain("secret-access-token");
    expect(localStorage.length + sessionStorage.length).toBe(0);
  });

  it("always sends credentials so the refresh cookie travels", async () => {
    const api = mockApi({ "GET /tracks": () => ({ json: {} }) });
    await request("/tracks");
    expect(api.fn.mock.calls[0]?.[1]?.credentials).toBe("include");
  });
});

describe("refresh and retry", () => {
  it("refreshes once on a 401 and retries the original request with the new token", async () => {
    let first = true;
    const api = mockApi({
      "GET /users/me": (call) => {
        if (first) {
          first = false;
          return apiError(401, "TOKEN_EXPIRED", "expired");
        }
        return call.headers.get("Authorization") === "Bearer fresh"
          ? { json: { id: "u1" } }
          : apiError(401, "UNAUTHENTICATED", "bad token");
      },
      "POST /auth/refresh": () => ({ json: session({ accessToken: "fresh" }) }),
    });
    setAccessToken("stale");
    await expect(request("/users/me")).resolves.toEqual({ id: "u1" });
    expect(api.count("GET /users/me")).toBe(2);
    expect(api.count("POST /auth/refresh")).toBe(1);
    expect(getAccessToken()).toBe("fresh");
  });

  it("retries only once: a second 401 is final", async () => {
    const api = mockApi({
      "GET /users/me": () => apiError(401, "UNAUTHENTICATED", "no"),
      "POST /auth/refresh": () => ({ json: session() }),
    });
    await expect(request("/users/me")).rejects.toMatchObject({ status: 401 });
    expect(api.count("GET /users/me")).toBe(2);
    expect(api.count("POST /auth/refresh")).toBe(1);
  });

  it("gives up and announces a lost session when the refresh is refused", async () => {
    mockApi({
      "GET /users/me": () => apiError(401, "UNAUTHENTICATED", "no"),
      "POST /auth/refresh": () => apiError(401, "REFRESH_REUSED", "revoked"),
    });
    const heard = vi.fn();
    const off = onSessionChange(heard);
    setAccessToken("stale");
    await expect(request("/users/me")).rejects.toBeInstanceOf(ApiError);
    expect(heard).toHaveBeenCalledWith(null);
    expect(getAccessToken()).toBeNull();
    off();
  });

  it("shares one refresh between simultaneous callers (the server rotates tokens on every use)", async () => {
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => (release = resolve));
    const api = mockApi({
      "POST /auth/refresh": async () => {
        await gate;
        return { json: session() };
      },
    });
    const calls = [refreshSession(), refreshSession(), refreshSession()];
    release();
    const results = await Promise.all(calls);
    expect(api.count("POST /auth/refresh")).toBe(1);
    expect(results.every((r) => r?.accessToken === "access-token-1")).toBe(true);
  });

  it("many requests that all hit a 401 trigger a single refresh", async () => {
    const tokens = new Set<string>();
    const api = mockApi({
      "GET /tracks": (call) => {
        const header = call.headers.get("Authorization");
        if (header === "Bearer fresh") return { json: { ok: 1 } };
        tokens.add(header ?? "none");
        return apiError(401, "TOKEN_EXPIRED", "expired");
      },
      "POST /auth/refresh": () => ({ json: session({ accessToken: "fresh" }) }),
    });
    setAccessToken("stale");
    await Promise.all([request("/tracks"), request("/tracks"), request("/tracks"), request("/tracks")]);
    expect(api.count("POST /auth/refresh")).toBe(1);
  });

  it("does not refresh for sign-in itself, so a wrong password stays a wrong password", async () => {
    const api = mockApi({
      "POST /auth/login": () => apiError(401, "UNAUTHENTICATED", "Incorrect email or password."),
    });
    await expect(
      request("/auth/login", { method: "POST", form: { username: "a", password: "b" }, auth: false }),
    ).rejects.toMatchObject({ code: "UNAUTHENTICATED" });
    expect(api.count("POST /auth/refresh")).toBe(0);
  });

  it("uses a Web Lock around the refresh when the browser has one (so tabs take turns)", async () => {
    const request_ = vi.fn(async (_name: string, run: () => Promise<unknown>) => run());
    vi.stubGlobal("navigator", { ...navigator, locks: { request: request_ } });
    mockApi({ "POST /auth/refresh": () => ({ json: session() }) });
    await refreshSession();
    expect(request_).toHaveBeenCalledWith("aidj-refresh", expect.any(Function));
  });

  it("keeps the session when the server cannot be reached during a refresh", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const heard = vi.fn();
    const off = onSessionChange(heard);
    setAccessToken("still-good");
    expect(await refreshSession()).toBeNull();
    expect(heard).not.toHaveBeenCalled();
    expect(getAccessToken()).toBe("still-good");
    off();
  });
});

describe("errors", () => {
  it("turns the API's error shape into an ApiError with per-field messages", async () => {
    mockApi({
      "POST /lounges": () =>
        apiError(422, "VALIDATION_ERROR", "Some fields are invalid.", { maxParticipants: "bad", vibeProfile: "worse" }),
    });
    const error = await request("/lounges", { method: "POST", json: {} }).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 422,
      code: "VALIDATION_ERROR",
      fields: { maxParticipants: "bad", vibeProfile: "worse" },
    });
  });

  it("reads Retry-After from a 429", async () => {
    mockApi({
      "POST /lounges/join": () => ({
        status: 429,
        json: { error: { code: "RATE_LIMITED", message: "slow down", details: {} } },
        headers: { "Retry-After": "42" },
      }),
    });
    await expect(request("/lounges/join", { method: "POST", json: {} })).rejects.toMatchObject({
      code: "RATE_LIMITED",
      retryAfter: 42,
    });
  });

  it("survives an error body that is not JSON", async () => {
    mockApi({ "GET /tracks": () => new Response("<html>Bad gateway</html>", { status: 502 }) });
    await expect(request("/tracks")).rejects.toMatchObject({ status: 502, code: "ERROR" });
  });

  it("reports an unreachable server as status 0 with a human message", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const error = await request("/tracks").catch((e: unknown) => e);
    expect(error).toMatchObject({ status: 0, code: "NETWORK" });
    expect((error as ApiError).message).toMatch(/can't reach the server/i);
  });

  it("lets an aborted request surface as an abort, not a network error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new DOMException("aborted", "AbortError")));
    await expect(request("/tracks")).rejects.toMatchObject({ name: "AbortError" });
  });

  it("returns undefined for a 204", async () => {
    mockApi({ "POST /auth/logout": () => ({ status: 204 }) });
    await expect(request("/auth/logout", { method: "POST", auth: false })).resolves.toBeUndefined();
  });
});
