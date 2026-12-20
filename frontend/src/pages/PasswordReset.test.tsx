import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "../App";
import { apiError, mockApi, resetAuth, session, USER } from "../test/api";

const noSession = () => apiError(401, "UNAUTHENTICATED", "No session. Sign in.");
const TOKEN = "t".repeat(43);

function Where() {
  const { pathname, hash } = useLocation();
  return <p data-testid="where">{`${pathname}${hash}`}</p>;
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
      <Where />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  resetAuth();
});

describe("forgot password", () => {
  it("is reachable from the sign-in page and explains how to get a link", async () => {
    mockApi({ "POST /auth/refresh": noSession });
    renderAt("/login");
    await userEvent.click(await screen.findByRole("link", { name: "Forgot your password?" }));
    expect(await screen.findByRole("heading", { name: "Locked out?" })).toBeInTheDocument();
    expect(screen.getByText(/ask an admin/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to sign in" })).toBeInTheDocument();
  });
});

describe("reset password", () => {
  it("sends the token from the link with the new password and then offers sign in", async () => {
    const api = mockApi({
      "POST /auth/refresh": noSession,
      "POST /auth/password-reset": () => ({ status: 204 }),
    });
    renderAt(`/reset-password#token=${TOKEN}`);
    await userEvent.type(await screen.findByLabelText("New password"), "a-brand-new-passphrase");
    await userEvent.type(screen.getByLabelText("Repeat the password"), "a-brand-new-passphrase");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("heading", { name: "Password changed" })).toBeInTheDocument();
    const call = api.calls.find((c) => c.path === "/auth/password-reset");
    expect(call?.json).toEqual({ token: TOKEN, newPassword: "a-brand-new-passphrase" });
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login");
  });

  it("removes the token from the address bar as soon as the page loads", async () => {
    mockApi({ "POST /auth/refresh": noSession });
    renderAt(`/reset-password#token=${TOKEN}`);
    await screen.findByLabelText("New password");
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent(/^\/reset-password$/));
  });

  it("refuses two different passwords without calling the server", async () => {
    const api = mockApi({ "POST /auth/refresh": noSession });
    renderAt(`/reset-password#token=${TOKEN}`);
    await userEvent.type(await screen.findByLabelText("New password"), "a-brand-new-passphrase");
    await userEvent.type(screen.getByLabelText("Repeat the password"), "another-passphrase-x");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByText("The two passwords differ.")).toBeInTheDocument();
    expect(api.count("POST /auth/password-reset")).toBe(0);
  });

  it("refuses a short password without calling the server", async () => {
    const api = mockApi({ "POST /auth/refresh": noSession });
    renderAt(`/reset-password#token=${TOKEN}`);
    await userEvent.type(await screen.findByLabelText("New password"), "short");
    await userEvent.type(screen.getByLabelText("Repeat the password"), "short");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByText(/^Use at least/)).toBeInTheDocument();
    expect(api.count("POST /auth/password-reset")).toBe(0);
  });

  it("shows the server's message for an expired or used link", async () => {
    mockApi({
      "POST /auth/refresh": noSession,
      "POST /auth/password-reset": () =>
        apiError(400, "INVALID_RESET_TOKEN", "This reset link is invalid or has expired."),
    });
    renderAt(`/reset-password#token=${TOKEN}`);
    await userEvent.type(await screen.findByLabelText("New password"), "a-brand-new-passphrase");
    await userEvent.type(screen.getByLabelText("Repeat the password"), "a-brand-new-passphrase");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("This reset link is invalid or has expired.");
  });

  it("asks for the full link when the token is missing", async () => {
    mockApi({ "POST /auth/refresh": noSession });
    renderAt("/reset-password");
    expect(await screen.findByRole("heading", { name: "Reset link needed" })).toBeInTheDocument();
    expect(screen.queryByLabelText("New password")).toBeNull();
    expect(screen.getByRole("link", { name: "How to get a link" })).toHaveAttribute("href", "/forgot-password");
  });
});

describe("admin password reset form", () => {
  const admin = () => ({ json: session({ user: { ...USER, role: "admin" } }) });

  it("creates a link for an email and shows it once with a copy button", async () => {
    const api = mockApi({
      "POST /auth/refresh": admin,
      "GET /tracks": () => ({ json: { items: [], nextCursor: null } }),
      "GET /health": () => ({ json: { status: "ok", db: "ok" } }),
      "POST /admin/password-resets": () => ({
        status: 201,
        json: { token: TOKEN, expiresAt: "2026-12-20T12:00:00Z", path: `/reset-password#token=${TOKEN}` },
      }),
    });
    renderAt("/admin");
    await userEvent.type(await screen.findByLabelText("Account email"), "forgetful@example.com");
    await userEvent.click(screen.getByRole("button", { name: "Create reset link" }));
    const field = await screen.findByLabelText("Reset link");
    expect((field as HTMLInputElement).value).toBe(`${window.location.origin}/reset-password#token=${TOKEN}`);
    expect(api.calls.find((c) => c.path === "/admin/password-resets")?.json).toEqual({ email: "forgetful@example.com" });
    expect(screen.getByRole("button", { name: "Copy link" })).toBeInTheDocument();
  });

  it("shows the server's message when no account has that email", async () => {
    mockApi({
      "POST /auth/refresh": admin,
      "GET /tracks": () => ({ json: { items: [], nextCursor: null } }),
      "GET /health": () => ({ json: { status: "ok", db: "ok" } }),
      "POST /admin/password-resets": () => apiError(404, "NOT_FOUND", "No account has that email."),
    });
    renderAt("/admin");
    await userEvent.type(await screen.findByLabelText("Account email"), "nobody@example.com");
    await userEvent.click(screen.getByRole("button", { name: "Create reset link" }));
    expect(await screen.findByText("No account has that email.")).toBeInTheDocument();
    expect(screen.queryByLabelText("Reset link")).toBeNull();
  });
});
