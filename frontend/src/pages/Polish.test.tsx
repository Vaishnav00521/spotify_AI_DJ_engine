import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { readFileSync } from "node:fs";
import { useState } from "react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "../App";
import CreateLoungeDialog from "../components/CreateLoungeDialog";
import { EmptyQueue } from "../motion/EmptyQueue";
import { useMotion } from "../motion/level";
import { LogoMark } from "../motion/LogoMark";
import { useToasts } from "../motion/toast";
import { FakeSocket, installFakeWebSocket, snapshot } from "../test/socket";
import { apiError, mockApi, resetAuth, session, USER } from "../test/api";
import { resetRoom } from "../room/store";

const HEALTH = { "GET /health": () => ({ json: { status: "ok", db: "ok" } }) };
const signedIn = (role = "listener") => ({ "POST /auth/refresh": () => ({ json: session({ user: { ...USER, role } }) }) });
const TRACKS = { items: [{ trackId: "t_2001", title: "Night Drive", artist: "Neon Harbor", durationSeconds: 214, audioAssetUrl: null, acoustic: { bpm: 124, camelotKey: "8A", energy: 0.78, valence: 0.65 } }], nextCursor: null };

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

function setLevel(setting: "full" | "reduced" | "off") {
  act(() => useMotion.setState({ setting }));
}

beforeEach(() => {
  resetAuth();
  resetRoom();
});

function Harness({ initial = true }: { initial?: boolean }) {
  const [open, setOpen] = useState(initial);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>reopen</button>
      <button type="button" onClick={() => setOpen(false)}>shut</button>
      <CreateLoungeDialog open={open} onClose={() => setOpen(false)} onCreated={() => undefined} />
    </>
  );
}

describe("the create dialog closing", () => {
  beforeEach(() => {
    mockApi({ "GET /tracks": () => ({ json: TRACKS }) });
  });

  it("closes at once when motion is off", async () => {
    render(<Harness />);
    const dialog = document.querySelector("dialog") as HTMLDialogElement;
    expect(dialog.open).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "shut", hidden: true }));
    expect(dialog.open).toBe(false);
    expect(dialog.hasAttribute("data-closing")).toBe(false);
  });

  it("plays a short exit in Full before it closes, then clears the marker", async () => {
    setLevel("full");
    render(<Harness />);
    const dialog = document.querySelector("dialog") as HTMLDialogElement;
    await userEvent.click(screen.getByRole("button", { name: "shut", hidden: true }));
    expect(dialog.open).toBe(true);
    expect(dialog.dataset.closing).toBe("true");
    await waitFor(() => expect(dialog.open).toBe(false), { timeout: 1000 });
    expect(dialog.hasAttribute("data-closing")).toBe(false);
  });

  it("turns Escape into the same exit instead of cutting it off", async () => {
    setLevel("full");
    render(<Harness />);
    const dialog = document.querySelector("dialog") as HTMLDialogElement;
    const cancel = new Event("cancel", { cancelable: true });
    act(() => {
      dialog.dispatchEvent(cancel);
    });
    expect(cancel.defaultPrevented).toBe(true);
    expect(dialog.dataset.closing).toBe("true");
    await waitFor(() => expect(dialog.open).toBe(false), { timeout: 1000 });
  });

  it("leaves Escape to the browser when motion is not full", () => {
    setLevel("reduced");
    render(<Harness />);
    const dialog = document.querySelector("dialog") as HTMLDialogElement;
    const cancel = new Event("cancel", { cancelable: true });
    act(() => {
      dialog.dispatchEvent(cancel);
    });
    expect(cancel.defaultPrevented).toBe(false);
  });

  it("stays open if it is reopened during the exit", async () => {
    setLevel("full");
    render(<Harness />);
    const dialog = document.querySelector("dialog") as HTMLDialogElement;
    await userEvent.click(screen.getByRole("button", { name: "shut", hidden: true }));
    await userEvent.click(screen.getByRole("button", { name: "reopen", hidden: true }));
    await new Promise((resolve) => setTimeout(resolve, 300));
    expect(dialog.open).toBe(true);
    expect(dialog.hasAttribute("data-closing")).toBe(false);
  });
});

