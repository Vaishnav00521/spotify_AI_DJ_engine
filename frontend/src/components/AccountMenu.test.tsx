import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import { useMotion } from "../motion/level";
import { useAuth } from "../state/auth";
import { mockApi, resetAuth, USER } from "../test/api";
import { AccountMenu } from "./AccountMenu";
import { AppHeader } from "./AppHeader";

beforeEach(() => {
  resetAuth();
  useAuth.setState({ status: "authenticated", user: { ...USER, role: "listener" } as never });
});

function open() {
  render(
    <MemoryRouter>
      <AppHeader />
    </MemoryRouter>,
  );
  return userEvent.click(screen.getByRole("button", { name: /^Account:/ }));
}

describe("AppHeader", () => {
  it("shows the product name as a link home and no other brand", () => {
    render(
      <MemoryRouter>
        <AppHeader />
      </MemoryRouter>,
    );
    expect(screen.getByRole("link", { name: "AI DJ Studio" })).toHaveAttribute("href", "/");
    expect(document.body.textContent?.toLowerCase()).not.toContain("spotify");
  });
});

describe("AccountMenu", () => {
  it("renders nothing when signed out", () => {
    useAuth.setState({ status: "anonymous", user: null });
    const { container } = render(<AccountMenu />);
    expect(container).toBeEmptyDOMElement();
  });

  it("opens to show who is signed in and the motion choices, with the current one selected", async () => {
    await open();
    const group = screen.getByRole("group", { name: "Account" });
    expect(group).toHaveTextContent("Robin");
    expect(group).toHaveTextContent("robin@example.com");
    const radios = screen.getAllByRole("radio");
    expect(radios.map((r) => (r as HTMLInputElement).value)).toEqual(["auto", "full", "reduced", "off"]);
    expect(screen.getByRole("radio", { name: "Off" })).toBeChecked();
    expect(screen.getByRole("button", { name: /^Account:/ })).toHaveAttribute("aria-expanded", "true");
  });

  it("saves the chosen motion level", async () => {
    await open();
    await userEvent.click(screen.getByRole("radio", { name: "Reduced" }));
    expect(useMotion.getState().setting).toBe("reduced");
    expect(window.localStorage.getItem("aidj.motion")).toBe("reduced");
    expect(screen.getByRole("radio", { name: "Reduced" })).toBeChecked();
  });

  it("closes with Escape and gives focus back to the button", async () => {
    await open();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("group", { name: "Account" })).toBeNull();
    expect(screen.getByRole("button", { name: /^Account:/ })).toHaveFocus();
  });

  it("closes when the pointer goes down outside it", async () => {
    await open();
    await userEvent.click(document.body);
    expect(screen.queryByRole("group", { name: "Account" })).toBeNull();
  });

  it("closes when keyboard focus leaves it", async () => {
    await open();
    await userEvent.tab();
    await userEvent.tab();
    await userEvent.tab();
    await userEvent.tab();
    await userEvent.tab();
    await userEvent.tab();
    await waitFor(() => expect(screen.queryByRole("group", { name: "Account" })).toBeNull());
  });

  it("signs out", async () => {
    const api = mockApi({ "POST /auth/logout": () => ({ status: 204 }) });
    await open();
    await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
    await waitFor(() => expect(api.count("POST /auth/logout")).toBe(1));
    expect(useAuth.getState().status).toBe("anonymous");
  });
});
