import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "../../App";
import { useToasts } from "../../motion/toast";
import { apiError, emptyDashboard, mockApi, resetAuth, session, trackFixture, USER } from "../../test/api";
import { FakeSocket, installFakeWebSocket, snapshot } from "../../test/socket";
import { settingsPatch } from "./LoungeSettingsPanel";
import type { Participant, Snapshot } from "../protocol";
import { resetRoom } from "../store";

const ME = USER.id;
const lounge = (role: string) => ({
  loungeId: "lg_1", inviteCode: "SP-XTEH", vibeProfile: "High-Energy EDM", seedTrackId: "t_2001",
  currentTrackId: "t_2001", status: "live", maxParticipants: 40, bpmTolerancePct: 8, soundclashEnabled: true,
  aiVerbosity: "normal", segueApprovalRequired: false, locked: false, hostUserId: "u_host", loungeRole: role,
  participantCount: 2, createdAt: "2026-12-17T06:00:00Z", startedAt: null, endedAt: null,
});
const person = (userId: string, displayName: string, loungeRole: Participant["loungeRole"]): Participant => ({
  userId, displayName, loungeRole, muted: false, connectionQuality: "good",
});
const SETTINGS = { soundclashEnabled: true, segueApprovalRequired: false, locked: false, aiVerbosity: "normal" as const, bpmTolerancePct: 8 };
const AFTER = trackFixture("t_2003", "Afterglow Run", "Lumen Park", { bpm: 128, camelotKey: "9A", energy: 0.72 });

let search = "";
function Spy() {
  search = useLocation().search;
  return null;
}

async function openRoom(
  role: Participant["loungeRole"],
  path = "/lounge/lg_1",
  extraRoutes: Record<string, unknown> = {},
  over: Partial<Snapshot> = {},
) {
  installFakeWebSocket();
  const api = mockApi({
    "POST /auth/refresh": () => ({ json: session() }),
    "GET /lounges/lg_1": () => ({ json: lounge(role) }),
    "GET /tracks": () => ({ json: { items: [], nextCursor: null } }),
    "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
    ...(extraRoutes as Record<string, never>),
  });
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
      <Spy />
    </MemoryRouter>,
  );
  await waitFor(() => expect(FakeSocket.instances.length).toBeGreaterThan(0));
  const socket = FakeSocket.last;
  act(() => {
    socket.open();
    socket.receive(
      "lounge.state.snapshot",
      snapshot({
        participants: [person(ME, "Sam", role), person("u_kim", "Kim", "listener")],
        settings: SETTINGS,
        ...over,
      }),
    );
  });
  await screen.findByRole("heading", { name: "Next up" });
  return { socket, api };
}

const push = (socket: FakeSocket, event: string, payload: unknown) => act(() => socket.receive(event, payload));
const toasts = () => useToasts.getState().toasts.map((t) => t.text);

beforeEach(() => {
  resetAuth();
  resetRoom();
  sessionStorage.clear();
  search = "";
});

describe("working out what changed in the lounge settings", () => {
  const before = { vibe: "Night", max: 40, tolerance: 8, battles: true, chatter: "normal" as const, approval: false };
  const same = { vibe: "Night", max: "40", tolerance: "8", battles: true, chatter: "normal" as const, approval: false };

  it("sends nothing when nothing changed", () => {
    expect(settingsPatch(before, same)).toEqual({ patch: {}, errors: {} });
  });

  it("sends only what changed", () => {
    const { patch } = settingsPatch(before, { ...same, tolerance: "3", chatter: "chatty", approval: true, vibe: "  Late set " });
    expect(patch).toEqual({ bpmTolerancePct: 3, aiVerbosity: "chatty", segueApprovalRequired: true, vibeProfile: "Late set" });
  });

  it.each([
    ["tolerance", "0", "bpmTolerancePct"],
    ["tolerance", "9", "bpmTolerancePct"],
    ["tolerance", "2.5", "bpmTolerancePct"],
    ["max", "1", "maxParticipants"],
    ["max", "51", "maxParticipants"],
    ["max", "abc", "maxParticipants"],
    ["vibe", "   ", "vibeProfile"],
    ["vibe", "x".repeat(61), "vibeProfile"],
  ])("refuses %s of %j", (field, value, key) => {
    const { patch, errors } = settingsPatch(before, { ...same, [field]: value });
    expect(Object.keys(errors)).toEqual([key]);
    expect(patch).not.toHaveProperty(key);
  });

  it("allows the widest and narrowest tolerance", () => {
    expect(settingsPatch(before, { ...same, tolerance: "1" }).patch).toEqual({ bpmTolerancePct: 1 });
    expect(settingsPatch(before, { ...same, tolerance: "8" }).errors).toEqual({});
  });
});