describe("the logo mark on a problem screen", () => {
  it("skips once when asked and not otherwise", () => {
    const { container, rerender } = render(<LogoMark skip />);
    expect(container.querySelector("svg")?.getAttribute("class")).toContain("logo-skip");
    rerender(<LogoMark />);
    expect(container.querySelector("svg")?.getAttribute("class")).not.toContain("logo-skip");
  });

  it("is on the not-found page, which keeps its words and link", async () => {
    mockApi({ ...HEALTH, ...signedIn() });
    const { container } = renderAt("/nowhere");
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    expect(container.querySelector("svg.logo-skip")).not.toBeNull();
    expect(screen.getByRole("link", { name: "Back to the start" })).toHaveAttribute("href", "/");
    expect(screen.getByTestId("backdrop").dataset.variant).toBe("calm");
  });

  it("is on the admin refusal and the summary error, with the alert intact", async () => {
    mockApi({ ...HEALTH, ...signedIn("listener") });
    const { container, unmount } = renderAt("/admin");
    expect(await screen.findByRole("alert")).toHaveTextContent("You don't have access to this page.");
    expect(container.querySelector("svg.logo-skip")).not.toBeNull();
    unmount();
    resetAuth();
    mockApi({ ...HEALTH, ...signedIn(), "GET /analytics/lounges/lg_a": () => apiError(403, "FORBIDDEN", "no") });
    const second = renderAt("/lounges/lg_a/analytics");
    expect(await screen.findByRole("alert")).toHaveTextContent("You can only see the summary of a lounge you were in.");
    expect(second.container.querySelector("svg.logo-skip")).not.toBeNull();
  });

  it("is on the lounge that cannot be opened", async () => {
    mockApi({ ...HEALTH, ...signedIn(), "GET /lounges/lg_x": () => apiError(404, "NOT_FOUND", "no") });
    const { container } = renderAt("/lounge/lg_x");
    expect(await screen.findByRole("alert")).toHaveTextContent("This lounge doesn't exist.");
    expect(container.querySelector("svg.logo-skip")).not.toBeNull();
    expect(screen.getByTestId("backdrop").dataset.variant).toBe("calm");
  });
});

describe("the lounge scene before the room has loaded", () => {
  it("stays calm until the first snapshot, then becomes the room", async () => {
    installFakeWebSocket();
    setLevel("full");
    mockApi({
      ...HEALTH, ...signedIn(),
      "GET /lounges/lg_1": () => ({
        json: {
          loungeId: "lg_1", inviteCode: "SP-XTEH", vibeProfile: "High-Energy EDM", seedTrackId: "t_2001", currentTrackId: "t_2001", status: "live",
          maxParticipants: 40, bpmTolerancePct: 8, soundclashEnabled: true, aiVerbosity: "normal", segueApprovalRequired: false, locked: false,
          hostUserId: "u_host", loungeRole: "listener", participantCount: 2, createdAt: "2026-12-17T06:00:00Z", startedAt: null, endedAt: null,
        },
      }),
      "GET /tracks": () => ({ json: TRACKS }),
    });
    renderAt("/lounge/lg_1");
    await waitFor(() => expect(FakeSocket.instances.length).toBeGreaterThan(0));
    expect(screen.getByTestId("backdrop").dataset.variant).toBe("calm");
    const socket = FakeSocket.last;
    act(() => {
      socket.open();
      socket.receive("lounge.state.snapshot", snapshot());
    });
    await waitFor(() => expect(screen.getByTestId("backdrop").dataset.variant).toBe("room"));
  });
});

describe("the empty queue", () => {
  it("draws a small decorative picture beside the words", () => {
    render(<EmptyQueue />);
    expect(screen.getByTestId("empty-queue")).toHaveAttribute("aria-hidden", "true");
  });

  it("is in the queue panel when there is nothing queued, and the words are unchanged", async () => {
    installFakeWebSocket();
    mockApi({
      ...HEALTH, ...signedIn(),
      "GET /lounges/lg_1": () => ({
        json: {
          loungeId: "lg_1", inviteCode: "SP-XTEH", vibeProfile: "High-Energy EDM", seedTrackId: "t_2001", currentTrackId: "t_2001", status: "live",
          maxParticipants: 40, bpmTolerancePct: 8, soundclashEnabled: true, aiVerbosity: "normal", segueApprovalRequired: false, locked: false,
          hostUserId: "u_host", loungeRole: "listener", participantCount: 2, createdAt: "2026-12-17T06:00:00Z", startedAt: null, endedAt: null,
        },
      }),
      "GET /tracks": () => ({ json: TRACKS }),
    });
    renderAt("/lounge/lg_1");
    await waitFor(() => expect(FakeSocket.instances.length).toBeGreaterThan(0));
    act(() => {
      FakeSocket.last.open();
      FakeSocket.last.receive("lounge.state.snapshot", snapshot({ queue: [] }));
    });
    const words = await screen.findByText(/The queue is empty/);
    expect(words.parentElement?.querySelector('[data-testid="empty-queue"]')).not.toBeNull();
  });
});

