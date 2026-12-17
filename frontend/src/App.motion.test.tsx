import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "./App";
import { useMotion } from "./motion/level";
import { emit } from "./motion/signals";
import { apiError, emptyDashboard, mockApi, resetAuth, session } from "./test/api";

const HEALTH = { "GET /health": () => ({ json: { status: "ok", db: "ok" } }) };
const signedIn = { "POST /auth/refresh": () => ({ json: session() }) };

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

beforeEach(() => resetAuth());

describe("the app shell", () => {
  it("gives every signed-in page the same header with the product name and account menu", async () => {
    mockApi({ ...signedIn, ...HEALTH, "GET /users/me/dashboard": () => ({ json: emptyDashboard }) });
    renderAt("/");
    expect(await screen.findByRole("heading", { name: "Hi, Robin" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "AI DJ Studio" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("button", { name: /^Account:/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sign out" })).toBeNull();
  });

  it("does not show the header to a signed-out visitor", async () => {
    mockApi({ "POST /auth/refresh": () => apiError(401, "UNAUTHENTICATED", "No session.") });
    renderAt("/login");
    await screen.findByRole("heading", { name: "Sign in" });
    expect(screen.queryByRole("button", { name: /^Account:/ })).toBeNull();
  });

  it.each([
    ["/", "lobby"],
    ["/admin", "console"],
  ])("uses the %s backdrop on %s", async (path, variant) => {
    mockApi({
      ...signedIn,
      ...HEALTH,
      "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
      "GET /tracks": () => ({ json: { items: [], nextCursor: null } }),
      "GET /users/me/recommendations": () => ({ json: { items: [] } }),
    });
    renderAt(path);
    await screen.findByRole("button", { name: /^Account:/ });
    expect(screen.getByTestId("backdrop")).toHaveAttribute("data-variant", variant);
  });

  it("changes the motion level from the account menu and the page follows", async () => {
    mockApi({ ...signedIn, ...HEALTH, "GET /users/me/dashboard": () => ({ json: emptyDashboard }) });
    renderAt("/");
    await userEvent.click(await screen.findByRole("button", { name: /^Account:/ }));
    await userEvent.click(screen.getByRole("radio", { name: "Full" }));
    expect(document.documentElement.dataset.motion).toBe("full");
    await userEvent.click(screen.getByRole("radio", { name: "Off" }));
    expect(document.documentElement.dataset.motion).toBe("off");
  });

  it("flashes only when motion is full", async () => {
    mockApi({ "POST /auth/refresh": () => apiError(401, "UNAUTHENTICATED", "No session.") });
    renderAt("/login");
    await screen.findByRole("heading", { name: "Sign in" });
    act(() => emit("success"));
    expect(screen.queryByTestId("success-flash")).toBeNull();
    act(() => useMotion.setState({ setting: "full" }));
    act(() => emit("success"));
    expect(await screen.findByTestId("success-flash")).toHaveAttribute("aria-hidden", "true");
  });
});