describe("the host's lounge settings", () => {
  it("are only for the host", async () => {
    await openRoom("co_dj");
    expect(screen.queryByText("Lounge settings")).toBeNull();
  });

  it("start from the lounge's own values and cannot be saved until something changes", async () => {
    await openRoom("host");
    const form = screen.getByRole("form", { name: "Lounge settings" });
    expect(within(form).getByLabelText("Lounge name")).toHaveValue("High-Energy EDM");
    expect(within(form).getByLabelText("Max people")).toHaveValue("40");
    expect(within(form).getByLabelText("BPM tolerance (%)")).toHaveValue("8");
    expect(within(form).getByLabelText("AI DJ chatter")).toHaveValue("normal");
    expect(within(form).getByLabelText("Allow Soundclash battles")).toBeChecked();
    expect(within(form).getByRole("button", { name: "Save settings" })).toBeDisabled();
  });

  it("save only what was changed, then say so", async () => {
    const { api } = await openRoom("host", "/lounge/lg_1", {
      "PATCH /lounges/lg_1/settings": (call: { json: Record<string, unknown> }) => ({ json: { ...lounge("host"), ...call.json } }),
    });
    const form = screen.getByRole("form", { name: "Lounge settings" });
    const tolerance = within(form).getByLabelText("BPM tolerance (%)");
    await userEvent.clear(tolerance);
    await userEvent.type(tolerance, "3");
    await userEvent.selectOptions(within(form).getByLabelText("AI DJ chatter"), "chatty");
    await userEvent.click(within(form).getByRole("button", { name: "Save settings" }));
    expect(await within(form).findByText("Saved.")).toBeInTheDocument();
    expect(api.calls.find((c) => c.method === "PATCH")?.json).toEqual({ bpmTolerancePct: 3, aiVerbosity: "chatty" });
    expect(toasts()).toContain("Lounge settings saved");
    expect(within(form).getByRole("button", { name: "Save settings" })).toBeDisabled();
  });

  it("can rename the lounge, and the page title follows", async () => {
    await openRoom("host", "/lounge/lg_1", {
      "PATCH /lounges/lg_1/settings": (call: { json: Record<string, unknown> }) => ({ json: { ...lounge("host"), ...call.json } }),
    });
    const form = screen.getByRole("form", { name: "Lounge settings" });
    const name = within(form).getByLabelText("Lounge name");
    await userEvent.clear(name);
    await userEvent.type(name, "Sunday Chill");
    await userEvent.click(within(form).getByRole("button", { name: "Save settings" }));
    expect(await screen.findByRole("heading", { name: "Sunday Chill" })).toBeInTheDocument();
  });

  it("refuse a bad value without asking the server", async () => {
    const { api } = await openRoom("host");
    const form = screen.getByRole("form", { name: "Lounge settings" });
    const tolerance = within(form).getByLabelText("BPM tolerance (%)");
    await userEvent.clear(tolerance);
    await userEvent.type(tolerance, "9");
    await userEvent.click(within(form).getByRole("button", { name: "Save settings" }));
    expect(await within(form).findByText("Enter a whole number from 1 to 8.")).toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "PATCH")).toBe(false);
  });

  it("show the server's reason beside the field", async () => {
    await openRoom("host", "/lounge/lg_1", {
      "PATCH /lounges/lg_1/settings": () => apiError(422, "VALIDATION_ERROR", "Some fields are invalid.", { maxParticipants: "3 people are already in this lounge." }),
    });
    const form = screen.getByRole("form", { name: "Lounge settings" });
    const max = within(form).getByLabelText("Max people");
    await userEvent.clear(max);
    await userEvent.type(max, "2");
    await userEvent.click(within(form).getByRole("button", { name: "Save settings" }));
    expect(await within(form).findByText("3 people are already in this lounge.")).toBeInTheDocument();
    expect(within(form).getByRole("button", { name: "Save settings" })).toBeEnabled();
  });

  it("disappear once the lounge has ended", async () => {
    const { socket } = await openRoom("host");
    expect(screen.getByText("Lounge settings")).toBeInTheDocument();
    act(() => socket.serverClose(4410));
    await waitFor(() => expect(screen.queryByText("Lounge settings")).toBeNull());
  });
});

