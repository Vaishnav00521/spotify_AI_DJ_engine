import { act, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";

import { trackFixture } from "../../test/api";
import { CoverArt } from "../../room/ui/CoverArt";
import { AmbientCover } from "./AmbientCover";
import { coverSrc, loadCover, rememberCover, tinySrc } from "./coverImage";
import { MiniCover } from "./MiniCover";
import { TrackCard } from "./TrackCard";
import { TrackCover } from "./TrackCover";

const ACOUSTIC = { bpm: 124, camelotKey: "8A", energy: 0.78, valence: 0.65 };

class FakeImage {
  static outcome: "load" | "error" = "load";
  static created: FakeImage[] = [];
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  private source = "";
  constructor() {
    FakeImage.created.push(this);
  }
  set src(value: string) {
    this.source = value;
    queueMicrotask(() => (FakeImage.outcome === "load" ? this.onload?.() : this.onerror?.()));
  }
  get src(): string {
    return this.source;
  }
}

function useFakeImages(outcome: "load" | "error") {
  FakeImage.outcome = outcome;
  FakeImage.created = [];
  vi.stubGlobal("Image", FakeImage);
}

describe("cover addresses", () => {
  it("builds the cover and the tiny ambient address from the track id", () => {
    expect(coverSrc("t_2001")).toBe("/covers/t_2001.webp");
    expect(tinySrc("t_2001")).toBe("/covers/tiny/t_2001.webp");
    expect(coverSrc("a b")).toBe("/covers/a%20b.webp");
  });
});

describe("loading a cover", () => {
  it("reports true once the file loads and remembers it", async () => {
    useFakeImages("load");
    expect(await loadCover("t_2001")).toBe(true);
    expect(await loadCover("t_2001")).toBe(true);
    expect(FakeImage.created).toHaveLength(1);
  });

  it("reports false when there is no file and does not ask again", async () => {
    useFakeImages("error");
    expect(await loadCover("t_9999")).toBe(false);
    expect(await loadCover("t_9999")).toBe(false);
    expect(FakeImage.created).toHaveLength(1);
  });

  it("shares one request between callers that ask at the same time", async () => {
    useFakeImages("load");
    await Promise.all([loadCover("t_2002"), loadCover("t_2002"), loadCover("t_2002")]);
    expect(FakeImage.created).toHaveLength(1);
  });
});

describe("TrackCover", () => {
  it("shows the generated art while there is no photo", () => {
    render(<TrackCover trackId="t_2001" acoustic={ACOUSTIC} />);
    const cover = screen.getByTestId("mini-cover");
    expect(cover).toHaveAttribute("data-photo", "false");
    expect(cover.querySelector("img")).toBeNull();
  });

  it("shows the photo once it is known to exist", () => {
    rememberCover("t_2001", true);
    render(<TrackCover trackId="t_2001" acoustic={ACOUSTIC} size={44} />);
    const cover = screen.getByTestId("mini-cover");
    expect(cover).toHaveAttribute("data-photo", "true");
    const img = cover.querySelector("img");
    expect(img).toHaveAttribute("src", "/covers/t_2001.webp");
    expect(img).toHaveAttribute("alt", "");
    expect(img).toHaveAttribute("width", "44");
  });

  it("falls back for a track with no file", () => {
    rememberCover("t_9999", false);
    render(<TrackCover trackId="t_9999" acoustic={ACOUSTIC} />);
    expect(screen.getByTestId("mini-cover")).toHaveAttribute("data-photo", "false");
  });

  it("swaps to the photo when it finishes loading", async () => {
    useFakeImages("load");
    render(<TrackCover trackId="t_2003" acoustic={ACOUSTIC} />);
    expect(screen.getByTestId("mini-cover")).toHaveAttribute("data-photo", "false");
    await waitFor(() => expect(screen.getByTestId("mini-cover")).toHaveAttribute("data-photo", "true"));
  });

  it("stays hidden from assistive technology, because the title is next to it", () => {
    rememberCover("t_2001", true);
    render(<TrackCover trackId="t_2001" acoustic={ACOUSTIC} />);
    expect(screen.getByTestId("mini-cover")).toHaveAttribute("aria-hidden", "true");
  });

  it("is used by MiniCover when given a track id, and is generated art without one", () => {
    rememberCover("t_2001", true);
    const { rerender } = render(<MiniCover acoustic={ACOUSTIC} trackId="t_2001" />);
    expect(screen.getByTestId("mini-cover")).toHaveAttribute("data-photo", "true");
    rerender(<MiniCover acoustic={ACOUSTIC} />);
    expect(screen.getByTestId("mini-cover")).toHaveAttribute("data-photo", "false");
  });
});

describe("track cards", () => {
  it("show the track's photo", () => {
    rememberCover("t_2001", true);
    render(
      <MemoryRouter>
        <ul>
          <TrackCard track={trackFixture("t_2001", "Night Drive", "Nova Circuit")} />
        </ul>
      </MemoryRouter>,
    );
    expect(screen.getByTestId("mini-cover")).toHaveAttribute("data-photo", "true");
  });
});

describe("the record on the now playing panel and the track page", () => {
  it("gets the photo as its label and keeps spinning", () => {
    rememberCover("t_2001", true);
    render(<CoverArt track={ACOUSTIC} trackId="t_2001" playing />);
    const art = screen.getByTestId("cover-art");
    expect(art).toHaveAttribute("data-photo", "true");
    expect(art).toHaveAttribute("data-playing", "true");
    const image = art.querySelector("image");
    expect(image).toHaveAttribute("href", "/covers/t_2001.webp");
    expect(art.querySelector(".cover-spin image")).not.toBeNull();
  });

  it("is plain generated art without a photo", () => {
    render(<CoverArt track={ACOUSTIC} trackId="t_9999" playing={false} />);
    const art = screen.getByTestId("cover-art");
    expect(art).toHaveAttribute("data-photo", "false");
    expect(art.querySelector("image")).toBeNull();
  });

  it("works without a track id", () => {
    render(<CoverArt track={ACOUSTIC} playing={false} />);
    expect(screen.getByTestId("cover-art")).toHaveAttribute("data-photo", "false");
  });
});

describe("the ambient glow behind the player", () => {
  it("uses the tiny file, hidden from assistive technology", () => {
    rememberCover("t_2001", true);
    render(<AmbientCover trackId="t_2001" />);
    const glow = screen.getByTestId("ambient-cover");
    expect(glow).toHaveAttribute("aria-hidden", "true");
    expect(glow.getAttribute("style")).toContain("/covers/tiny/t_2001.webp");
  });

  it("is absent without a photo or a track", () => {
    const { rerender } = render(<AmbientCover trackId="t_9999" />);
    expect(screen.queryByTestId("ambient-cover")).toBeNull();
    rerender(<AmbientCover trackId={undefined} />);
    expect(screen.queryByTestId("ambient-cover")).toBeNull();
  });

  it("changes with the track", async () => {
    rememberCover("t_2001", true);
    rememberCover("t_2002", true);
    const { rerender } = render(<AmbientCover trackId="t_2001" />);
    rerender(<AmbientCover trackId="t_2002" />);
    await act(async () => {});
    expect(screen.getByTestId("ambient-cover").getAttribute("style")).toContain("t_2002");
  });
});
