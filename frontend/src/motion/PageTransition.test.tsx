import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Link, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";

import { focusHeading, PageTransition } from "./PageTransition";

function Shell() {
  return (
    <>
      <nav>
        <Link to="/b">Go to B</Link>
        <input aria-label="Search" />
      </nav>
      <PageTransition />
    </>
  );
}

function renderApp(start = "/a") {
  return render(
    <MemoryRouter initialEntries={[start]}>
      <Routes>
        <Route element={<Shell />}>
          <Route path="/a" element={<main><h1>Page A</h1></main>} />
          <Route path="/b" element={<main><h1>Page B</h1></main>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

describe("focusHeading", () => {
  it("focuses the page heading and makes it focusable by script only", () => {
    render(<main><h1>Title</h1></main>);
    expect(focusHeading()).toBe(true);
    const h1 = screen.getByRole("heading", { name: "Title" });
    expect(h1).toHaveFocus();
    expect(h1).toHaveAttribute("tabindex", "-1");
  });

  it("does not take focus away from something the user is already using", () => {
    render(<><input aria-label="Search" /><main><h1>Title</h1></main></>);
    screen.getByLabelText("Search").focus();
    expect(focusHeading()).toBe(true);
    expect(screen.getByLabelText("Search")).toHaveFocus();
  });

  it("reports that there is no heading yet", () => {
    render(<main>Loading</main>);
    expect(focusHeading()).toBe(false);
  });
});

describe("PageTransition", () => {
  it("does not move focus on the first page load", () => {
    renderApp();
    expect(screen.getByRole("heading", { name: "Page A" })).not.toHaveFocus();
  });

  it("moves focus to the new page's heading after navigating, and scrolls to the top", async () => {
    renderApp();
    await userEvent.click(screen.getByRole("link", { name: "Go to B" }));
    expect(await screen.findByRole("heading", { name: "Page B" })).toBeInTheDocument();
    await waitFor(() => expect(window.scrollTo).toHaveBeenCalledWith(0, 0));
  });

  it("moves focus to the heading when nothing else holds it", async () => {
    renderApp();
    (document.activeElement as HTMLElement | null)?.blur();
    await act(async () => {
      document.querySelector<HTMLAnchorElement>("a")?.click();
    });
    await waitFor(() => expect(screen.getByRole("heading", { name: "Page B" })).toHaveFocus(), { timeout: 2000 });
  });
});