describe("the lounge header", () => {
  it("shows the live settings, so a change by the host reaches everyone", async () => {
    const { socket } = await openRoom("listener");
    expect(screen.getByText(/BPM tolerance 8% · AI DJ normal/)).toBeInTheDocument();
    push(socket, "lounge.settings.update", { ...SETTINGS, bpmTolerancePct: 5, aiVerbosity: "chatty" });
    await waitFor(() => expect(screen.getByText(/BPM tolerance 5% · AI DJ chatty/)).toBeInTheDocument());
  });
});

describe("tracks in the lounge lead somewhere", () => {
  it("open the track page in a new tab, so the lounge stays connected", async () => {
    await openRoom("host");
    const title = screen.getAllByRole("link", { name: "Night Drive (opens in a new tab)" })[0] as HTMLAnchorElement;
    expect(title).toHaveAttribute("href", "/tracks/t_2001");
    expect(title).toHaveAttribute("target", "_blank");
    expect(title.getAttribute("rel")).toContain("noopener");
    const queued = screen.getByRole("link", { name: "Glass Harbour (opens in a new tab)" });
    expect(queued).toHaveAttribute("href", "/tracks/t_2005");
    expect(screen.getByRole("link", { name: "Afterglow Run (opens in a new tab)" })).toHaveAttribute("href", "/tracks/t_2003");
  });

  it("make the cover and each chip open the matching page", async () => {
    await openRoom("host");
    expect(screen.getByRole("link", { name: "Night Drive, track page (opens in a new tab)" })).toHaveAttribute("href", "/tracks/t_2001");
    expect(screen.getByRole("link", { name: /^124 BPM, find tracks around this tempo/ })).toHaveAttribute("href", "/library?bpmMin=120&bpmMax=128");
    expect(screen.getByRole("link", { name: /^Key 8A, find tracks in this key/ })).toHaveAttribute("href", "/library?key=8A");
    expect(screen.getByRole("link", { name: /^Energy 0.78, find tracks/ })).toHaveAttribute("href", "/library?energyMin=0.68&energyMax=0.88");
    expect(screen.getByRole("link", { name: "More by Neon Harbor (opens in a new tab)" })).toHaveAttribute("href", "/library?q=Neon+Harbor");
  });

  it("offer the library to someone who can add tracks, and only to them", async () => {
    await openRoom("co_dj");
    const queue = screen.getByRole("region", { name: "Next up" });
    expect(within(queue).getByRole("link", { name: "Browse the library (opens in a new tab)" })).toHaveAttribute("href", "/library");
  });

  it("do not offer it to a listener, who cannot add tracks", async () => {
    await openRoom("listener");
    const queue = screen.getByRole("region", { name: "Next up" });
    expect(within(queue).queryByRole("link", { name: /Browse the library/ })).toBeNull();
  });
});

