import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "../App";
import { apiError, mockApi, resetAuth, session } from "../test/api";

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  resetAuth();
});

describe("every page has a back button", () => {
  it.each(["/login", "/register", "/forgot-password", "/reset-password", "/no/such/page"])(
    "signed out: %s",
    async (path) => {
      mockApi({ "POST /auth/refresh": () => apiError(401, "UNAUTHENTICATED", "No session. Sign in.") });
      renderAt(path);
      expect(await screen.findByRole("button", { name: "Go back" })).toBeInTheDocument();
    },
  );

  it.each([
    "/",
    "/library",
    "/liked",
    "/profile",
    "/admin",
    "/tracks/t_2001",
    "/join/SP-9X2L",
    "/lounge/lg_1",
    "/lounges/lg_1/analytics",
  ])("signed in: %s", async (path) => {
    mockApi({ "POST /auth/refresh": () => ({ json: session() }) });
    renderAt(path);
    expect(await screen.findByRole("button", { name: "Go back" })).toBeInTheDocument();
  });
});
