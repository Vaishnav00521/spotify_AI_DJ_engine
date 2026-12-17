import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "../App";
import { extractInviteCode } from "./DashboardPage";
import { apiError, emptyDashboard, mockApi, resetAuth, session } from "../test/api";

const HEALTH = { "GET /health": () => ({ json: { status: "ok", db: "ok" } }) };
const signedIn = { "POST /auth/refresh": () => ({ json: session() }) };

const TRACKS = {
  items: [
    { trackId: "t_2001", title: "Night Drive", artist: "Nova Circuit", durationSeconds: 214,
      audioAssetUrl: null, acoustic: { bpm: 124, camelotKey: "8A", energy: 0.78, valence: 0.65 } },
    { trackId: "t_2003", title: "Afterglow Run", artist: "Nova Circuit", durationSeconds: 128,
      audioAssetUrl: null, acoustic: { bpm: 128, camelotKey: "9A", energy: 0.72, valence: 0.6 } },
  ],
  nextCursor: null,
};

const LOUNGE = {
  loungeId: "lg_54291302", inviteCode: "SP-XTEH", vibeProfile: "High-Energy EDM", seedTrackId: "t_2001",
  currentTrackId: null, status: "scheduled", maxParticipants: 40, bpmTolerancePct: 8,
  soundclashEnabled: true, aiVerbosity: "normal", segueApprovalRequired: false, locked: false,
  hostUserId: "u1", loungeRole: "host", participantCount: 1, createdAt: "2026-12-17T06:00:00Z",
  startedAt: null, endedAt: null,
};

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

describe("extractInviteCode", () => {
  it.each([
    ["SP-9X2L", "SP-9X2L"],
    ["  sp-9x2l  ", "sp-9x2l"],
    ["http://localhost:5173/join/SP-9X2L", "SP-9X2L"],
    ["https://example.test/join/SP-9X2L?utm=1", "SP-9X2L"],
    ["", ""],
  ])("%s -> %s", (input, expected) => {
    expect(extractInviteCode(input)).toBe(expected);
  });
});