describe("sending a track to a lounge from its page", () => {
  const track = { "GET /tracks/t_2003": () => ({ json: { ...AFTER, artistBio: "" } }) };

  it("queues it for a Co-DJ over the existing connection, tells them, and clears the address", async () => {
    const { socket } = await openRoom("co_dj", "/lounge/lg_1?add=t_2003", track);
    await waitFor(() => expect(socket.sentOf("lounge.queue.add")).toHaveLength(1));
    const sent = socket.sentOf("lounge.queue.add")[0];
    expect(sent?.payload).toEqual({ trackId: "t_2003" });
    act(() => socket.ack(sent?.clientMsgId ?? null, { entryId: "q_new" }));
    await waitFor(() => expect(toasts()).toContain("Added Afterglow Run to the queue"));
    await waitFor(() => expect(search).toBe(""));
    expect(socket.sentOf("lounge.queue.add")).toHaveLength(1);
  });

  it("does it once even if the page re-renders", async () => {
    const { socket } = await openRoom("host", "/lounge/lg_1?add=t_2003", track);
    await waitFor(() => expect(socket.sentOf("lounge.queue.add")).toHaveLength(1));
    push(socket, "lounge.sentiment.score", { rollingScore: 0.7, windowSeconds: 60, sampleSize: 1, trend: 0 });
    push(socket, "lounge.sentiment.score", { rollingScore: 0.8, windowSeconds: 60, sampleSize: 2, trend: 0 });
    expect(socket.sentOf("lounge.queue.add")).toHaveLength(1);
  });

  it("explains when the server refuses it", async () => {
    const { socket } = await openRoom("co_dj", "/lounge/lg_1?add=t_2003", track);
    await waitFor(() => expect(socket.sentOf("lounge.queue.add")).toHaveLength(1));
    act(() => socket.error(socket.sentOf("lounge.queue.add")[0]?.clientMsgId ?? null, "ALREADY_QUEUED", "dup"));
    await waitFor(() => expect(toasts()).toContain("That track is already in the queue."));
    await waitFor(() => expect(search).toBe(""));
  });

  it("does not let a listener queue it, and says why", async () => {
    const { socket } = await openRoom("listener", "/lounge/lg_1?add=t_2003", track);
    await waitFor(() => expect(toasts()).toContain("Only the host and Co-DJs can add tracks. Challenge with it instead."));
    expect(socket.sentOf("lounge.queue.add")).toHaveLength(0);
    await waitFor(() => expect(search).toBe(""));
  });

  it("enters it in the battle for a listener", async () => {
    const { socket } = await openRoom("listener", "/lounge/lg_1?challenge=t_2003", track);
    await waitFor(() => expect(socket.sentOf("lounge.soundclash.submit")).toHaveLength(1));
    const sent = socket.sentOf("lounge.soundclash.submit")[0];
    expect(sent?.payload).toEqual({ trackId: "t_2003" });
    act(() => socket.ack(sent?.clientMsgId ?? null, {}));
    await waitFor(() => expect(toasts()).toContain("Challenged with Afterglow Run"));
    await waitFor(() => expect(search).toBe(""));
  });

  it("explains a refused challenge", async () => {
    const { socket } = await openRoom("listener", "/lounge/lg_1?challenge=t_2003", track);
    await waitFor(() => expect(socket.sentOf("lounge.soundclash.submit")).toHaveLength(1));
    act(() => socket.error(socket.sentOf("lounge.soundclash.submit")[0]?.clientMsgId ?? null, "SOUNDCLASH_DISABLED", "off"));
    await waitFor(() => expect(toasts()).toContain("Soundclash is turned off in this lounge."));
  });

  it("says so when the track no longer exists and sends nothing", async () => {
    const { socket } = await openRoom("host", "/lounge/lg_1?add=t_9999", {
      "GET /tracks/t_9999": () => apiError(404, "NOT_FOUND", "Track not found."),
    });
    await waitFor(() => expect(toasts()).toContain("That track no longer exists."));
    expect(socket.sentOf("lounge.queue.add")).toHaveLength(0);
    await waitFor(() => expect(search).toBe(""));
  });

  it("waits until the room is live before it does anything", async () => {
    installFakeWebSocket();
    mockApi({
      "POST /auth/refresh": () => ({ json: session() }),
      "GET /lounges/lg_1": () => ({ json: lounge("host") }),
      "GET /tracks": () => ({ json: { items: [], nextCursor: null } }),
      "GET /tracks/t_2003": () => ({ json: { ...AFTER, artistBio: "" } }),
    });
    render(
      <MemoryRouter initialEntries={["/lounge/lg_1?add=t_2003"]}>
        <App />
      </MemoryRouter>,
    );
    await waitFor(() => expect(FakeSocket.instances.length).toBeGreaterThan(0));
    expect(FakeSocket.last.sentOf("lounge.queue.add")).toHaveLength(0);
  });
});

