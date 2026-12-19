import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { PreviewHost } from "../components/tracks/PreviewHost";
import { LikeButton, PlayButton } from "../components/tracks/TrackActions";
import { useToasts } from "../motion/toast";
import { useAuth } from "../state/auth";
import { useLikes } from "../state/likes";
import { usePreview } from "../state/preview";
import { apiError, catalogue, emptyDashboard, mockApi, resetAuth, session, trackFixture, USER } from "../test/api";
import { compatibleDetail } from "./TrackPage";

const HEALTH = { "GET /health": () => ({ json: { status: "ok", db: "ok" } }) };
const signedIn = (role = "listener") => ({ "POST /auth/refresh": () => ({ json: session({ user: { ...USER, role } }) }) });

const NIGHT = trackFixture("t_2001", "Night Drive", "Nova Circuit", { audioAssetUrl: "/media/tracks/t_2001.ogg" });
const AFTER = trackFixture("t_2003", "Afterglow Run", "Nova Circuit", { bpm: 128, camelotKey: "9A", energy: 0.72 });

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

const noLikes = { "GET /users/me/likes": () => ({ json: { items: [] } }) };
const toasts = () => useToasts.getState().toasts.map((t) => t.text);
const quietDashboard = { "GET /users/me/dashboard": () => ({ json: emptyDashboard }) };

beforeEach(() => {
  resetAuth();
  HTMLMediaElement.prototype.play = vi.fn().mockResolvedValue(undefined);
  HTMLMediaElement.prototype.pause = vi.fn();
});

