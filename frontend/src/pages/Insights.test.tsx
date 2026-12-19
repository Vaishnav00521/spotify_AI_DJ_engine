import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "../App";
import { formatDuration } from "./AnalyticsPage";
import { apiError, catalogue, emptyDashboard, mockApi, resetAuth, session, trackFixture, USER } from "../test/api";

const HEALTH = { "GET /health": () => ({ json: { status: "ok", db: "ok" } }) };
const signedIn = (role = "listener") => ({ "POST /auth/refresh": () => ({ json: session({ user: { ...USER, role } }) }) });

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

beforeEach(() => resetAuth());

const TASTE = {
  sampleSize: 20,
  bpmRange: { min: 118, median: 124, max: 132 },
  topKeys: [{ camelotKey: "8A", share: 0.5 }, { camelotKey: "9A", share: 0.3 }],
  avgEnergy: 0.79,
  avgValence: 0.61,
};
const RECS = {
  modelVersion: "m1",
  strategy: "hybrid",
  items: [
    { trackId: "t_2007", title: "Neon Tide", artist: "Lumen Park", score: 0.9, reason: { type: "similar_to", text: "Similar to Night Drive, which you liked." } },
    { trackId: "t_2009", title: "Slow Orbit", artist: "Pale Harbour", score: 0.7, reason: { type: "popular", text: "Popular with listeners like you." } },
  ],
};

describe("dashboard: taste and suggestions", () => {
  it("shows the taste profile and each suggestion with its reason", async () => {
    const api = mockApi({
      ...HEALTH, ...signedIn(),
      "GET /users/me/dashboard": () => ({ json: { ...emptyDashboard, tasteProfile: TASTE } }),
      "GET /recommendations/me": () => ({ json: RECS }),
      ...catalogue(trackFixture("t_2007", "Neon Tide", "Lumen Park"), trackFixture("t_2009", "Slow Orbit", "Pale Harbour")),
    });
    renderAt("/");
    expect(await screen.findByText("118 to 132 BPM")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Key 8A/ })).toHaveAttribute("href", "/library?key=8A");
    expect(screen.getByRole("link", { name: /^Key 9A/ })).toHaveAttribute("href", "/library?key=9A");
    expect(screen.getByText("0.79")).toBeInTheDocument();
    expect(await screen.findByText("Neon Tide")).toBeInTheDocument();
    expect(screen.getByText("Similar to Night Drive, which you liked.")).toBeInTheDocument();
    expect(api.calls.find((c) => c.path === "/recommendations/me")?.query.get("limit")).toBe("6");
  });

  it("explains an empty profile and still works when suggestions fail", async () => {
    mockApi({
      ...HEALTH, ...signedIn(),
      "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
      "GET /recommendations/me": () => apiError(500, "INTERNAL", "boom"),
    });
    renderAt("/");
    expect(await screen.findByText(/Listen to a few tracks/)).toBeInTheDocument();
    expect(await screen.findByText("Suggestions aren't available right now.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create lounge" })).toBeInTheDocument();
  });

  it("links every past lounge to its summary", async () => {
    mockApi({
      ...HEALTH, ...signedIn(),
      "GET /users/me/dashboard": () => ({
        json: {
          ...emptyDashboard,
          pastLounges: [
            { loungeId: "lg_a", vibeProfile: "Hosted", endedAt: "2026-12-01T10:00:00Z", loungeRole: "host" },
            { loungeId: "lg_b", vibeProfile: "Joined", endedAt: "2026-12-02T10:00:00Z", loungeRole: "listener" },
          ],
        },
      }),
      "GET /recommendations/me": () => ({ json: { ...RECS, items: [] } }),
    });
    renderAt("/");
    expect(await screen.findByText("Hosted")).toBeInTheDocument();
    const links = screen.getAllByRole("link", { name: "Summary" });
    expect(links.map((l) => l.getAttribute("href"))).toEqual(["/lounges/lg_a/analytics", "/lounges/lg_b/analytics"]);
  });

  it("shows the admin link in the navigation only to admins", async () => {
    mockApi({
      ...HEALTH, ...signedIn("admin"),
      "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
      "GET /recommendations/me": () => ({ json: { ...RECS, items: [] } }),
    });
    renderAt("/");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "Admin" })).toHaveAttribute("href", "/admin");
  });

  it("does not show the admin link to anyone else", async () => {
    mockApi({
      ...HEALTH, ...signedIn("listener"),
      "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
      "GET /recommendations/me": () => ({ json: { ...RECS, items: [] } }),
    });
    renderAt("/");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(within(nav).queryByRole("link", { name: "Admin" })).toBeNull();
  });
});