describe("the session summary's new parts", () => {
  const SUMMARY = {
    loungeId: "lg_a", status: "ended", durationSeconds: 600, peakConcurrent: 3, battlesHeld: 0, aiQuestions: 0, tracksPlayed: 2,
    avgSentiment: 0.6, sentimentTimeline: [],
    tracks: [trackFixture("t_2001", "Night Drive", "Nova Circuit"), trackFixture("t_2003", "Afterglow Run", "Lumen Park")],
  };
  const ONE = {
    loungeId: "lg_a", inviteCode: "SP-XTEH", vibeProfile: "Friday Night", seedTrackId: "t_2001", currentTrackId: null, status: "ended",
    maxParticipants: 12, bpmTolerancePct: 4, soundclashEnabled: false, aiVerbosity: "chatty", segueApprovalRequired: true, locked: false,
    hostUserId: ME, loungeRole: "host", participantCount: 3, createdAt: "2026-12-01T09:00:00Z", startedAt: null, endedAt: "2026-12-01T10:00:00Z",
  };
  const routes = (over: Record<string, unknown> = {}) => ({
    "POST /auth/refresh": () => ({ json: session() }),
    "GET /analytics/lounges/lg_a": () => ({ json: SUMMARY }),
    "GET /users/me/likes": () => ({ json: { items: [] } }),
    ...(over as Record<string, never>),
  });

  function visit() {
    return render(
      <MemoryRouter initialEntries={["/lounges/lg_a/analytics"]}>
        <App />
      </MemoryRouter>,
    );
  }

  it("lists the tracks played in order, each openable, and the tile jumps to the list", async () => {
    mockApi(routes());
    visit();
    const list = within(await screen.findByRole("region", { name: "Tracks played, in order" }));
    const links = list.getAllByRole("link");
    expect(links.map((l) => l.getAttribute("href"))).toEqual(["/tracks/t_2001", "/tracks/t_2003"]);
    expect(list.getByText("Played 1 of 2")).toBeInTheDocument();
    const tile = screen.getByRole("link", { name: "2 tracks played. Jump to the list" });
    expect(tile).toHaveAttribute("href", "#played-heading");
  });

  it("shows no list and no jump link for a lounge that played nothing", async () => {
    mockApi(routes({ "GET /analytics/lounges/lg_a": () => ({ json: { ...SUMMARY, tracksPlayed: 0, tracks: [] } }) }));
    visit();
    await screen.findByText("Peak listeners");
    expect(screen.queryByRole("region", { name: "Tracks played, in order" })).toBeNull();
    expect(screen.queryByRole("link", { name: /Jump to the list/ })).toBeNull();
  });

  it("works with an older server that sends no list", async () => {
    const { tracks: _drop, ...older } = SUMMARY;
    mockApi(routes({ "GET /analytics/lounges/lg_a": () => ({ json: older }) }));
    visit();
    await screen.findByText("Peak listeners");
    expect(screen.queryByRole("region", { name: "Tracks played, in order" })).toBeNull();
  });

  it("runs it back with the same first track and settings", async () => {
    const api = mockApi(routes({
      "GET /lounges/lg_a": () => ({ json: ONE }),
      "POST /lounges": () => ({ status: 201, json: { loungeId: "lg_b", inviteCode: "SP-B", status: "scheduled", hostUserId: ME, createdAt: "2026-12-19T10:00:00Z" } }),
      "GET /lounges/lg_b": () => ({ json: { ...ONE, loungeId: "lg_b", status: "scheduled" } }),
      "GET /tracks": () => ({ json: { items: [], nextCursor: null } }),
    }));
    visit();
    await userEvent.click(await screen.findByRole("button", { name: "Run it back" }));
    expect(await screen.findByRole("heading", { name: "Friday Night" })).toBeInTheDocument();
    expect(api.calls.find((c) => c.method === "POST" && c.path === "/lounges")?.json).toMatchObject({ seedTrackId: "t_2001", bpmTolerancePct: 4, aiVerbosity: "chatty" });
  });

  it("explains a failure to run it back", async () => {
    mockApi(routes({ "GET /lounges/lg_a": () => apiError(403, "NOT_A_PARTICIPANT", "You haven't joined this lounge.") }));
    visit();
    await userEvent.click(await screen.findByRole("button", { name: "Run it back" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("You haven't joined this lounge.");
  });
});
