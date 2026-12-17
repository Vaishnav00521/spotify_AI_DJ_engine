import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "./App";
import { apiError, mockApi, resetAuth } from "./test/api";

function renderAt(path = "/") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  resetAuth();
});

describe("routing", () => {
  it("shows a not-found page with a way back", () => {
    renderAt("/nowhere");
    expect(screen.getByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to the start" })).toHaveAttribute("href", "/");
  });

  it("sends a signed-out visitor from the dashboard to the sign-in page", async () => {
    mockApi({ "POST /auth/refresh": () => apiError(401, "UNAUTHENTICATED", "No session. Sign in.") });
    renderAt("/");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  });

  it("shows the product name, never another brand", async () => {
    mockApi({ "POST /auth/refresh": () => apiError(401, "UNAUTHENTICATED", "No session.") });
    renderAt("/login");
    expect(await screen.findByText("AI DJ Studio")).toBeInTheDocument();
    expect(document.body.textContent?.toLowerCase()).not.toContain("spotify");
  });

  it("keeps the sign-in and register pages reachable without a session", async () => {
    mockApi({ "POST /auth/refresh": () => apiError(401, "UNAUTHENTICATED", "No session.") });
    renderAt("/register");
    expect(await screen.findByRole("heading", { name: "Create your account" })).toBeInTheDocument();
  });
});
