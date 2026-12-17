import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "../App";
import { useMotion } from "../motion/level";
import { onSignal, scene, setCalm, type Signal } from "../motion/signals";
import { apiError, emptyDashboard, mockApi, resetAuth, session } from "../test/api";

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

const risers = () => [...document.querySelectorAll("h1 .rise-in, form .rise-in, .rise-in:has(form)")];

const noSession = () => apiError(401, "UNAUTHENTICATED", "No session. Sign in.");

function listen() {
  const seen: Signal[] = [];
  const off = onSignal((s) => seen.push(s));
  return { seen, off };
}

beforeEach(() => {
  resetAuth();
  window.sessionStorage.clear();
  setCalm(false);
});

describe("the sign-in scene", () => {
  it("shows the product name exactly once and no other brand", async () => {
    mockApi({ "POST /auth/refresh": noSession });
    renderAt("/login");
    expect(await screen.findAllByText("AI DJ Studio")).toHaveLength(1);
    expect(document.body.textContent?.toLowerCase()).not.toContain("spotify");
  });

  it("keeps one scene while moving between sign in and create account", async () => {
    mockApi({ "POST /auth/refresh": noSession });
    renderAt("/login");
    const preview = await screen.findByTestId("live-preview");
    await userEvent.click(screen.getByRole("link", { name: "Create an account" }));
    expect(await screen.findByRole("heading", { name: "Create your account" })).toBeInTheDocument();
    expect(screen.getByTestId("live-preview")).toBe(preview);
    await userEvent.click(screen.getByRole("link", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  });

  it("picks the stage backdrop for both pages", async () => {
    mockApi({ "POST /auth/refresh": noSession });
    renderAt("/register");
    await screen.findByRole("heading", { name: "Create your account" });
    expect(screen.getByTestId("backdrop")).toHaveAttribute("data-variant", "stage");
  });

  it("describes the sign-in page to assistive technology in words, not decoration", async () => {
    mockApi({ "POST /auth/refresh": noSession });
    renderAt("/login");
    await screen.findByRole("heading", { name: "Sign in" });
    expect(screen.getByRole("region", { name: "About AI DJ Studio" })).toHaveTextContent("an AI DJ explains every pick");
    expect(screen.getByTestId("backdrop")).toHaveAttribute("aria-hidden", "true");
  });
});

describe("password field", () => {
  it("reveals and hides the password with a labelled toggle", async () => {
    mockApi({ "POST /auth/refresh": noSession });
    renderAt("/login");
    const password = await screen.findByLabelText("Password");
    expect(password).toHaveAttribute("type", "password");
    const toggle = screen.getByRole("button", { name: "Show password" });
    expect(toggle).toHaveAttribute("aria-pressed", "false");
    await userEvent.click(toggle);
    expect(password).toHaveAttribute("type", "text");
    expect(screen.getByRole("button", { name: "Hide password" })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(screen.getByRole("button", { name: "Hide password" }));
    expect(password).toHaveAttribute("type", "password");
  });

  it("calms the scene while the password has focus and restores it afterwards", async () => {
    mockApi({ "POST /auth/refresh": noSession });
    renderAt("/login");
    const password = await screen.findByLabelText("Password");
    await userEvent.click(password);
    expect(scene.calm).toBe(true);
    await userEvent.click(screen.getByLabelText("Email"));
    expect(scene.calm).toBe(false);
  });

  it("never lets the password value reach the scene", async () => {
    mockApi({ "POST /auth/refresh": noSession });
    renderAt("/login");
    const { seen, off } = listen();
    await userEvent.type(await screen.findByLabelText("Password"), "hunter2-hunter2");
    off();
    expect(seen.length).toBe("hunter2-hunter2".length);
    expect(seen.every((s) => s === "keystroke")).toBe(true);
  });
});

describe("signals to the scene", () => {
  it("sends error and a flash border for a form the server never sees", async () => {
    const api = mockApi({ "POST /auth/refresh": noSession });
    renderAt("/login");
    const { seen, off } = listen();
    await userEvent.click(await screen.findByRole("button", { name: "Sign in" }));
    off();
    expect(seen).toContain("error");
    expect(api.count("POST /auth/login")).toBe(0);
    await waitFor(() => expect(document.querySelector("form")?.closest(".glass-card")?.className).toContain("border-coral"));
  });

  it("sends error for a wrong password and success for the right one", async () => {
    let correct = false;
    mockApi({
      "POST /auth/refresh": noSession,
      "POST /auth/login": () => (correct ? { json: session() } : apiError(401, "UNAUTHENTICATED", "Incorrect email or password.")),
      "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
      "GET /health": () => ({ json: { status: "ok", db: "ok" } }),
    });
    renderAt("/login");
    await userEvent.type(await screen.findByLabelText("Email"), "robin@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong-password");
    const { seen, off } = listen();
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect email or password.");
    expect(seen.filter((s) => s === "error")).toHaveLength(1);
    correct = true;
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Hi, Robin" })).toBeInTheDocument();
    off();
    expect(seen).toContain("success");
  });
});

describe("rate limiting", () => {
  it("disables the button with a countdown ring using the server's wait time", async () => {
    mockApi({
      "POST /auth/refresh": noSession,
      "POST /auth/login": () => ({
        status: 429,
        json: { error: { code: "RATE_LIMITED", message: "x", details: {} } },
        headers: { "Retry-After": "30" },
      }),
    });
    renderAt("/login");
    await userEvent.type(await screen.findByLabelText("Email"), "robin@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "whatever-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Available again in 30 seconds")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Sign in/ })).toBeDisabled();
    expect(screen.getByRole("alert")).toHaveTextContent("Try again in 30 seconds");
  });
});

describe("create account", () => {
  it("shows a strength meter as the password is typed, never as the only signal", async () => {
    mockApi({ "POST /auth/refresh": noSession });
    renderAt("/register");
    const password = await screen.findByLabelText("Password");
    expect(screen.queryByRole("meter")).toBeNull();
    await userEvent.type(password, "short");
    expect(screen.getByRole("meter", { name: "Password strength" })).toHaveAttribute("aria-valuetext", "Too short");
    await userEvent.clear(password);
    await userEvent.type(password, "Fourteen-Chars-9");
    expect(screen.getByRole("meter", { name: "Password strength" })).toHaveAttribute("aria-valuetext", "Strong");
    expect(screen.getByText("At least 10 characters.")).toBeInTheDocument();
  });
});

describe("entrance", () => {
  it("plays once with a real heading name, then not again within five minutes", async () => {
    act(() => useMotion.setState({ setting: "full" }));
    mockApi({ "POST /auth/refresh": noSession });
    const first = renderAt("/login");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(risers().length).toBeGreaterThan(5);
    first.unmount();
    renderAt("/login");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(risers().length).toBe(0);
  });

  it("does not play at all when motion is off", async () => {
    mockApi({ "POST /auth/refresh": noSession });
    renderAt("/login");
    await screen.findByRole("heading", { name: "Sign in" });
    expect(risers().length).toBe(0);
  });

  it("works with the form under reduced motion", async () => {
    act(() => useMotion.setState({ setting: "reduced" }));
    mockApi({ "POST /auth/refresh": noSession });
    renderAt("/login");
    const email = await screen.findByLabelText("Email");
    await userEvent.type(email, "a@b.co");
    await waitFor(() => expect(email).toHaveValue("a@b.co"));
  });
});
