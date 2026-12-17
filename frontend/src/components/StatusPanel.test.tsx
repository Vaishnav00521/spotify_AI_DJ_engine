import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import StatusPanel from "./StatusPanel";

function stubFetch(impl: () => Promise<Response>) {
  const fn = vi.fn(impl);
  vi.stubGlobal("fetch", fn);
  return fn;
}

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }));

describe("status panel", () => {
  it("shows a loading state, then online and connected", async () => {
    stubFetch(() => json({ status: "ok", db: "ok" }));
    render(<StatusPanel />);
    expect(screen.getByRole("status", { name: "Checking the API" })).toBeInTheDocument();
    expect(await screen.findByText("● online")).toBeInTheDocument();
    expect(screen.getByText("● connected")).toBeInTheDocument();
  });

  it("shows degraded when the API reports the database down (HTTP 503)", async () => {
    stubFetch(() => json({ status: "degraded", db: "unreachable" }, 503));
    render(<StatusPanel />);
    expect(await screen.findByText("▲ degraded")).toBeInTheDocument();
    expect(screen.getByText("■ unreachable")).toBeInTheDocument();
  });

  it("explains the problem and lets the user retry when the API cannot be reached", async () => {
    const fetchMock = stubFetch(() => Promise.reject(new TypeError("Failed to fetch")));
    render(<StatusPanel />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Can't reach the API");

    fetchMock.mockImplementation(() => json({ status: "ok", db: "ok" }));
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("● online")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("treats a malformed response as unreachable", async () => {
    stubFetch(() => json({ hello: "world" }));
    render(<StatusPanel />);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });
});