describe("dashboard", () => {
  it("shows skeletons first, then the lounges with role and head-count", async () => {
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => (release = resolve));
    mockApi({
      ...signedIn,
      ...HEALTH,
      "GET /users/me/dashboard": async () => {
        await gate;
        return {
          json: {
            ...emptyDashboard,
            activeLounges: [{ loungeId: "lg_1", vibeProfile: "Lo-Fi Chill", loungeRole: "co_dj", participantCount: 12 }],
            pastLounges: [{ loungeId: "lg_0", vibeProfile: "Old Night", loungeRole: "listener", startedAt: null, endedAt: "2026-01-02T00:00:00Z" }],
          },
        };
      },
    });
    renderAt("/");
    expect(await screen.findByRole("status", { name: "Loading your lounges" })).toBeInTheDocument();
    release();
    expect(await screen.findByText("Lo-Fi Chill")).toBeInTheDocument();
    expect(screen.queryByRole("status", { name: "Loading your lounges" })).not.toBeInTheDocument();
    expect(screen.getByText("Co-DJ · 12 people")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Rejoin" })).toHaveAttribute("href", "/lounge/lg_1");
    expect(screen.getByText("Old Night")).toBeInTheDocument();
  });

  it("says what to do next when there are no lounges", async () => {
    mockApi({ ...signedIn, ...HEALTH, "GET /users/me/dashboard": () => ({ json: emptyDashboard }) });
    renderAt("/");
    expect(await screen.findByText(/not in a lounge yet/i)).toBeInTheDocument();
    expect(screen.queryByText("Past lounges")).not.toBeInTheDocument();
  });

  it("explains a load failure and retries", async () => {
    let fail = true;
    mockApi({
      ...signedIn,
      ...HEALTH,
      "GET /users/me/dashboard": () => (fail ? apiError(500, "INTERNAL", "boom") : { json: emptyDashboard }),
    });
    renderAt("/");
    expect(await screen.findByText(/couldn't load your lounges/i)).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/not in a lounge yet/i)).toBeInTheDocument();
  });

  it("signs out: clears the session and returns to the sign-in page", async () => {
    const api = mockApi({
      ...signedIn,
      ...HEALTH,
      "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
      "POST /auth/logout": () => ({ status: 204 }),
    });
    renderAt("/");
    await userEvent.click(await screen.findByRole("button", { name: /^Account:/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(api.count("POST /auth/logout")).toBe(1);
  });

  it("goes to the join page from a pasted invite link", async () => {
    mockApi({
      ...signedIn,
      ...HEALTH,
      "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
      "POST /lounges/join": () => ({ json: { loungeId: "lg_9", loungeRole: "listener", status: "scheduled" } }),
      "GET /lounges/lg_9": () => ({ json: { ...LOUNGE, loungeId: "lg_9", loungeRole: "listener" } }),
    });
    renderAt("/");
    await userEvent.type(await screen.findByLabelText("Join with a code"), "http://localhost:5173/join/SP-XTEH");
    await userEvent.click(screen.getByRole("button", { name: "Join" }));
    expect(await screen.findByRole("heading", { name: "High-Energy EDM" })).toBeInTheDocument();
  });

  it("will not join with an empty code", async () => {
    mockApi({ ...signedIn, ...HEALTH, "GET /users/me/dashboard": () => ({ json: emptyDashboard }) });
    renderAt("/");
    await userEvent.click(await screen.findByRole("button", { name: "Join" }));
    expect(screen.getByText(/enter the code your host shared/i)).toBeInTheDocument();
  });
});

describe("create lounge", () => {
  async function openDialog() {
    await userEvent.click(await screen.findByRole("button", { name: "Create lounge" }));
    return screen.findByRole("dialog", { name: "Create a lounge" });
  }

  const routes = (extra: Record<string, () => unknown> = {}) =>
    mockApi({
      ...signedIn,
      ...HEALTH,
      "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
      "GET /tracks": () => ({ json: TRACKS }),
      "GET /lounges/lg_54291302": () => ({ json: LOUNGE }),
      ...(extra as Record<string, never>),
    });

  it("sends exactly the PRD request: numbers as numbers, booleans as booleans", async () => {
    const api = routes({ "POST /lounges": () => ({ status: 201, json: { loungeId: "lg_54291302", inviteCode: "SP-XTEH", status: "scheduled", hostUserId: "u1", createdAt: "x" } }) });
    renderAt("/");
    const dialog = await openDialog();
    await within(dialog).findByRole("option", { name: /Night Drive/ });
    await userEvent.click(within(dialog).getByRole("button", { name: "Create lounge" }));

    expect(await screen.findByRole("heading", { name: "High-Energy EDM" })).toBeInTheDocument();
    expect(api.calls.find((c) => c.path === "/lounges")?.json).toEqual({
      seedTrackId: "t_2001",
      vibeProfile: "High-Energy EDM",
      maxParticipants: 40,
      bpmTolerancePct: 8,
      soundclashEnabled: true,
      aiVerbosity: "normal",
      segueApprovalRequired: false,
    });
  });

  it("sends the values the user changed", async () => {
    const api = routes({ "POST /lounges": () => ({ status: 201, json: { loungeId: "lg_54291302", inviteCode: "SP-XTEH", status: "scheduled", hostUserId: "u1", createdAt: "x" } }) });
    renderAt("/");
    const dialog = await openDialog();
    await within(dialog).findByRole("option", { name: /Afterglow Run/ });
    await userEvent.selectOptions(within(dialog).getByLabelText("Seed track"), "t_2003");
    const vibe = within(dialog).getByLabelText("Vibe");
    await userEvent.clear(vibe);
    await userEvent.type(vibe, "Sunrise Set");
    const max = within(dialog).getByLabelText("Max people");
    await userEvent.clear(max);
    await userEvent.type(max, "12");
    const tolerance = within(dialog).getByLabelText("BPM tolerance (%)");
    await userEvent.clear(tolerance);
    await userEvent.type(tolerance, "3");
    await userEvent.selectOptions(within(dialog).getByLabelText("AI DJ chatter"), "chatty");
    await userEvent.click(within(dialog).getByLabelText("Allow Soundclash battles"));
    await userEvent.click(within(dialog).getByLabelText(/approve the AI/));
    await userEvent.click(within(dialog).getByRole("button", { name: "Create lounge" }));

    await screen.findByRole("heading", { name: "High-Energy EDM" });
    expect(api.calls.find((c) => c.path === "/lounges")?.json).toEqual({
      seedTrackId: "t_2003",
      vibeProfile: "Sunrise Set",
      maxParticipants: 12,
      bpmTolerancePct: 3,
      soundclashEnabled: false,
      aiVerbosity: "chatty",
      segueApprovalRequired: true,
    });
  });

  it.each([
    ["9", "BPM tolerance (%)", "Enter a whole number from 1 to 8."],
    ["0", "BPM tolerance (%)", "Enter a whole number from 1 to 8."],
    ["2.5", "BPM tolerance (%)", "Enter a whole number from 1 to 8."],
    ["1", "Max people", "Enter a whole number from 2 to 50."],
    ["51", "Max people", "Enter a whole number from 2 to 50."],
    ["abc", "Max people", "Enter a whole number from 2 to 50."],
  ])("refuses %s in %s without calling the server", async (value, label, message) => {
    const api = routes();
    renderAt("/");
    const dialog = await openDialog();
    await within(dialog).findByRole("option", { name: /Night Drive/ });
    const input = within(dialog).getByLabelText(label);
    await userEvent.clear(input);
    await userEvent.type(input, value);
    await userEvent.click(within(dialog).getByRole("button", { name: "Create lounge" }));
    expect(await within(dialog).findByText(message)).toBeInTheDocument();
    expect(api.count("POST /lounges")).toBe(0);
  });

  it("says the 8% ceiling in the form", async () => {
    routes();
    renderAt("/");
    const dialog = await openDialog();
    expect(within(dialog).getByText("8% is the widest allowed.")).toBeInTheDocument();
  });

  it("shows server field errors beside the field", async () => {
    routes({ "POST /lounges": () => apiError(422, "VALIDATION_ERROR", "Some fields are invalid.", { seedTrackId: "Unknown track 't_2001'." }) });
    renderAt("/");
    const dialog = await openDialog();
    await within(dialog).findByRole("option", { name: /Night Drive/ });
    await userEvent.click(within(dialog).getByRole("button", { name: "Create lounge" }));
    expect(await within(dialog).findByText("Unknown track 't_2001'.")).toBeInTheDocument();
  });

  it("explains when the track list will not load and can retry", async () => {
    let fail = true;
    mockApi({
      ...signedIn,
      ...HEALTH,
      "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
      "GET /tracks": () => (fail ? apiError(500, "INTERNAL", "x") : { json: TRACKS }),
    });
    renderAt("/");
    const dialog = await openDialog();
    expect(await within(dialog).findByText(/couldn't load the track list/i)).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Create lounge" })).toBeDisabled();
    fail = false;
    await userEvent.click(within(dialog).getByRole("button", { name: "Try again" }));
    expect(await within(dialog).findByRole("option", { name: /Night Drive/ })).toBeInTheDocument();
  });

  it("closes on Cancel without creating anything", async () => {
    const api = routes();
    renderAt("/");
    const dialog = await openDialog();
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(api.count("POST /lounges")).toBe(0);
  });
});

describe("joining by link", () => {
  const joinRoutes = (join: () => unknown) => ({
    ...HEALTH,
    "POST /lounges/join": join as never,
    "GET /lounges/lg_54291302": () => ({ json: { ...LOUNGE, loungeRole: "listener" } }),
    "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
  });

  it("returns a signed-out visitor to the join link after they sign in", async () => {
    let signedInNow = false;
    const api = mockApi({
      ...joinRoutes(() => ({ json: { loungeId: "lg_54291302", loungeRole: "listener", status: "scheduled" } })),
      "POST /auth/refresh": () => (signedInNow ? { json: session() } : apiError(401, "UNAUTHENTICATED", "No session.")),
      "POST /auth/login": () => {
        signedInNow = true;
        return { json: session() };
      },
    });
    renderAt("/join/SP-XTEH");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(api.count("POST /lounges/join")).toBe(0);

    await userEvent.type(screen.getByLabelText("Email"), "robin@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "High-Energy EDM" })).toBeInTheDocument();
    expect(api.calls.find((c) => c.path === "/lounges/join")?.json).toEqual({ inviteCode: "SP-XTEH" });
  });

  it("joins once when the user is already signed in", async () => {
    const api = mockApi({
      ...signedIn,
      ...joinRoutes(() => ({ json: { loungeId: "lg_54291302", loungeRole: "listener", status: "scheduled" } })),
    });
    renderAt("/join/SP-XTEH");
    expect(await screen.findByRole("heading", { name: "High-Energy EDM" })).toBeInTheDocument();
    expect(api.count("POST /lounges/join")).toBe(1);
  });

  it.each([
    ["NOT_FOUND", 404, "No lounge matches that code"],
    ["LOUNGE_FULL", 409, "This room is full"],
    ["LOUNGE_LOCKED", 403, "The host has locked this room"],
    ["LOUNGE_ENDED", 409, "This lounge has ended"],
    ["REMOVED_FROM_LOUNGE", 403, "You were removed from this lounge"],
  ])("explains %s in plain words", async (code, status, text) => {
    mockApi({ ...signedIn, ...joinRoutes(() => apiError(status, code, "server wording")) });
    renderAt("/join/SP-XTEH");
    expect(await screen.findByRole("alert")).toHaveTextContent(text);
    expect(screen.getByRole("link", { name: "Back to the dashboard" })).toHaveAttribute("href", "/");
  });

  it("lets the user try again after a failure", async () => {
    let fail = true;
    const api = mockApi({
      ...signedIn,
      ...joinRoutes(() => (fail ? apiError(409, "LOUNGE_FULL", "full") : { json: { loungeId: "lg_54291302", loungeRole: "listener", status: "scheduled" } })),
    });
    renderAt("/join/SP-XTEH");
    await screen.findByRole("alert");
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "High-Energy EDM" })).toBeInTheDocument();
    expect(api.count("POST /lounges/join")).toBe(2);
  });
});

describe("lounge page", () => {
  it("shows the invite code and link, and the caller's role", async () => {
    mockApi({ ...signedIn, "GET /lounges/lg_54291302": () => ({ json: LOUNGE }) });
    renderAt("/lounge/lg_54291302");
    expect(await screen.findByText("SP-XTEH")).toBeInTheDocument();
    expect(screen.getByText(/^Host · BPM tolerance 8%/)).toBeInTheDocument();
    expect(screen.getByText(/\/join\/SP-XTEH$/)).toBeInTheDocument();
  });

  it.each([
    ["NOT_A_PARTICIPANT", 403, /haven't joined this lounge/],
    ["REMOVED_FROM_LOUNGE", 403, /You were removed/],
    ["NOT_FOUND", 404, /doesn't exist/],
  ])("explains %s", async (code, status, pattern) => {
    mockApi({ ...signedIn, "GET /lounges/lg_x": () => apiError(status, code, "m") });
    renderAt("/lounge/lg_x");
    expect(await screen.findByRole("alert")).toHaveTextContent(pattern);
    expect(screen.getByRole("link", { name: "Back to the dashboard" })).toBeInTheDocument();
  });

  it("retries after a server error", async () => {
    let fail = true;
    mockApi({ ...signedIn, "GET /lounges/lg_54291302": () => (fail ? apiError(500, "INTERNAL", "x") : { json: LOUNGE }) });
    renderAt("/lounge/lg_54291302");
    await screen.findByRole("alert");
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("SP-XTEH")).toBeInTheDocument();
  });
});