describe("session summary", () => {
  const SUMMARY = {
    loungeId: "lg_a", status: "ended", durationSeconds: 3725, peakConcurrent: 6, battlesHeld: 2, aiQuestions: 3, tracksPlayed: 9,
    avgSentiment: 0.64,
    sentimentTimeline: [
      { ts: 1_000_000, score: 0.5, sampleSize: 2 },
      { ts: 1_060_000, score: 0.7, sampleSize: 5 },
      { ts: 1_120_000, score: 0.8, sampleSize: 6 },
    ],
  };

  it("shows each figure with a label", async () => {
    mockApi({ ...HEALTH, ...signedIn(), "GET /analytics/lounges/lg_a": () => ({ json: SUMMARY }) });
    renderAt("/lounges/lg_a/analytics");
    expect(await screen.findByRole("heading", { name: "Session summary" })).toBeInTheDocument();
    const figure = (label: string) => screen.getByText(label).closest("div");
    expect(figure("Duration")).toHaveTextContent("1 h 2 min");
    expect(figure("Peak listeners")).toHaveTextContent("6");
    expect(figure("Tracks played")).toHaveTextContent("9");
    expect(figure("Battles held")).toHaveTextContent("2");
    expect(figure("Questions for the DJ")).toHaveTextContent("3");
    expect(figure("Average mood")).toHaveTextContent("64 / 100");
  });

  it("describes the mood chart in words and offers the same readings as a table", async () => {
    mockApi({ ...HEALTH, ...signedIn(), "GET /analytics/lounges/lg_a": () => ({ json: SUMMARY }) });
    renderAt("/lounges/lg_a/analytics");
    expect(await screen.findByRole("img", { name: /3 readings, from 50 to 80 out of 100/ })).toBeInTheDocument();
    await userEvent.click(screen.getByText("Show the readings as a table"));
    const table = screen.getByRole("table", { name: "Room mood readings" });
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(4);
    expect(rows[2]).toHaveTextContent("1.0");
    expect(rows[2]).toHaveTextContent("70");
  });

  it("says so when no mood was recorded", async () => {
    mockApi({ ...HEALTH, ...signedIn(), "GET /analytics/lounges/lg_a": () => ({ json: { ...SUMMARY, avgSentiment: null, sentimentTimeline: [] } }) });
    renderAt("/lounges/lg_a/analytics");
    expect(await screen.findByText("No chat mood was recorded for this lounge.")).toBeInTheDocument();
    expect(screen.getByText("No data")).toBeInTheDocument();
  });

  it("explains a refusal and can try again", async () => {
    let calls = 0;
    mockApi({
      ...HEALTH, ...signedIn(),
      "GET /analytics/lounges/lg_a": () => (++calls === 1 ? apiError(403, "FORBIDDEN", "no") : { json: SUMMARY }),
    });
    renderAt("/lounges/lg_a/analytics");
    expect(await screen.findByRole("alert")).toHaveTextContent("You can only see the summary of a lounge you were in.");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Peak listeners")).toBeInTheDocument();
  });

  it.each([
    [0, "0 s"],
    [45, "45 s"],
    [125, "2 min 5 s"],
    [3725, "1 h 2 min"],
  ])("formats %i seconds as %s", (seconds, text) => {
    expect(formatDuration(seconds)).toBe(text);
  });
});

