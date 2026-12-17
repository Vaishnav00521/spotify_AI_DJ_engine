import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "../App";
import { safeDestination } from "../components/RequireAuth";
import { getAccessToken } from "../api/http";
import { useAuth } from "../state/auth";
import { apiError, emptyDashboard, mockApi, resetAuth, session } from "../test/api";

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

const noSession = () => apiError(401, "UNAUTHENTICATED", "No session. Sign in.");

beforeEach(() => {
  resetAuth();
});

describe("safeDestination (open-redirect guard)", () => {
  it.each([
    ["/join/SP-9X2L", "/join/SP-9X2L"],
    ["/lounge/lg_1?tab=queue", "/lounge/lg_1?tab=queue"],
    ["/", "/"],
  ])("keeps the same-site path %s", (input, expected) => {
    expect(safeDestination(input)).toBe(expected);
  });

  it.each([
    "//evil.example",
    "https://evil.example",
    "/\\evil.example",
    "javascript:alert(1)",
    "evil.example",
    "",
    undefined,
    null,
    42,
  ])("falls back to / for %s", (input) => {
    expect(safeDestination(input)).toBe("/");
  });
});

describe("sign in", () => {
  it("signs in with the form-encoded fields the API expects and lands on the dashboard", async () => {
    const api = mockApi({
      "POST /auth/refresh": noSession,
      "POST /auth/login": () => ({ json: session() }),
      "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
      "GET /tracks": () => ({ json: { items: [], nextCursor: null } }),
      "GET /health": () => ({ json: { status: "ok", db: "ok" } }),
    });
    renderAt("/login");
    await userEvent.type(await screen.findByLabelText("Email"), "robin@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "Hi, Robin" })).toBeInTheDocument();
    const login = api.calls.find((c) => c.path === "/auth/login");
    expect(login?.form).toEqual({ username: "robin@example.com", password: "correct-horse-battery" });
    expect(getAccessToken()).toBe("access-token-1");
    expect(useAuth.getState().user?.displayName).toBe("Robin");
  });

  it("shows the server's message for a wrong password and keeps the user on the page", async () => {
    mockApi({
      "POST /auth/refresh": noSession,
      "POST /auth/login": () => apiError(401, "UNAUTHENTICATED", "Incorrect email or password."),
    });
    renderAt("/login");
    await userEvent.type(await screen.findByLabelText("Email"), "robin@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong-password-here");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect email or password.");
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(getAccessToken()).toBeNull();
  });

  it("checks the form before calling the server", async () => {
    const api = mockApi({ "POST /auth/refresh": noSession });
    renderAt("/login");
    await userEvent.click(await screen.findByRole("button", { name: "Sign in" }));
    expect(screen.getByText("Enter your email address.")).toBeInTheDocument();
    expect(screen.getByText("Enter your password.")).toBeInTheDocument();
    expect(api.count("POST /auth/login")).toBe(0);
  });

  it("tells the user how long to wait when rate limited", async () => {
    mockApi({
      "POST /auth/refresh": noSession,
      "POST /auth/login": () => ({
        status: 429,
        json: { error: { code: "RATE_LIMITED", message: "x", details: {} } },
        headers: { "Retry-After": "90" },
      }),
    });
    renderAt("/login");
    await userEvent.type(await screen.findByLabelText("Email"), "robin@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "whatever-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Try again in 90 seconds");
  });

  it("reports an unreachable server in plain words", async () => {
    mockApi({ "POST /auth/refresh": noSession });
    renderAt("/login");
    const { vi } = await import("vitest");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await userEvent.type(await screen.findByLabelText("Email"), "robin@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "whatever-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/can't reach the server/i);
  });

  it("goes straight to the dashboard if a refresh cookie already gives a session", async () => {
    mockApi({
      "POST /auth/refresh": () => ({ json: session() }),
      "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
      "GET /health": () => ({ json: { status: "ok", db: "ok" } }),
    });
    renderAt("/login");
    expect(await screen.findByRole("heading", { name: "Hi, Robin" })).toBeInTheDocument();
  });
});

describe("register", () => {
  async function fill(name: string, email: string, password: string) {
    await userEvent.type(await screen.findByLabelText("Display name"), name);
    await userEvent.type(screen.getByLabelText("Email"), email);
    await userEvent.type(screen.getByLabelText("Password"), password);
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
  }

  it("sends only name, email and password: never a role", async () => {
    const api = mockApi({
      "POST /auth/refresh": noSession,
      "POST /auth/register": () => ({ status: 201, json: session() }),
      "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
      "GET /health": () => ({ json: { status: "ok", db: "ok" } }),
    });
    renderAt("/register");
    await fill("Robin", "robin@example.com", "a-long-password");
    expect(await screen.findByRole("heading", { name: "Hi, Robin" })).toBeInTheDocument();
    expect(api.calls.find((c) => c.path === "/auth/register")?.json).toEqual({
      email: "robin@example.com",
      password: "a-long-password",
      displayName: "Robin",
    });
  });

  it.each([
    ["short password", "Robin", "robin@example.com", "short", "Use at least 10 characters."],
    ["bad email", "Robin", "not-an-email", "a-long-password", "Enter a valid email address."],
    ["no name", "   ", "robin@example.com", "a-long-password", "Use 1 to 40 characters."],
    ["over 72 bytes", "Robin", "robin@example.com", "é".repeat(37), "Use at most 72 bytes."],
  ])("refuses %s before calling the server", async (_label, name, email, password, message) => {
    const api = mockApi({ "POST /auth/refresh": noSession });
    renderAt("/register");
    await fill(name, email, password);
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(api.count("POST /auth/register")).toBe(0);
  });

  it("shows a server field error beside the field", async () => {
    mockApi({
      "POST /auth/refresh": noSession,
      "POST /auth/register": () => apiError(409, "EMAIL_TAKEN", "An account with that email already exists."),
    });
    renderAt("/register");
    await fill("Robin", "robin@example.com", "a-long-password");
    const email = await screen.findByLabelText("Email");
    await waitFor(() => expect(email).toHaveAttribute("aria-invalid", "true"));
    expect(screen.getByText("An account with that email already exists.")).toBeInTheDocument();
  });
});

describe("accessibility basics", () => {
  it("labels every field and links errors to their inputs", async () => {
    mockApi({ "POST /auth/refresh": noSession });
    renderAt("/login");
    await userEvent.click(await screen.findByRole("button", { name: "Sign in" }));
    const email = screen.getByLabelText("Email");
    const described = email.getAttribute("aria-describedby");
    expect(described).toBeTruthy();
    expect(document.getElementById(described ?? "")).toHaveTextContent("Enter your email address.");
  });
});
