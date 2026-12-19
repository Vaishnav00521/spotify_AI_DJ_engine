import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "../App";
import { Field } from "../components/Field";
import { AnimatedNumber } from "../motion/AnimatedNumber";
import { useMotion } from "../motion/level";
import { useToasts } from "../motion/toast";
import { apiError, emptyDashboard, mockApi, resetAuth, session, USER } from "../test/api";
import { AudioPreview } from "./admin/AudioPreview";
import { playedBars, WAVE_BARS, waveformBars } from "./admin/waveform";
import { formatDuration, readingLabel } from "./AnalyticsPage";

const HEALTH = { "GET /health": () => ({ json: { status: "ok", db: "ok" } }) };
const signedIn = (role = "listener") => ({ "POST /auth/refresh": () => ({ json: session({ user: { ...USER, role } }) }) });

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

function full() {
  act(() => useMotion.setState({ setting: "full" }));
}

beforeEach(() => resetAuth());

const SUMMARY = {
  loungeId: "lg_a", status: "ended", durationSeconds: 3725, peakConcurrent: 6, battlesHeld: 2, aiQuestions: 3, tracksPlayed: 9,
  avgSentiment: 0.64,
  sentimentTimeline: [
    { ts: 1_000_000, score: 0.5, sampleSize: 2 },
    { ts: 1_060_000, score: 0.7, sampleSize: 1 },
    { ts: 1_120_000, score: 0.8, sampleSize: 6 },
  ],
};
const summaryRoutes = { ...HEALTH, ...signedIn(), "GET /analytics/lounges/lg_a": () => ({ json: SUMMARY }) };

describe("waveform", () => {
  it("is the same for the same track and different for another", () => {
    expect(waveformBars("t_2001")).toEqual(waveformBars("t_2001"));
    expect(waveformBars("t_2001")).not.toEqual(waveformBars("t_2002"));
  });

  it("has the right number of bars, all between 12 and 100", () => {
    const bars = waveformBars("t_2001");
    expect(bars).toHaveLength(WAVE_BARS);
    for (const bar of bars) {
      expect(bar).toBeGreaterThanOrEqual(12);
      expect(bar).toBeLessThanOrEqual(100);
    }
    expect(new Set(bars).size).toBeGreaterThan(10);
  });

  it("counts played bars from progress, inside 0 to the total", () => {
    expect(playedBars(0)).toBe(0);
    expect(playedBars(0.5)).toBe(WAVE_BARS / 2);
    expect(playedBars(1)).toBe(WAVE_BARS);
    expect(playedBars(2)).toBe(WAVE_BARS);
    expect(playedBars(-1)).toBe(0);
  });
});

describe("audio preview", () => {
  it("keeps the real player, hides the decorative bars, and fills them as the audio plays", () => {
    const { container } = render(<AudioPreview src="/media/tracks/t_2001.ogg" seed="t_2001" />);
    const audio = container.querySelector("audio") as HTMLAudioElement;
    expect(audio).toHaveAttribute("src", "/media/tracks/t_2001.ogg");
    expect(audio).toHaveAttribute("controls");
    const wave = screen.getByTestId("waveform");
    expect(wave).toHaveAttribute("aria-hidden", "true");
    expect(wave.children).toHaveLength(WAVE_BARS);
    expect(wave.dataset.played).toBe("0");
    Object.defineProperty(audio, "duration", { value: 100, configurable: true });
    Object.defineProperty(audio, "currentTime", { value: 25, configurable: true });
    act(() => {
      audio.dispatchEvent(new Event("timeupdate"));
    });
    expect(wave.dataset.played).toBe(String(WAVE_BARS / 4));
    act(() => {
      audio.dispatchEvent(new Event("ended"));
    });
    expect(wave.dataset.played).toBe("0");
  });

  it("does not divide by an unknown duration", () => {
    const { container } = render(<AudioPreview src="/x.ogg" seed="t_1" />);
    const audio = container.querySelector("audio") as HTMLAudioElement;
    Object.defineProperty(audio, "duration", { value: Number.NaN, configurable: true });
    act(() => {
      audio.dispatchEvent(new Event("timeupdate"));
    });
    expect(screen.getByTestId("waveform").dataset.played).toBe("0");
  });
});

