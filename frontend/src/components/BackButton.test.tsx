import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router";
import { describe, expect, it } from "vitest";

import { BackButton } from "./BackButton";

function Page({ name }: { name: string }) {
  const navigate = useNavigate();
  return (
    <div>
      <p>{name}</p>
      <BackButton />
      <button type="button" onClick={() => navigate("/second")}>
        Go forward
      </button>
    </div>
  );
}

function renderApp() {
  return render(
    <MemoryRouter initialEntries={["/"]}>
      <Routes>
        <Route path="/" element={<Page name="first" />} />
        <Route path="/second" element={<Page name="second" />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("BackButton", () => {
  it("is disabled on the first page of a visit and says why", () => {
    renderApp();
    const back = screen.getByRole("button", { name: "Go back" });
    expect(back).toBeDisabled();
    expect(back).toHaveAttribute("title", "Nothing to go back to");
  });

  it("goes back to the page before, then is disabled again", async () => {
    renderApp();
    await userEvent.click(screen.getByRole("button", { name: "Go forward" }));
    expect(screen.getByText("second")).toBeInTheDocument();
    const back = screen.getByRole("button", { name: "Go back" });
    expect(back).toBeEnabled();
    await userEvent.click(back);
    expect(screen.getByText("first")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Go back" })).toBeDisabled();
  });
});