describe("navigation", () => {
  it("is on every signed-in page, with the current page marked", async () => {
    mockApi({ ...HEALTH, ...signedIn(), ...noLikes, ...quietDashboard, ...catalogue(NIGHT) });
    renderAt("/library");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(within(nav).getAllByRole("link").map((l) => l.getAttribute("href"))).toEqual(["/", "/library", "/liked"]);
    expect(within(nav).getByRole("link", { name: "Library" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).getByRole("link", { name: "Home" })).not.toHaveAttribute("aria-current");
  });

  it("takes you to each page", async () => {
    mockApi({ ...HEALTH, ...signedIn(), ...noLikes, ...quietDashboard, ...catalogue(NIGHT) });
    renderAt("/library");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    await userEvent.click(within(nav).getByRole("link", { name: "Liked" }));
    expect(await screen.findByRole("heading", { name: "Liked tracks" })).toBeInTheDocument();
    await userEvent.click(within(nav).getByRole("link", { name: "Home" }));
    expect(await screen.findByRole("heading", { name: /^Hi, / })).toBeInTheDocument();
  });

  it("reaches the profile from the account menu", async () => {
    mockApi({ ...HEALTH, ...signedIn(), ...noLikes, ...quietDashboard, ...catalogue(NIGHT) });
    renderAt("/library");
    await userEvent.click(await screen.findByRole("button", { name: /^Account:/ }));
    await userEvent.click(screen.getByRole("link", { name: "Profile and settings" }));
    expect(await screen.findByRole("heading", { name: "Profile and settings" })).toBeInTheDocument();
  });
});

describe("the library", () => {
  const page = (items: unknown[], nextCursor: string | null = null) => ({ json: { items, nextCursor } });

  it("lists tracks, each opening its own page, and plays only the ones that have audio", async () => {
    mockApi({ ...HEALTH, ...signedIn(), ...noLikes, "GET /tracks": () => page([NIGHT, AFTER]) });
    renderAt("/library");
    expect(await screen.findByRole("link", { name: "Night Drive" })).toHaveAttribute("href", "/tracks/t_2001");
    expect(screen.getByRole("link", { name: "Afterglow Run" })).toHaveAttribute("href", "/tracks/t_2003");
    expect(screen.getByRole("button", { name: "Play Night Drive" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Play Afterglow Run" })).toBeNull();
    expect(screen.getByText("2 tracks")).toBeInTheDocument();
  });

  it("reads its filters from the address and asks the server for exactly those", async () => {
    const api = mockApi({ ...HEALTH, ...signedIn(), ...noLikes, "GET /tracks": () => page([NIGHT]) });
    renderAt("/library?q=night&bpmMin=118&bpmMax=132&key=8A&key=9A&energyMin=0.5");
    await screen.findByRole("link", { name: "Night Drive" });
    const query = api.calls.filter((c) => c.path === "/tracks").at(-1)?.query as URLSearchParams;
    expect(query.get("q")).toBe("night");
    expect(query.get("bpmMin")).toBe("118");
    expect(query.get("bpmMax")).toBe("132");
    expect(query.getAll("key")).toEqual(["8A", "9A"]);
    expect(query.get("energyMin")).toBe("0.5");
    expect(query.get("limit")).toBe("24");
    expect(screen.getByRole("button", { name: "8A" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "9A" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "1A" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByLabelText("Tempo from (BPM)")).toHaveValue("118");
  });

  it("never sends a value the API would refuse", async () => {
    const api = mockApi({ ...HEALTH, ...signedIn(), ...noLikes, "GET /tracks": () => page([NIGHT]) });
    renderAt("/library?bpmMin=abc&key=99Z&energyMax=7");
    await screen.findByRole("link", { name: "Night Drive" });
    const query = api.calls.filter((c) => c.path === "/tracks").at(-1)?.query as URLSearchParams;
    expect([...query.keys()].sort()).toEqual(["limit"]);
  });

  it("searches a moment after you stop typing", async () => {
    const api = mockApi({ ...HEALTH, ...signedIn(), ...noLikes, "GET /tracks": () => page([NIGHT]) });
    renderAt("/library");
    await screen.findByRole("link", { name: "Night Drive" });
    await userEvent.type(screen.getByRole("searchbox", { name: "Search by title or artist" }), "afterglow");
    await waitFor(() => expect(api.calls.some((c) => c.path === "/tracks" && c.query.get("q") === "afterglow")).toBe(true));
    expect(api.calls.filter((c) => c.path === "/tracks" && c.query.get("q") === "afterglow")).toHaveLength(1);
  });

  it("filters by key chips and clears every filter", async () => {
    const api = mockApi({ ...HEALTH, ...signedIn(), ...noLikes, "GET /tracks": () => page([NIGHT]) });
    renderAt("/library");
    await screen.findByRole("link", { name: "Night Drive" });
    expect(screen.queryByRole("button", { name: "Clear all filters" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "8A" }));
    expect(screen.getByRole("button", { name: "8A" })).toHaveAttribute("aria-pressed", "true");
    await waitFor(() => expect(api.calls.at(-1)?.query.getAll("key")).toEqual(["8A"]));
    await userEvent.click(screen.getByRole("button", { name: "Clear all filters" }));
    await waitFor(() => expect(api.calls.at(-1)?.query.getAll("key")).toEqual([]));
    expect(screen.getByRole("button", { name: "8A" })).toHaveAttribute("aria-pressed", "false");
  });

  it("filters by tempo typed into the boxes", async () => {
    const api = mockApi({ ...HEALTH, ...signedIn(), ...noLikes, "GET /tracks": () => page([NIGHT]) });
    renderAt("/library");
    await screen.findByRole("link", { name: "Night Drive" });
    await userEvent.type(screen.getByLabelText("Tempo from (BPM)"), "120");
    await waitFor(() => expect(api.calls.at(-1)?.query.get("bpmMin")).toBe("120"));
  });

  it("loads the next page from the cursor and keeps the first", async () => {
    const api = mockApi({
      ...HEALTH, ...signedIn(), ...noLikes,
      "GET /tracks": (call) => (call.query.get("cursor") === "c1" ? page([AFTER]) : page([NIGHT], "c1")),
    });
    renderAt("/library");
    await screen.findByRole("link", { name: "Night Drive" });
    await userEvent.click(screen.getByRole("button", { name: "Load more tracks" }));
    expect(await screen.findByRole("link", { name: "Afterglow Run" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Night Drive" })).toBeInTheDocument();
    expect(api.calls.at(-1)?.query.get("cursor")).toBe("c1");
    expect(screen.queryByRole("button", { name: "Load more tracks" })).toBeNull();
  });

  it("says when nothing matches and offers a way out", async () => {
    mockApi({ ...HEALTH, ...signedIn(), ...noLikes, "GET /tracks": () => page([]) });
    renderAt("/library?q=zzz");
    expect(await screen.findByText("No track matches these filters.")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Clear all filters" }).length).toBeGreaterThan(0);
  });

  it("explains a failure and tries again", async () => {
    let calls = 0;
    mockApi({ ...HEALTH, ...signedIn(), ...noLikes, "GET /tracks": () => (++calls === 1 ? apiError(500, "INTERNAL", "boom") : page([NIGHT])) });
    renderAt("/library");
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't load the tracks.");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("link", { name: "Night Drive" })).toBeInTheDocument();
  });

  it("starts a lounge from a track with that track already chosen", async () => {
    mockApi({ ...HEALTH, ...signedIn(), ...noLikes, "GET /tracks": () => page([NIGHT, AFTER]) });
    renderAt("/library");
    await userEvent.click(await screen.findByRole("button", { name: "Start lounge with Afterglow Run" }));
    const dialog = await screen.findByRole("dialog", { name: "Create a lounge" });
    await waitFor(() => expect(within(dialog).getByLabelText("Seed track")).toHaveValue("t_2003"));
  });
});

describe("a track's page", () => {
  const TIMELINE = [
    { id: "evt_1", ts: 12, type: "sample_credit", text: "Vocal chop sampled from a 1981 soul record." },
    { id: "evt_2", ts: 75, type: "trivia", text: "Recorded in one evening." },
  ];
  const MIXES = {
    tolerancePct: 8,
    items: [{ ...AFTER, bpmDeltaPct: 3.2, bpmRelation: "same", keyRelation: "adjacent" }],
  };
  const routes = (over: Record<string, unknown> = {}) => ({
    ...HEALTH, ...signedIn(), ...noLikes, ...quietDashboard,
    "GET /tracks/t_2001": () => ({ json: { ...NIGHT, artistBio: "A fictional duo." } }),
    "GET /tracks/t_2001/acoustic-profile": () => ({ json: { trackId: "t_2001", title: "Night Drive", artist: "Nova Circuit", acoustic: NIGHT.acoustic, timeline: TIMELINE } }),
    "GET /tracks/t_2001/compatible": () => ({ json: MIXES }),
    ...catalogue(NIGHT, AFTER),
    ...(over as Record<string, never>),
  });

  it("shows the facts, with chips that lead to the library", async () => {
    mockApi(routes());
    renderAt("/tracks/t_2001");
    expect(await screen.findByRole("heading", { name: "Night Drive" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Nova Circuit" })).toHaveAttribute("href", "/library?q=Nova+Circuit");
    const details = screen.getByRole("list", { name: "Track details" });
    const hrefs = within(details).getAllByRole("link").map((a) => a.getAttribute("href"));
    expect(hrefs).toEqual(["/library?bpmMin=120&bpmMax=128", "/library?key=8A", "/library?energyMin=0.68&energyMax=0.88"]);
    expect(screen.getByText("A fictional duo.")).toBeInTheDocument();
    expect(screen.getByText(/3:20/)).toBeInTheDocument();
  });

  it("lists the notes in time order with their kind", async () => {
    mockApi(routes());
    renderAt("/tracks/t_2001");
    const notes = within(await screen.findByRole("region", { name: "Notes" })).getAllByRole("listitem");
    expect(notes).toHaveLength(2);
    expect(notes[0]).toHaveTextContent("0:12");
    expect(notes[0]).toHaveTextContent("Sample credit");
    expect(notes[0]).toHaveTextContent("Vocal chop sampled from a 1981 soul record.");
    expect(notes[1]).toHaveTextContent("1:15");
    expect(notes[1]).toHaveTextContent("Trivia");
  });

  it("says so when a track has no notes", async () => {
    mockApi(routes({ "GET /tracks/t_2001/acoustic-profile": () => ({ json: { trackId: "t_2001", title: "Night Drive", artist: "Nova Circuit", acoustic: NIGHT.acoustic, timeline: [] } }) }));
    renderAt("/tracks/t_2001");
    expect(await screen.findByText("No notes have been written for this track yet.")).toBeInTheDocument();
  });

  it("lists the tracks that mix well, with the reason, each one openable", async () => {
    mockApi(routes());
    renderAt("/tracks/t_2001");
    const region = await screen.findByRole("region", { name: "Mixes well with" });
    expect(await within(region).findByRole("link", { name: "Afterglow Run" })).toHaveAttribute("href", "/tracks/t_2003");
    expect(within(region).getByText("neighbouring key, 3.2% off in tempo")).toBeInTheDocument();
  });

  it("describes a half-time and a double-time match in words", () => {
    expect(compatibleDetail({ ...AFTER, bpmDeltaPct: 1.5, bpmRelation: "double_time", keyRelation: "identical" })).toBe("same key, 1.5% off in double-time tempo");
    expect(compatibleDetail({ ...AFTER, bpmDeltaPct: 0, bpmRelation: "half_time", keyRelation: "relative" })).toBe("relative major or minor, 0% off in half-time tempo");
  });

  it("offers to queue it in a lounge where you are a Co-DJ, and to challenge in one where you listen", async () => {
    mockApi(routes({
      "GET /users/me/dashboard": () => ({
        json: { ...emptyDashboard, activeLounges: [
          { loungeId: "lg_1", vibeProfile: "Late Set", loungeRole: "co_dj", participantCount: 3 },
          { loungeId: "lg_2", vibeProfile: "Warm-up", loungeRole: "listener", participantCount: 8 },
        ] },
      }),
    }));
    renderAt("/tracks/t_2001");
    const add = await screen.findByRole("link", { name: "Add Night Drive to the queue in Late Set" });
    expect(add).toHaveAttribute("href", "/lounge/lg_1?add=t_2001");
    const challenge = screen.getByRole("link", { name: "Challenge with Night Drive in Warm-up" });
    expect(challenge).toHaveAttribute("href", "/lounge/lg_2?challenge=t_2001");
  });

  it("shows the first few lounges and the rest on request", async () => {
    const many = Array.from({ length: 6 }, (_, i) => ({ loungeId: `lg_${i}`, vibeProfile: `Lounge ${i}`, loungeRole: "host", participantCount: 1 }));
    mockApi(routes({ "GET /users/me/dashboard": () => ({ json: { ...emptyDashboard, activeLounges: many } }) }));
    renderAt("/tracks/t_2001");
    const region = await screen.findByRole("region", { name: "Send it to a lounge" });
    await within(region).findByText("Lounge 0");
    expect(within(region).getAllByRole("link")).toHaveLength(4);
    await userEvent.click(within(region).getByRole("button", { name: "Show 2 more lounges" }));
    expect(within(region).getAllByRole("link")).toHaveLength(6);
    await userEvent.click(within(region).getByRole("button", { name: "Show fewer lounges" }));
    expect(within(region).getAllByRole("link")).toHaveLength(4);
  });

  it("shows no 'show more' for a few lounges", async () => {
    mockApi(routes({ "GET /users/me/dashboard": () => ({ json: { ...emptyDashboard, activeLounges: [{ loungeId: "lg_1", vibeProfile: "Only", loungeRole: "host", participantCount: 1 }] } }) }));
    renderAt("/tracks/t_2001");
    const region = await screen.findByRole("region", { name: "Send it to a lounge" });
    await within(region).findByText("Only");
    expect(within(region).queryByRole("button")).toBeNull();
  });

  it("says what to do when you are in no lounge", async () => {
    mockApi(routes());
    renderAt("/tracks/t_2001");
    expect(await screen.findByText(/not in a lounge right now/)).toBeInTheDocument();
  });

  it("likes and unlikes, and tells you", async () => {
    const api = mockApi(routes({
      "PUT /tracks/t_2001/like": () => ({ json: { trackId: "t_2001", liked: true } }),
      "DELETE /tracks/t_2001/like": () => ({ json: { trackId: "t_2001", liked: false } }),
    }));
    renderAt("/tracks/t_2001");
    await userEvent.click(await screen.findByRole("button", { name: "Like Night Drive" }));
    expect(screen.getByRole("button", { name: "Remove Night Drive from your likes" })).toHaveAttribute("aria-pressed", "true");
    await waitFor(() => expect(api.count("PUT /tracks/t_2001/like")).toBe(1));
    expect(toasts()).toContain("Liked Night Drive");
    await userEvent.click(screen.getByRole("button", { name: "Remove Night Drive from your likes" }));
    await waitFor(() => expect(api.count("DELETE /tracks/t_2001/like")).toBe(1));
    expect(screen.getByRole("button", { name: "Like Night Drive" })).toHaveAttribute("aria-pressed", "false");
  });

  it("puts the like back and says why when the server refuses", async () => {
    mockApi(routes({ "PUT /tracks/t_2001/like": () => apiError(500, "INTERNAL", "boom") }));
    renderAt("/tracks/t_2001");
    await userEvent.click(await screen.findByRole("button", { name: "Like Night Drive" }));
    await waitFor(() => expect(toasts().some((t) => t.startsWith("Couldn't update your likes"))).toBe(true));
    expect(screen.getByRole("button", { name: "Like Night Drive" })).toHaveAttribute("aria-pressed", "false");
  });

  it("starts a lounge with this track already chosen", async () => {
    mockApi(routes());
    renderAt("/tracks/t_2001");
    await userEvent.click(await screen.findByRole("button", { name: "Start a lounge with this track" }));
    const dialog = await screen.findByRole("dialog", { name: "Create a lounge" });
    await waitFor(() => expect(within(dialog).getByLabelText("Seed track")).toHaveValue("t_2001"));
  });

  it("plays only when there is audio, and says so when there is none", async () => {
    mockApi(routes({ "GET /tracks/t_2001": () => ({ json: { ...NIGHT, audioAssetUrl: null, artistBio: "" } }) }));
    renderAt("/tracks/t_2001");
    expect(await screen.findByText(/no audio file yet/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Play Night Drive" })).toBeNull();
    expect(screen.queryByText(/^About /)).toBeNull();
  });

  it("explains a track that does not exist", async () => {
    mockApi({
      ...HEALTH, ...signedIn(), ...noLikes,
      "GET /tracks/t_9999": () => apiError(404, "NOT_FOUND", "Track not found."),
      "GET /tracks/t_9999/acoustic-profile": () => apiError(404, "NOT_FOUND", "Track not found."),
      "GET /tracks/t_9999/compatible": () => apiError(404, "NOT_FOUND", "Track not found."),
    });
    renderAt("/tracks/t_9999");
    expect(await screen.findByRole("heading", { name: "No such track" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to the library" })).toHaveAttribute("href", "/library");
  });
});

describe("liked tracks", () => {
  it("lists them, and an unliked one leaves the list at once", async () => {
    const api = mockApi({
      ...HEALTH, ...signedIn(),
      "GET /users/me/likes": () => ({ json: { items: [NIGHT, AFTER] } }),
      "DELETE /tracks/t_2001/like": () => ({ json: { trackId: "t_2001", liked: false } }),
    });
    renderAt("/liked");
    expect(await screen.findByRole("link", { name: "Night Drive" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Afterglow Run" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove Night Drive from your likes" }));
    await waitFor(() => expect(screen.queryByRole("link", { name: "Night Drive" })).toBeNull());
    expect(screen.getByRole("link", { name: "Afterglow Run" })).toBeInTheDocument();
    expect(api.count("DELETE /tracks/t_2001/like")).toBe(1);
  });

  it("sends you to the library when there is nothing yet", async () => {
    mockApi({ ...HEALTH, ...signedIn(), ...noLikes });
    renderAt("/liked");
    expect(await screen.findByText("You haven't liked any tracks yet.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Browse the library" })).toHaveAttribute("href", "/library");
  });

  it("explains a failure and tries again", async () => {
    let calls = 0;
    mockApi({ ...HEALTH, ...signedIn(), "GET /users/me/likes": () => (++calls === 1 ? apiError(500, "INTERNAL", "boom") : { json: { items: [NIGHT] } }) });
    renderAt("/liked");
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't load your liked tracks.");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("link", { name: "Night Drive" })).toBeInTheDocument();
  });
});

describe("the profile", () => {
  const routes = (over: Record<string, unknown> = {}) => ({
    ...HEALTH, ...signedIn(), ...noLikes,
    "GET /users/me/dashboard": () => ({ json: { ...emptyDashboard, activeLounges: [{ loungeId: "lg_1", vibeProfile: "A", loungeRole: "host", participantCount: 1 }], pastLounges: [] } }),
    ...(over as Record<string, never>),
  });

  it("shows who you are and where your activity lives", async () => {
    mockApi(routes());
    renderAt("/profile");
    expect(await screen.findByRole("heading", { name: "Profile and settings" })).toBeInTheDocument();
    expect(screen.getByText(/robin@example.com · Listener/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Liked tracks/ })).toHaveAttribute("href", "/liked");
    expect(await screen.findByRole("link", { name: /Live lounges/ })).toHaveTextContent("1");
  });

  it("saves a new name and shows it in the header", async () => {
    const api = mockApi(routes({ "PATCH /users/me": () => ({ json: { ...USER, displayName: "Robin Lee" } }) }));
    renderAt("/profile");
    const field = await screen.findByLabelText("Name shown to other people");
    expect(screen.getByRole("button", { name: "Save name" })).toBeDisabled();
    await userEvent.clear(field);
    await userEvent.type(field, "  Robin Lee ");
    await userEvent.click(screen.getByRole("button", { name: "Save name" }));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(api.calls.find((c) => c.method === "PATCH")?.json).toEqual({ displayName: "Robin Lee" });
    expect(useAuth.getState().user?.displayName).toBe("Robin Lee");
    expect(screen.getByRole("button", { name: /Account:\s*Robin Lee/ })).toBeInTheDocument();
    expect(toasts()).toContain("Your name is now Robin Lee");
  });

  it("refuses an empty name without asking the server", async () => {
    const api = mockApi(routes());
    renderAt("/profile");
    const field = await screen.findByLabelText("Name shown to other people");
    await userEvent.clear(field);
    await userEvent.type(field, "   ");
    await userEvent.click(screen.getByRole("button", { name: "Save name" }));
    expect(await screen.findByText("Use 1 to 40 characters.")).toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "PATCH")).toBe(false);
  });

  it("shows the server's reason when it refuses", async () => {
    mockApi(routes({ "PATCH /users/me": () => apiError(422, "VALIDATION_ERROR", "Some fields are invalid.", { displayName: "Display name must be 1 to 40 characters." }) }));
    renderAt("/profile");
    const field = await screen.findByLabelText("Name shown to other people");
    await userEvent.type(field, "x");
    await userEvent.click(screen.getByRole("button", { name: "Save name" }));
    expect(await screen.findByText("Display name must be 1 to 40 characters.")).toBeInTheDocument();
  });

  it("signs you out", async () => {
    const api = mockApi(routes({ "POST /auth/logout": () => ({ status: 204 }) }));
    renderAt("/profile");
    await userEvent.click(await screen.findByRole("button", { name: "Sign out" }));
    await waitFor(() => expect(api.count("POST /auth/logout")).toBe(1));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  });

  it("changes the motion setting", async () => {
    mockApi(routes());
    renderAt("/profile");
    await userEvent.click(await screen.findByLabelText("Reduced"));
    expect(document.documentElement.dataset.motion).toBe("reduced");
  });
});

describe("the dashboard's suggestions", () => {
  const RECS = {
    modelVersion: "m1", strategy: "hybrid",
    items: [
      { trackId: "t_2001", title: "Night Drive", artist: "Nova Circuit", score: 0.9, reason: { type: "similar_to", text: "Similar to Afterglow Run." } },
      { trackId: "t_2003", title: "Afterglow Run", artist: "Nova Circuit", score: 0.7, reason: { type: "popular", text: "Popular right now." } },
    ],
  };
  const routes = (over: Record<string, unknown> = {}) => ({
    ...HEALTH, ...signedIn(), ...noLikes, ...quietDashboard,
    "GET /recommendations/me": () => ({ json: RECS }),
    ...catalogue(NIGHT, AFTER),
    ...(over as Record<string, never>),
  });

  it("opens the track when you press its title or anywhere on the card", async () => {
    mockApi(routes({
      "GET /tracks/t_2001": () => ({ json: { ...NIGHT, artistBio: "" } }),
      "GET /tracks/t_2001/acoustic-profile": () => ({ json: { trackId: "t_2001", title: "Night Drive", artist: "Nova Circuit", acoustic: NIGHT.acoustic, timeline: [] } }),
      "GET /tracks/t_2001/compatible": () => ({ json: { tolerancePct: 8, items: [] } }),
    }));
    renderAt("/");
    const link = await screen.findByRole("link", { name: "Night Drive" });
    expect(link).toHaveAttribute("href", "/tracks/t_2001");
    expect(link.className).toContain("after:absolute");
    await userEvent.click(link);
    expect(await screen.findByRole("heading", { name: "Night Drive" })).toBeInTheDocument();
  });

  it("gives every suggestion a way to play it, like it and start a lounge from it", async () => {
    const api = mockApi(routes({ "PUT /tracks/t_2003/like": () => ({ json: { trackId: "t_2003", liked: true } }) }));
    renderAt("/");
    await screen.findByRole("link", { name: "Afterglow Run" });
    expect(screen.getByRole("button", { name: "Play Night Drive" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Play Afterglow Run" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Like Afterglow Run" }));
    await waitFor(() => expect(api.count("PUT /tracks/t_2003/like")).toBe(1));
    await userEvent.click(screen.getByRole("button", { name: "Start lounge with Afterglow Run" }));
    const dialog = await screen.findByRole("dialog", { name: "Create a lounge" });
    await waitFor(() => expect(within(dialog).getByLabelText("Seed track")).toHaveValue("t_2003"));
  });

  it("plays a suggestion and stops it", async () => {
    mockApi(routes());
    renderAt("/");
    await userEvent.click(await screen.findByRole("button", { name: "Play Night Drive" }));
    expect(usePreview.getState().current?.trackId).toBe("t_2001");
    expect(screen.getByRole("button", { name: "Stop Night Drive" })).toHaveAttribute("aria-pressed", "true");
    expect(HTMLMediaElement.prototype.play).toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Stop Night Drive" }));
    expect(usePreview.getState().current).toBeNull();
  });

  it("shows more when asked, and always offers the whole library", async () => {
    const many = Array.from({ length: 6 }, (_, i) => trackFixture(`t_30${i}`, `Track ${i}`, "Someone"));
    const api = mockApi(routes({
      "GET /recommendations/me": () => ({
        json: { ...RECS, items: many.map((t) => ({ trackId: t.trackId, title: t.title, artist: t.artist, score: 0.5, reason: { type: "popular", text: "Popular." } })) },
      }),
      ...catalogue(...many),
    }));
    renderAt("/");
    await userEvent.click(await screen.findByRole("button", { name: "Show more suggestions" }));
    await waitFor(() => expect(api.calls.some((c) => c.path === "/recommendations/me" && c.query.get("limit") === "24")).toBe(true));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Show more suggestions" })).toBeNull());
    expect(screen.getByRole("link", { name: "Browse the whole library" })).toHaveAttribute("href", "/library");
  });

  it("offers no 'show more' when there is nothing more to show", async () => {
    mockApi(routes());
    renderAt("/");
    await screen.findByRole("link", { name: "Night Drive" });
    expect(screen.queryByRole("button", { name: "Show more suggestions" })).toBeNull();
  });

  it("skips a suggestion it cannot look up instead of showing a dead card", async () => {
    mockApi(routes({
      "GET /recommendations/me": () => ({ json: { ...RECS, items: [...RECS.items, { trackId: "t_9999", title: "Ghost", artist: "Nobody", score: 0.1, reason: { type: "popular", text: "x" } }] } }),
      "GET /tracks/t_9999": () => apiError(404, "NOT_FOUND", "no"),
    }));
    renderAt("/");
    await screen.findByRole("link", { name: "Night Drive" });
    expect(screen.queryByText("Ghost")).toBeNull();
  });

  it("looks a track up on its own when it is not in the first hundred", async () => {
    mockApi(routes({
      ...catalogue(AFTER),
      "GET /tracks/t_2001": () => ({ json: { ...NIGHT, artistBio: "" } }),
    }));
    renderAt("/");
    expect(await screen.findByRole("link", { name: "Night Drive" })).toBeInTheDocument();
  });

  it("makes the taste tiles lead to the library", async () => {
    mockApi(routes({
      "GET /users/me/dashboard": () => ({ json: { ...emptyDashboard, tasteProfile: { sampleSize: 9, bpmRange: { min: 118, median: 124, max: 132 }, topKeys: [{ camelotKey: "8A", share: 0.5 }, { camelotKey: "9A", share: 0.3 }], avgEnergy: 0.79, avgValence: 0.61 } } }),
      "GET /users/me/likes": () => ({ json: { items: [NIGHT, AFTER] } }),
    }));
    renderAt("/");
    expect(await screen.findByRole("link", { name: /118 to 132 BPM/ })).toHaveAttribute("href", "/library?bpmMin=118&bpmMax=132");
    expect(screen.getByRole("link", { name: /^Key 8A/ })).toHaveAttribute("href", "/library?key=8A");
    expect(screen.getByRole("link", { name: /^Energy 0.79/ })).toHaveAttribute("href", "/library?energyMin=0.69&energyMax=0.89");
    const liked = await screen.findByRole("link", { name: "2 liked tracks. Open your likes" });
    expect(liked).toHaveAttribute("href", "/liked");
    expect(screen.queryByText("Average mood")).toBeNull();
  });

  it("no longer shows the system status to everyone", async () => {
    mockApi(routes());
    renderAt("/");
    await screen.findByRole("link", { name: "Night Drive" });
    expect(screen.queryByText("System status")).toBeNull();
  });
});

describe("past lounges", () => {
  const PAST = { loungeId: "lg_a", vibeProfile: "Friday Night", loungeRole: "host", startedAt: null, endedAt: "2026-12-01T10:00:00Z" };
  const OLD = {
    loungeId: "lg_a", inviteCode: "SP-XTEH", vibeProfile: "Friday Night", seedTrackId: "t_2001", currentTrackId: null, status: "ended",
    maxParticipants: 12, bpmTolerancePct: 4, soundclashEnabled: false, aiVerbosity: "chatty", segueApprovalRequired: true, locked: false,
    hostUserId: USER.id, loungeRole: "host", participantCount: 3, createdAt: "2026-12-01T09:00:00Z", startedAt: null, endedAt: "2026-12-01T10:00:00Z",
  };
  const routes = (over: Record<string, unknown> = {}) => ({
    ...HEALTH, ...signedIn(), ...noLikes,
    "GET /users/me/dashboard": () => ({ json: { ...emptyDashboard, pastLounges: [PAST] } }),
    "GET /recommendations/me": () => ({ json: { modelVersion: "m", strategy: "hybrid", items: [] } }),
    "GET /lounges/lg_a": () => ({ json: OLD }),
    ...(over as Record<string, never>),
  });

  it("starts a new lounge with the old one's first track and settings", async () => {
    const api = mockApi(routes({
      "POST /lounges": () => ({ status: 201, json: { loungeId: "lg_new", inviteCode: "SP-NEW1", status: "scheduled", hostUserId: USER.id, createdAt: "2026-12-19T10:00:00Z" } }),
      "GET /lounges/lg_new": () => ({ json: { ...OLD, loungeId: "lg_new", status: "scheduled" } }),
    }));
    renderAt("/");
    await userEvent.click(await screen.findByRole("button", { name: "Run back Friday Night" }));
    await waitFor(() => expect(api.count("POST /lounges")).toBe(1));
    expect(api.calls.find((c) => c.path === "/lounges" && c.method === "POST")?.json).toEqual({
      seedTrackId: "t_2001", vibeProfile: "Friday Night", maxParticipants: 12, bpmTolerancePct: 4,
      soundclashEnabled: false, aiVerbosity: "chatty", segueApprovalRequired: true,
    });
    expect(await screen.findByRole("heading", { name: "Friday Night" })).toBeInTheDocument();
  });

  it("says so when it cannot", async () => {
    mockApi(routes({ "GET /lounges/lg_a": () => apiError(403, "NOT_A_PARTICIPANT", "You haven't joined this lounge.") }));
    renderAt("/");
    await userEvent.click(await screen.findByRole("button", { name: "Run back Friday Night" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("You haven't joined this lounge.");
    expect(screen.getByRole("button", { name: "Run back Friday Night" })).toBeEnabled();
  });
});

describe("the admin page's new links", () => {
  it("shows the system status and a link to each track's public page", async () => {
    mockApi({ ...HEALTH, ...signedIn("admin"), ...catalogue(NIGHT) });
    renderAt("/admin");
    expect(await screen.findByText("System status")).toBeInTheDocument();
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Track" }), "t_2001");
    expect(screen.getByRole("link", { name: "Open the track page" })).toHaveAttribute("href", "/tracks/t_2001");
  });
});

describe("the preview player", () => {
  function host(path = "/library") {
    return render(
      <MemoryRouter initialEntries={[path]}>
        <PreviewHost />
      </MemoryRouter>,
    );
  }

  it("plays one track at a time, from the media address", () => {
    const { container } = host();
    const audio = container.querySelector("audio") as HTMLAudioElement;
    act(() => usePreview.getState().play({ trackId: "t_1", title: "One", audioAssetUrl: "/media/tracks/t_1.ogg" }));
    expect(audio.getAttribute("src")).toBe("http://localhost:8000/media/tracks/t_1.ogg");
    act(() => usePreview.getState().play({ trackId: "t_2", title: "Two", audioAssetUrl: "/media/tracks/t_2.ogg" }));
    expect(audio.getAttribute("src")).toBe("http://localhost:8000/media/tracks/t_2.ogg");
    expect(HTMLMediaElement.prototype.play).toHaveBeenCalledTimes(2);
  });

  it("stops when the track ends or fails", () => {
    const { container } = host();
    const audio = container.querySelector("audio") as HTMLAudioElement;
    act(() => usePreview.getState().play({ trackId: "t_1", title: "One", audioAssetUrl: "/media/tracks/t_1.ogg" }));
    act(() => {
      audio.dispatchEvent(new Event("ended"));
    });
    expect(usePreview.getState().current).toBeNull();
    act(() => usePreview.getState().play({ trackId: "t_1", title: "One", audioAssetUrl: "/media/tracks/t_1.ogg" }));
    act(() => {
      audio.dispatchEvent(new Event("error"));
    });
    expect(usePreview.getState().current).toBeNull();
  });

  it("stops when the browser refuses to play", async () => {
    HTMLMediaElement.prototype.play = vi.fn().mockRejectedValue(new Error("blocked"));
    host();
    act(() => usePreview.getState().play({ trackId: "t_1", title: "One", audioAssetUrl: "/media/tracks/t_1.ogg" }));
    await waitFor(() => expect(usePreview.getState().current).toBeNull());
  });

  it("never plays over a lounge", () => {
    usePreview.getState().play({ trackId: "t_1", title: "One", audioAssetUrl: "/media/tracks/t_1.ogg" });
    host("/lounge/lg_1");
    expect(usePreview.getState().current).toBeNull();
  });

  it("toggles from the button and shows no button without audio", () => {
    render(
      <MemoryRouter>
        <PlayButton track={{ trackId: "t_1", title: "One", audioAssetUrl: "/media/tracks/t_1.ogg" }} />
        <PlayButton track={{ trackId: "t_2", title: "Two", audioAssetUrl: null }} />
      </MemoryRouter>,
    );
    expect(screen.queryByRole("button", { name: "Play Two" })).toBeNull();
    act(() => screen.getByRole("button", { name: "Play One" }).click());
    expect(usePreview.getState().current?.trackId).toBe("t_1");
    act(() => screen.getByRole("button", { name: "Stop One" }).click());
    expect(usePreview.getState().current).toBeNull();
  });
});

describe("likes", () => {
  it("are forgotten when the person signs out", () => {
    useLikes.setState({ liked: { t_1: true }, status: "ready" });
    act(() => useAuth.setState({ status: "authenticated", user: USER as never }));
    act(() => useAuth.setState({ status: "anonymous", user: null }));
    expect(useLikes.getState().liked).toEqual({});
    expect(useLikes.getState().status).toBe("idle");
  });

  it("load once and not again until forced", async () => {
    const api = mockApi({ "GET /users/me/likes": () => ({ json: { items: [NIGHT] } }) });
    render(
      <MemoryRouter>
        <LikeButton track={{ trackId: "t_2001", title: "Night Drive" }} />
        <LikeButton track={{ trackId: "t_2003", title: "Afterglow Run" }} />
      </MemoryRouter>,
    );
    await waitFor(() => expect(screen.getByRole("button", { name: "Remove Night Drive from your likes" })).toBeInTheDocument());
    expect(api.count("GET /users/me/likes")).toBe(1);
    expect(screen.getByRole("button", { name: "Like Afterglow Run" })).toBeInTheDocument();
  });
});

describe("deleting a track (admin)", () => {
  const routes = (over: Record<string, unknown> = {}) => ({ ...HEALTH, ...signedIn("admin"), ...catalogue(NIGHT, AFTER), ...(over as Record<string, never>) });

  async function pick(id: string) {
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Track" }), id);
  }

  it("asks first, and Keep it changes nothing", async () => {
    const api = mockApi(routes());
    renderAt("/admin");
    await pick("t_2001");
    await userEvent.click(screen.getByRole("button", { name: "Delete this track" }));
    const confirm = screen.getByRole("alertdialog", { name: "Confirm delete" });
    expect(confirm).toHaveTextContent("Night Drive");
    expect(confirm).toHaveTextContent("can't be undone");
    await userEvent.click(within(confirm).getByRole("button", { name: "Keep it" }));
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(screen.getByRole("button", { name: "Delete this track" })).toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "DELETE")).toBe(false);
  });

  it("deletes the track, drops it from the list and says so", async () => {
    const api = mockApi(routes({ "DELETE /admin/tracks/t_2001": () => ({ json: { trackId: "t_2001", removedInteractions: 0 } }) }));
    renderAt("/admin");
    await pick("t_2001");
    await userEvent.click(screen.getByRole("button", { name: "Delete this track" }));
    await userEvent.click(within(screen.getByRole("alertdialog", { name: "Confirm delete" })).getByRole("button", { name: "Yes, delete it" }));
    await waitFor(() => expect(api.count("DELETE /admin/tracks/t_2001")).toBe(1));
    await waitFor(() => expect(screen.queryByRole("option", { name: /Night Drive/ })).toBeNull());
    expect(screen.getByRole("option", { name: /Afterglow Run/ })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Track" })).toHaveValue("");
    expect(screen.queryByRole("button", { name: "Delete this track" })).toBeNull();
    expect(toasts()).toContain("Deleted Night Drive");
  });

  it("tells you how many likes and plays went with it", async () => {
    mockApi(routes({ "DELETE /admin/tracks/t_2001": () => ({ json: { trackId: "t_2001", removedInteractions: 3 } }) }));
    renderAt("/admin");
    await pick("t_2001");
    await userEvent.click(screen.getByRole("button", { name: "Delete this track" }));
    await userEvent.click(screen.getByRole("button", { name: "Yes, delete it" }));
    await waitFor(() => expect(toasts()).toContain("3 likes and plays of it were removed too"));
  });

  it("explains why a track in use stays, and keeps it", async () => {
    mockApi(routes({ "DELETE /admin/tracks/t_2001": () => apiError(409, "TRACK_IN_USE", "Night Drive appears in the history of 2 lounges (as a starting track, in a queue or in a battle), so it can't be deleted.") }));
    renderAt("/admin");
    await pick("t_2001");
    await userEvent.click(screen.getByRole("button", { name: "Delete this track" }));
    await userEvent.click(screen.getByRole("button", { name: "Yes, delete it" }));
    expect(await screen.findByText(/appears in the history of 2 lounges/)).toBeInTheDocument();
    expect(screen.getByRole("option", { name: /Night Drive/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete this track" })).toBeEnabled();
    expect(toasts().some((t) => t.startsWith("Deleted"))).toBe(false);
  });

  it("starts from a fresh question for another track", async () => {
    mockApi(routes());
    renderAt("/admin");
    await pick("t_2001");
    await userEvent.click(screen.getByRole("button", { name: "Delete this track" }));
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    await pick("t_2003");
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(screen.getByRole("group", { name: "Delete Afterglow Run" })).toBeInTheDocument();
  });

  it("is not offered to anyone but an admin", async () => {
    mockApi({ ...HEALTH, ...signedIn("listener") });
    renderAt("/admin");
    expect(await screen.findByRole("alert")).toHaveTextContent("You don't have access to this page.");
    expect(screen.queryByRole("button", { name: "Delete this track" })).toBeNull();
  });
});