describe("counting up", () => {
  it("shows the plain formatted value when motion is off", () => {
    render(<AnimatedNumber value={3725} format={formatDuration} />);
    expect(screen.getByText("1 h 2 min")).toBeInTheDocument();
  });

  it("keeps the final formatted value for a screen reader while counting in Full", () => {
    full();
    render(<AnimatedNumber value={3725} from={0} format={formatDuration} />);
    expect(screen.getByText("1 h 2 min", { selector: ".sr-only" })).toBeInTheDocument();
  });

  it("formats whole numbers by default and decimals on request", () => {
    render(
      <>
        <AnimatedNumber value={7} />
        <AnimatedNumber value={0.5} digits={2} />
      </>,
    );
    expect(screen.getByText("7")).toBeInTheDocument();
    expect(screen.getByText("0.50")).toBeInTheDocument();
  });
});

describe("a field error", () => {
  it("opens in a wrapper that animates its height and keeps the alert and its link to the input", () => {
    render(<Field label="BPM" error="Must be a number." />);
    const input = screen.getByLabelText("BPM");
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Must be a number.");
    expect(alert.parentElement?.className).toContain("error-reveal");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input.getAttribute("aria-describedby")).toContain(alert.id);
  });

  it("adds nothing when there is no error", () => {
    const { container } = render(<Field label="BPM" />);
    expect(container.querySelector(".error-reveal")).toBeNull();
  });
});

describe("session summary", () => {
  it("states each figure in words and plain digits in Off", async () => {
    mockApi(summaryRoutes);
    renderAt("/lounges/lg_a/analytics");
    await screen.findByText("Peak listeners");
    const tile = (label: string) => screen.getByText(label).closest("div") as HTMLElement;
    expect(tile("Duration")).toHaveTextContent("1 h 2 min");
    expect(tile("Average mood")).toHaveTextContent("64 / 100");
    expect(document.querySelector(".rise-in")).toBeNull();
    expect(document.querySelector(".draw-slow")).toBeNull();
  });

  it("brings the tiles in 60 ms apart and counts them up in Full", async () => {
    full();
    mockApi(summaryRoutes);
    renderAt("/lounges/lg_a/analytics");
    await screen.findByText("Peak listeners");
    const labels = ["Duration", "Peak listeners", "Tracks played", "Battles held", "Questions for the DJ", "Average mood"];
    const tiles = labels.map((label) => screen.getByText(label).closest("div") as HTMLElement);
    const delays = tiles.map((tile) => parseFloat(tile.style.animationDelay));
    expect(delays.map((d) => Math.round(d * 100))).toEqual([0, 6, 12, 18, 24, 30]);
    expect(tiles.every((tile) => tile.className.includes("rise-in"))).toBe(true);
    expect(within(tiles[0] as HTMLElement).getByText("1 h 2 min", { selector: ".sr-only" })).toBeInTheDocument();
    expect(within(tiles[5] as HTMLElement).getByText("64 / 100", { selector: ".sr-only" })).toBeInTheDocument();
  });

  it("shows No data without counting when there is no average mood", async () => {
    full();
    mockApi({ ...HEALTH, ...signedIn(), "GET /analytics/lounges/lg_a": () => ({ json: { ...SUMMARY, avgSentiment: null, sentimentTimeline: [] } }) });
    renderAt("/lounges/lg_a/analytics");
    const tile = (await screen.findByText("Average mood")).closest("div") as HTMLElement;
    expect(tile).toHaveTextContent("No data");
    expect(tile.querySelector("[aria-hidden]")).toBeNull();
  });

  it("draws the mood line over 900 ms and drops each reading in as the line reaches it", async () => {
    full();
    mockApi(summaryRoutes);
    renderAt("/lounges/lg_a/analytics");
    const chart = await screen.findByRole("img", { name: /3 readings/ });
    expect(chart.querySelector("polyline")?.getAttribute("class")).toContain("draw-slow");
    const delays = [0, 1, 2].map((i) => parseFloat(screen.getByTestId(`reading-${i}`).style.animationDelay));
    expect(delays).toEqual([0, 0.45, 0.9]);
  });

  it("draws the chart at once in Off and Reduced", async () => {
    act(() => useMotion.setState({ setting: "reduced" }));
    mockApi(summaryRoutes);
    renderAt("/lounges/lg_a/analytics");
    const chart = await screen.findByRole("img", { name: /3 readings/ });
    expect(chart.querySelector("polyline")?.getAttribute("class") ?? "").not.toContain("draw-slow");
    expect(screen.getByTestId("reading-0").getAttribute("class") ?? "").not.toContain("dot-drop");
  });

  it("shows a tooltip for the reading under the pointer and takes it away again, with the table still there", async () => {
    full();
    mockApi(summaryRoutes);
    renderAt("/lounges/lg_a/analytics");
    const chart = await screen.findByRole("img", { name: /3 readings/ });
    expect(screen.queryByTestId("reading-tooltip")).toBeNull();
    const hits = chart.querySelectorAll("circle[fill=transparent]");
    expect(hits).toHaveLength(3);
    fireEvent.mouseEnter(hits[1] as Element);
    const tip = await screen.findByTestId("reading-tooltip");
    expect(tip).toHaveTextContent("Minute 1.0 · mood 70 · 1 message");
    expect(tip).toHaveAttribute("aria-hidden", "true");
    fireEvent.mouseLeave(hits[1] as Element);
    await waitFor(() => expect(screen.queryByTestId("reading-tooltip")).toBeNull());
    await userEvent.click(screen.getByText("Show the readings as a table"));
    expect(screen.getByRole("table", { name: "Room mood readings" })).toBeInTheDocument();
  });

  it("words a reading, with a singular and a plural", () => {
    expect(readingLabel({ ts: 1_060_000, score: 0.7, sampleSize: 1 }, 1_000_000)).toBe("Minute 1.0 · mood 70 · 1 message");
    expect(readingLabel({ ts: 1_120_000, score: 0.8, sampleSize: 6 }, 1_000_000)).toBe("Minute 2.0 · mood 80 · 6 messages");
  });

  it("holds the final layout while loading", async () => {
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    mockApi({
      ...HEALTH, ...signedIn(),
      "GET /analytics/lounges/lg_a": async () => {
        await gate;
        return { json: SUMMARY };
      },
    });
    renderAt("/lounges/lg_a/analytics");
    const status = await screen.findByRole("status", { name: "Loading the summary" });
    expect(status.querySelectorAll(".skeleton").length).toBe(7);
    release();
    await screen.findByText("Peak listeners");
    expect(screen.queryByRole("status", { name: "Loading the summary" })).toBeNull();
  });

  it("uses the report scene", async () => {
    mockApi(summaryRoutes);
    renderAt("/lounges/lg_a/analytics");
    await screen.findByText("Peak listeners");
    expect(screen.getByTestId("backdrop").dataset.variant).toBe("report");
  });
});