describe("admin toasts", () => {
  const adminRoutes = { ...HEALTH, ...signedIn("admin"), "GET /tracks": () => ({ json: TRACKS }) };

  it("confirms a saved profile, an added note and a retrain with a toast, beside the inline words", async () => {
    mockApi({
      ...adminRoutes,
      "PUT /admin/tracks/t_2001/acoustic-profile": (call) => ({ json: call.json }),
      "POST /admin/tracks/t_2001/timeline": () => ({ status: 201, json: {} }),
      "POST /admin/recommender/retrain": () => ({ json: { status: "started" } }),
    });
    renderAt("/admin");
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Track" }), "t_2001");
    const profile = screen.getByRole("form", { name: "Acoustic profile for Night Drive" });
    await userEvent.click(within(profile).getByRole("button", { name: "Save profile" }));
    expect(await within(profile).findByText("Saved.")).toBeInTheDocument();
    const notes = screen.getByRole("form", { name: "Add a note to Night Drive" });
    await userEvent.type(within(notes).getByLabelText("Note"), "Sampled from a 1978 record.");
    await userEvent.click(within(notes).getByRole("button", { name: "Add note" }));
    expect(await within(notes).findByText("Note added.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retrain now" }));
    expect(await screen.findByText(/Retraining started/)).toBeInTheDocument();
    const texts = useToasts.getState().toasts.map((t) => t.text);
    expect(texts).toEqual(expect.arrayContaining(["Profile saved for Night Drive", "Note added to Night Drive", "Recommender retrain queued"]));
  });

  it("raises no toast when a retrain was already running", async () => {
    mockApi({ ...adminRoutes, "POST /admin/recommender/retrain": () => ({ json: { status: "already_running" } }) });
    renderAt("/admin");
    await userEvent.click(await screen.findByRole("button", { name: "Retrain now" }));
    expect(await screen.findByText("A retrain is already running.")).toBeInTheDocument();
    expect(useToasts.getState().toasts).toHaveLength(0);
  });

  it("raises no toast when a profile is refused", async () => {
    mockApi({
      ...adminRoutes,
      "PUT /admin/tracks/t_2001/acoustic-profile": () => apiError(422, "VALIDATION_ERROR", "BPM must be between 40 and 220.", { bpm: "out of range" }),
    });
    renderAt("/admin");
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Track" }), "t_2001");
    const profile = screen.getByRole("form", { name: "Acoustic profile for Night Drive" });
    await userEvent.click(within(profile).getByRole("button", { name: "Save profile" }));
    expect(await within(profile).findByText("BPM must be between 40 and 220.")).toBeInTheDocument();
    expect(useToasts.getState().toasts).toHaveLength(0);
  });
});

const css = readFileSync("src/index.css", "utf8");

function mediaBlocks(source: string, query: string): [number, number][] {
  const spans: [number, number][] = [];
  let from = 0;
  for (;;) {
    const start = source.indexOf(query, from);
    if (start === -1) return spans;
    const open = source.indexOf("{", start);
    let depth = 1;
    let i = open + 1;
    while (i < source.length && depth > 0) {
      if (source[i] === "{") depth += 1;
      else if (source[i] === "}") depth -= 1;
      i += 1;
    }
    spans.push([open, i]);
    from = i;
  }
}

describe("the stylesheet", () => {
  it("applies every :hover rule only on devices that can hover", () => {
    const spans = mediaBlocks(css, "@media (hover: hover)");
    expect(spans.length).toBeGreaterThan(0);
    const outside: string[] = [];
    for (const match of css.matchAll(/:hover/g)) {
      const at = match.index ?? 0;
      if (!spans.some(([a, b]) => at > a && at < b)) outside.push(css.slice(Math.max(0, at - 40), at + 20).replace(/\s+/g, " "));
    }
    expect(outside).toEqual([]);
  });

  it("turns every animation off in Reduced and Off", () => {
    expect(css).toMatch(/\[data-motion="reduced"\] \*,[\s\S]*?animation: none !important/);
  });
});