describe("admin", () => {
  const TRACKS = {
    items: [
      { trackId: "t_2001", title: "Night Drive", artist: "Neon Harbor", durationSeconds: 214, audioAssetUrl: null, acoustic: { bpm: 124, camelotKey: "8A", energy: 0.78, valence: 0.65 } },
    ],
    nextCursor: null,
  };
  const adminRoutes = { ...HEALTH, ...signedIn("admin"), "GET /tracks": () => ({ json: TRACKS }) };

  it("is closed to everyone else, and makes no admin request", async () => {
    const api = mockApi({ ...HEALTH, ...signedIn("listener") });
    renderAt("/admin");
    expect(await screen.findByRole("alert")).toHaveTextContent("You don't have access to this page.");
    expect(api.calls.some((c) => c.path.startsWith("/tracks"))).toBe(false);
  });

  it("saves a new acoustic profile and shows the figures that came back", async () => {
    const api = mockApi({
      ...adminRoutes,
      "PUT /admin/tracks/t_2001/acoustic-profile": (call) => ({ json: call.json }),
    });
    renderAt("/admin");
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Track" }), "t_2001");
    const form = screen.getByRole("form", { name: "Acoustic profile for Night Drive" });
    const bpm = within(form).getByLabelText("BPM");
    await userEvent.clear(bpm);
    await userEvent.type(bpm, "126");
    const key = within(form).getByLabelText("Camelot key");
    await userEvent.clear(key);
    await userEvent.type(key, "9a");
    await userEvent.click(within(form).getByRole("button", { name: "Save profile" }));
    expect(await within(form).findByText("Saved.")).toBeInTheDocument();
    expect(api.calls.find((c) => c.method === "PUT")?.json).toEqual({ bpm: 126, camelotKey: "9A", energy: 0.78, valence: 0.65 });
    expect(screen.getByText(/126 BPM · 9A/)).toBeInTheDocument();
  });

  it("shows the server's refusal for a bad profile", async () => {
    mockApi({
      ...adminRoutes,
      "PUT /admin/tracks/t_2001/acoustic-profile": () => apiError(422, "VALIDATION_ERROR", "BPM must be between 40 and 220."),
    });
    renderAt("/admin");
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Track" }), "t_2001");
    await userEvent.click(screen.getByRole("button", { name: "Save profile" }));
    expect(await screen.findByText("BPM must be between 40 and 220.")).toBeInTheDocument();
  });

  it("shows each refused field's own reason beside it", async () => {
    mockApi({
      ...adminRoutes,
      "PUT /admin/tracks/t_2001/acoustic-profile": () =>
        apiError(422, "VALIDATION_ERROR", "Some fields are invalid.", {
          bpm: "bpm must be greater than 0",
          camelotKey: "'13B' is not a valid Camelot key. Use 1A-12A or 1B-12B",
          energy: "energy must be between 0.0 and 1.0",
        }),
    });
    renderAt("/admin");
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Track" }), "t_2001");
    await userEvent.click(screen.getByRole("button", { name: "Save profile" }));
    expect(await screen.findByText("bpm must be greater than 0")).toBeInTheDocument();
    expect(screen.getByText(/'13B' is not a valid Camelot key/)).toBeInTheDocument();
    expect(screen.getByText("energy must be between 0.0 and 1.0")).toBeInTheDocument();
    const profile = screen.getByRole("form", { name: "Acoustic profile for Night Drive" });
    expect(within(profile).getByLabelText("BPM")).toHaveAttribute("aria-invalid", "true");
    expect(within(profile).getByLabelText("Valence")).not.toHaveAttribute("aria-invalid");
  });

  it("refuses a non-numeric tempo before asking the server", async () => {
    const api = mockApi(adminRoutes);
    renderAt("/admin");
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Track" }), "t_2001");
    const bpm = within(screen.getByRole("form", { name: "Acoustic profile for Night Drive" })).getByLabelText("BPM");
    await userEvent.clear(bpm);
    await userEvent.type(bpm, "fast");
    await userEvent.click(screen.getByRole("button", { name: "Save profile" }));
    expect(await screen.findByText("Tempo, energy and valence must be numbers.")).toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "PUT")).toBe(false);
  });

  it("adds a timeline note", async () => {
    const api = mockApi({
      ...adminRoutes,
      "POST /admin/tracks/t_2001/timeline": (call) => ({ status: 201, json: { id: "e1", ...(call.json as object) } }),
    });
    renderAt("/admin");
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Track" }), "t_2001");
    const form = screen.getByRole("form", { name: "Add a note to Night Drive" });
    await userEvent.clear(within(form).getByLabelText("At (seconds)"));
    await userEvent.type(within(form).getByLabelText("At (seconds)"), "42");
    await userEvent.selectOptions(within(form).getByLabelText("Type"), "sample_credit");
    await userEvent.type(within(form).getByLabelText("Note"), "Samples a choir loop.");
    await userEvent.click(within(form).getByRole("button", { name: "Add note" }));
    expect(await within(form).findByText("Note added.")).toBeInTheDocument();
    expect(api.calls.find((c) => c.method === "POST" && c.path.endsWith("/timeline"))?.json).toEqual({ ts: 42, type: "sample_credit", text: "Samples a choir loop." });
    expect(within(form).getByLabelText("Note")).toHaveValue("");
  });

  it("refuses a note time past the end of the track", async () => {
    const api = mockApi(adminRoutes);
    renderAt("/admin");
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Track" }), "t_2001");
    const form = screen.getByRole("form", { name: "Add a note to Night Drive" });
    await userEvent.clear(within(form).getByLabelText("At (seconds)"));
    await userEvent.type(within(form).getByLabelText("At (seconds)"), "999");
    await userEvent.type(within(form).getByLabelText("Note"), "x");
    await userEvent.click(within(form).getByRole("button", { name: "Add note" }));
    expect(await within(form).findByText("The time must be a whole number of seconds from 0 to 214.")).toBeInTheDocument();
    expect(api.calls.some((c) => c.path.endsWith("/timeline"))).toBe(false);
  });

  const NEW_TRACK = {
    trackId: "t_2062",
    title: "Glass Harbour",
    artist: "Nova Circuit",
    durationSeconds: 128,
    audioAssetUrl: null,
    acoustic: { bpm: 126, camelotKey: "9B", energy: 0.7, valence: 0.6 },
    artistBio: "A fictional duo.",
  };

  async function fillNewTrack(overrides: Record<string, string> = {}) {
    const form = await screen.findByRole("form", { name: "New track" });
    const values: Record<string, string> = {
      Title: "Glass Harbour",
      Artist: "Nova Circuit",
      "Length (seconds)": "128",
      BPM: "126",
      "Camelot key": "9b",
      Energy: "0.7",
      Valence: "0.6",
      "Artist bio (optional)": "A fictional duo.",
      ...overrides,
    };
    for (const [label, value] of Object.entries(values)) {
      const input = within(form).getByLabelText(label);
      await userEvent.clear(input);
      if (value) await userEvent.type(input, value);
    }
    return form;
  }

  it("creates a track, selects it, and says to add its audio", async () => {
    const api = mockApi({
      ...adminRoutes,
      "POST /admin/tracks": () => ({ status: 201, json: NEW_TRACK }),
    });
    renderAt("/admin");
    const form = await fillNewTrack();
    await userEvent.click(within(form).getByRole("button", { name: "Create track" }));
    expect(await within(form).findByText("Created Glass Harbour (t_2062). Add its audio below.")).toBeInTheDocument();
    expect(api.calls.find((c) => c.method === "POST" && c.path === "/admin/tracks")?.json).toEqual({
      title: "Glass Harbour",
      artist: "Nova Circuit",
      durationSeconds: 128,
      acoustic: { bpm: 126, camelotKey: "9B", energy: 0.7, valence: 0.6 },
      artistBio: "A fictional duo.",
    });
    expect(screen.getByRole("combobox", { name: "Track" })).toHaveValue("t_2062");
    expect(screen.getByRole("form", { name: "Audio for Glass Harbour" })).toBeInTheDocument();
    expect(within(form).getByLabelText("Title")).toHaveValue("");
  });

  it("shows each refused field's own reason beside it when creating a track", async () => {
    mockApi({
      ...adminRoutes,
      "POST /admin/tracks": () =>
        apiError(422, "VALIDATION_ERROR", "Some fields are invalid.", {
          title: "title must be 1 to 120 characters",
          "acoustic.bpm": "bpm must be greater than 0",
          "acoustic.camelotKey": "'13B' is not a valid Camelot key. Use 1A-12A or 1B-12B",
        }),
    });
    renderAt("/admin");
    const form = await fillNewTrack({ Title: "x", BPM: "1", "Camelot key": "13b" });
    await userEvent.click(within(form).getByRole("button", { name: "Create track" }));
    expect(await within(form).findByText("title must be 1 to 120 characters")).toBeInTheDocument();
    expect(within(form).getByText("bpm must be greater than 0")).toBeInTheDocument();
    expect(within(form).getByText(/'13B' is not a valid Camelot key/)).toBeInTheDocument();
    expect(within(form).getByLabelText("BPM")).toHaveAttribute("aria-invalid", "true");
    expect(within(form).getByLabelText("Energy")).not.toHaveAttribute("aria-invalid");
    expect(within(form).getByLabelText("Title")).toHaveValue("x");
  });

  it.each([
    ["a length that is not a whole number", { "Length (seconds)": "12.5" }, "Enter the length as a whole number of seconds."],
    ["a missing length", { "Length (seconds)": "" }, "Enter the length as a whole number of seconds."],
    ["a tempo that is not a number", { BPM: "fast" }, "Tempo, energy and valence must be numbers."],
    ["a missing energy", { Energy: "" }, "Tempo, energy and valence must be numbers."],
  ])("refuses %s before asking the server", async (_name, overrides, text) => {
    const api = mockApi(adminRoutes);
    renderAt("/admin");
    const form = await fillNewTrack(overrides);
    await userEvent.click(within(form).getByRole("button", { name: "Create track" }));
    expect(await within(form).findByText(text)).toBeInTheDocument();
    expect(api.calls.some((c) => c.path.startsWith("/admin"))).toBe(false);
  });

  const clip = (name = "clip.ogg") => new File([new Uint8Array([79, 103, 103, 83])], name, { type: "audio/ogg" });

  async function openAudioForm() {
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Track" }), "t_2001");
    return screen.getByRole("form", { name: "Audio for Night Drive" });
  }

  it("starts with no audio, uploads a file, and then shows the audio it now has", async () => {
    const api = mockApi({
      ...adminRoutes,
      "POST /admin/tracks/t_2001/audio": () => ({ json: { audioAssetUrl: "/media/tracks/t_2001.ogg" } }),
    });
    renderAt("/admin");
    const form = await openAudioForm();
    expect(within(form).getByText("No audio yet.")).toBeInTheDocument();
    await userEvent.upload(within(form).getByLabelText("Audio file"), clip());
    await userEvent.click(within(form).getByRole("button", { name: "Upload audio" }));
    expect(await within(form).findByText("Audio saved.")).toBeInTheDocument();
    expect(within(form).getByText("Current audio: /media/tracks/t_2001.ogg")).toBeInTheDocument();
    const sent = api.calls.find((c) => c.path === "/admin/tracks/t_2001/audio");
    expect(sent?.method).toBe("POST");
    const file = sent?.multipart?.get("file");
    expect(file).toBeInstanceOf(File);
    expect((file as File).name).toBe("clip.ogg");
    expect(sent?.headers.get("Content-Type")).toBeNull();
    expect(sent?.headers.get("Authorization")).toMatch(/^Bearer /);
  });

  it("asks for a file before it sends anything", async () => {
    const api = mockApi(adminRoutes);
    renderAt("/admin");
    const form = await openAudioForm();
    await userEvent.click(within(form).getByRole("button", { name: "Upload audio" }));
    expect(await within(form).findByText("Choose an audio file first.")).toBeInTheDocument();
    expect(api.calls.some((c) => c.path.startsWith("/admin"))).toBe(false);
  });

  it("refuses a file over 25 MB without sending it", async () => {
    const api = mockApi(adminRoutes);
    renderAt("/admin");
    const form = await openAudioForm();
    const big = clip("big.wav");
    Object.defineProperty(big, "size", { value: 25 * 1024 * 1024 + 1 });
    await userEvent.upload(within(form).getByLabelText("Audio file"), big);
    await userEvent.click(within(form).getByRole("button", { name: "Upload audio" }));
    expect(await within(form).findByText("That file is over 25 MB.")).toBeInTheDocument();
    expect(api.calls.some((c) => c.path.startsWith("/admin"))).toBe(false);
  });

  it("shows the server's reason beside the file when it is not audio", async () => {
    mockApi({
      ...adminRoutes,
      "POST /admin/tracks/t_2001/audio": () =>
        apiError(422, "VALIDATION_ERROR", "That isn't a supported audio file.", { file: "Use a WAV, OGG or MP3 file." }),
    });
    renderAt("/admin");
    const form = await openAudioForm();
    await userEvent.upload(within(form).getByLabelText("Audio file"), clip("not-really.ogg"));
    await userEvent.click(within(form).getByRole("button", { name: "Upload audio" }));
    expect(await within(form).findByText("Use a WAV, OGG or MP3 file.")).toBeInTheDocument();
    expect(within(form).getByLabelText("Audio file")).toHaveAttribute("aria-invalid", "true");
    expect(within(form).queryByText("Audio saved.")).not.toBeInTheDocument();
  });

  it("reports a server refusal for a file that is too large", async () => {
    mockApi({
      ...adminRoutes,
      "POST /admin/tracks/t_2001/audio": () => apiError(413, "FILE_TOO_LARGE", "Audio files can be up to 25 MB."),
    });
    renderAt("/admin");
    const form = await openAudioForm();
    await userEvent.upload(within(form).getByLabelText("Audio file"), clip());
    await userEvent.click(within(form).getByRole("button", { name: "Upload audio" }));
    expect(await within(form).findByText("Audio files can be up to 25 MB.")).toBeInTheDocument();
  });

  it("offers a player for audio the track already has", async () => {
    mockApi({
      ...HEALTH,
      ...signedIn("admin"),
      "GET /tracks": () => ({ json: { items: [{ ...TRACKS.items[0], audioAssetUrl: "/media/tracks/t_2001.ogg" }], nextCursor: null } }),
    });
    renderAt("/admin");
    const form = await openAudioForm();
    expect(within(form).getByText("Current audio: /media/tracks/t_2001.ogg")).toBeInTheDocument();
    expect(form.querySelector("audio")?.getAttribute("src")).toMatch(/\/media\/tracks\/t_2001\.ogg$/);
  });

  it("starts a retrain, and reports one already running", async () => {
    let n = 0;
    mockApi({
      ...adminRoutes,
      "POST /admin/recommender/retrain": () => ({ status: 202, json: { status: ++n === 1 ? "started" : "already_running" } }),
    });
    renderAt("/admin");
    await userEvent.click(await screen.findByRole("button", { name: "Retrain now" }));
    expect(await screen.findByText(/Retraining started/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retrain now" }));
    await waitFor(() => expect(screen.getByText("A retrain is already running.")).toBeInTheDocument());
  });
});