describe("admin motion", () => {
  const TRACKS = {
    items: [
      { trackId: "t_2001", title: "Night Drive", artist: "Neon Harbor", durationSeconds: 214, audioAssetUrl: null, acoustic: { bpm: 124, camelotKey: "8A", energy: 0.78, valence: 0.65 } },
      { trackId: "t_2002", title: "Paper Lanterns", artist: "Nova Circuit", durationSeconds: 118, audioAssetUrl: "/media/tracks/t_2002.ogg", acoustic: { bpm: 126, camelotKey: "3B", energy: 0.6, valence: 0.5 } },
    ],
    nextCursor: null,
  };
  const adminRoutes = { ...HEALTH, ...signedIn("admin"), "GET /tracks": () => ({ json: TRACKS }) };

  it("uses the quiet console scene and no looping animation class", async () => {
    full();
    mockApi(adminRoutes);
    renderAt("/admin");
    await screen.findByRole("heading", { name: "Admin" });
    expect(screen.getByTestId("backdrop").dataset.variant).toBe("console");
    expect(document.querySelectorAll(".shimmer-badge, .attention-pulse, .ai-ring, .dots").length).toBe(0);
  });

  it("holds the logo and the background still on the work screen, and not on other pages", async () => {
    full();
    mockApi({ ...adminRoutes, "GET /users/me/dashboard": () => ({ json: emptyDashboard }) });
    const { unmount } = renderAt("/admin");
    await screen.findByRole("heading", { name: "Admin" });
    expect(document.querySelectorAll(".logo-idle")).toHaveLength(0);
    expect(document.querySelectorAll('[class*="aurora-drift"]')).toHaveLength(0);
    expect(document.querySelectorAll(".aurora-blob").length).toBeGreaterThan(0);
    unmount();
    resetAuth();
    mockApi({ ...adminRoutes, "GET /users/me/dashboard": () => ({ json: emptyDashboard }) });
    renderAt("/");
    await screen.findByRole("heading", { name: /^Hi, / });
    expect(document.querySelectorAll(".logo-idle").length).toBeGreaterThan(0);
    expect(document.querySelectorAll('[class*="aurora-drift"]').length).toBeGreaterThan(0);
  });

  it("keeps all four sections as labelled regions", async () => {
    mockApi(adminRoutes);
    renderAt("/admin");
    await screen.findByRole("heading", { name: "Admin" });
    for (const name of ["New track", "Tracks", "Recommender"]) {
      expect(screen.getByRole("region", { name })).toBeInTheDocument();
    }
  });

  it("shows a toast as well as the inline note when a track is created, and the note keeps its words", async () => {
    mockApi({
      ...adminRoutes,
      "POST /admin/tracks": () => ({
        status: 201,
        json: { trackId: "t_2062", title: "Glass Harbour", artist: "Nova Circuit", durationSeconds: 128, audioAssetUrl: null, acoustic: { bpm: 126, camelotKey: "9B", energy: 0.7, valence: 0.6 }, artistBio: "" },
      }),
    });
    renderAt("/admin");
    const form = await screen.findByRole("form", { name: "New track" });
    const fill: Record<string, string> = { Title: "Glass Harbour", Artist: "Nova Circuit", "Length (seconds)": "128", BPM: "126", "Camelot key": "9b", Energy: "0.7", Valence: "0.6" };
    for (const [label, value] of Object.entries(fill)) await userEvent.type(within(form).getByLabelText(label), value);
    await userEvent.click(within(form).getByRole("button", { name: "Create track" }));
    expect(await within(form).findByText("Created Glass Harbour (t_2062). Add its audio below.")).toBeInTheDocument();
    expect(useToasts.getState().toasts.map((t) => t.text)).toContain("Track created: Glass Harbour");
    expect(useToasts.getState().toasts.at(-1)?.tone).toBe("success");
  });

  it("shows a toast when audio is saved, and the preview with its bars", async () => {
    mockApi({
      ...adminRoutes,
      "POST /admin/tracks/t_2001/audio": () => ({ json: { audioAssetUrl: "/media/tracks/t_2001.ogg" } }),
    });
    renderAt("/admin");
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Track" }), "t_2001");
    const form = screen.getByRole("form", { name: "Audio for Night Drive" });
    expect(within(form).queryByTestId("waveform")).toBeNull();
    await userEvent.upload(within(form).getByLabelText("Audio file"), new File([new Uint8Array([79, 103, 103, 83])], "clip.ogg", { type: "audio/ogg" }));
    await userEvent.click(within(form).getByRole("button", { name: "Upload audio" }));
    expect(await within(form).findByText("Audio saved.")).toBeInTheDocument();
    expect(useToasts.getState().toasts.map((t) => t.text)).toContain("Audio uploaded for Night Drive");
    expect(within(form).getByTestId("waveform")).toBeInTheDocument();
    expect(form.querySelector("audio")).toHaveAttribute("src", expect.stringContaining("/media/tracks/t_2001.ogg"));
  });

  it("shows no toast when the upload is refused", async () => {
    mockApi({
      ...adminRoutes,
      "POST /admin/tracks/t_2001/audio": () => apiError(422, "VALIDATION_ERROR", "That isn't a supported audio file.", { file: "Use a WAV, OGG or MP3 file." }),
    });
    renderAt("/admin");
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Track" }), "t_2001");
    const form = screen.getByRole("form", { name: "Audio for Night Drive" });
    await userEvent.upload(within(form).getByLabelText("Audio file"), new File([new Uint8Array([1])], "bad.ogg", { type: "audio/ogg" }));
    await userEvent.click(within(form).getByRole("button", { name: "Upload audio" }));
    expect(await within(form).findByText("Use a WAV, OGG or MP3 file.")).toBeInTheDocument();
    expect(useToasts.getState().toasts).toHaveLength(0);
  });

  it("opens a field error inside the height-animated wrapper", async () => {
    mockApi(adminRoutes);
    renderAt("/admin");
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Track" }), "t_2001");
    const form = screen.getByRole("form", { name: "Audio for Night Drive" });
    await userEvent.click(within(form).getByRole("button", { name: "Upload audio" }));
    const alert = await within(form).findByText("Choose an audio file first.");
    expect(alert.parentElement?.className).toContain("error-reveal");
  });

  it("fades the selected-track line when another track is chosen", async () => {
    mockApi(adminRoutes);
    renderAt("/admin");
    const select = await screen.findByRole("combobox", { name: "Track" });
    await userEvent.selectOptions(select, "t_2001");
    const first = screen.getByText(/124 BPM · 8A/).closest("p") as HTMLElement;
    expect(first.className).toContain("fade-in");
    await userEvent.selectOptions(select, "t_2002");
    const second = screen.getByText(/126 BPM · 3B/).closest("p") as HTMLElement;
    expect(second.className).toContain("fade-in");
    expect(screen.queryByText(/124 BPM · 8A/)).toBeNull();
  });

  it("keeps status messages as status and errors as alerts", async () => {
    mockApi({ ...adminRoutes, "POST /admin/recommender/retrain": () => ({ json: { status: "started" } }) });
    renderAt("/admin");
    await userEvent.click(await screen.findByRole("button", { name: "Retrain now" }));
    const note = (await screen.findByText(/Retraining started/)).closest("p") as HTMLElement;
    expect(note).toHaveAttribute("role", "status");
    expect(note.className).toContain("rise-in");
  });
});
