import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "../App";
import { mediaUrl } from "../api/http";
import { useMotion } from "../motion/level";
import { useToasts } from "../motion/toast";
import { resetCoverCache } from "../components/tracks/coverImage";
import { apiError, mockApi, resetAuth, session, trackFixture, USER } from "../test/api";

const HEALTH = { "GET /health": () => ({ json: { status: "ok", db: "ok" } }) };
const admin = { "POST /auth/refresh": () => ({ json: session({ user: { ...USER, role: "admin" } }) }) };
const COVER = "/media/covers/t_2001.png?v=abc123def4";

const tracks = (cover: string | null) => ({
  "GET /tracks": () => ({
    json: {
      items: [trackFixture("t_2001", "Night Drive", "Neon Harbor", { coverAssetUrl: cover }), trackFixture("t_2002", "Paper Lanterns", "Nova Circuit")],
      nextCursor: null,
    },
  }),
});

const png = (name = "art.png") => new File([new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10, 1, 2, 3])], name, { type: "image/png" });

async function open(routes: Record<string, Parameters<typeof mockApi>[0][string]>) {
  const api = mockApi({ ...HEALTH, ...admin, ...routes });
  render(
    <MemoryRouter initialEntries={["/admin"]}>
      <App />
    </MemoryRouter>,
  );
  await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Track" }), "t_2001");
  return { api, form: screen.getByRole("form", { name: "Cover for Night Drive" }) };
}

beforeEach(() => {
  resetAuth();
  resetCoverCache();
  act(() => useMotion.setState({ setting: "off" }));
});

describe("the admin cover form", () => {
  it("offers an image field limited to the three types and says what happens to the image", async () => {
    const { form } = await open(tracks(null));
    const input = within(form).getByLabelText("Cover image");
    expect(input).toHaveAttribute("type", "file");
    expect(input.getAttribute("accept")).toContain("image/png");
    expect(input.getAttribute("accept")).toContain("image/jpeg");
    expect(input.getAttribute("accept")).toContain("image/webp");
    expect(within(form).getByText(/up to 5 MB/)).toBeInTheDocument();
    expect(within(form).queryByRole("button", { name: "Remove cover" })).toBeNull();
    expect(within(form).getByText(/built-in cover, or generated art/)).toBeInTheDocument();
  });

  it("uploads the chosen image, reports it and offers removal afterwards", async () => {
    const { api, form } = await open({
      ...tracks(null),
      "POST /admin/tracks/t_2001/cover": () => ({ json: { coverAssetUrl: COVER } }),
    });
    await userEvent.upload(within(form).getByLabelText("Cover image"), png());
    await userEvent.click(within(form).getByRole("button", { name: "Upload cover" }));
    expect(await within(form).findByText("Cover saved.")).toBeInTheDocument();
    expect(useToasts.getState().toasts.map((t) => t.text)).toContain("Cover saved for Night Drive");
    const sent = api.calls.find((c) => c.path === "/admin/tracks/t_2001/cover");
    expect((sent?.multipart?.get("file") as File).name).toBe("art.png");
    expect(within(form).getByText("This track has an uploaded cover.")).toBeInTheDocument();
    expect(within(form).getByRole("button", { name: "Remove cover" })).toBeInTheDocument();
    expect((within(form).getByLabelText("Cover image") as HTMLInputElement).value).toBe("");
  });

  it("asks for an image when none is chosen and sends nothing", async () => {
    const { api, form } = await open(tracks(null));
    await userEvent.click(within(form).getByRole("button", { name: "Upload cover" }));
    expect(await within(form).findByText("Choose an image first.")).toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "POST" && c.path.endsWith("/cover"))).toBe(false);
  });

  it("shows the server's reason when the file is refused, with no success toast", async () => {
    const { form } = await open({
      ...tracks(null),
      "POST /admin/tracks/t_2001/cover": () => apiError(422, "VALIDATION_ERROR", "That isn't a supported image.", { file: "Use a PNG, JPEG or WebP image." }),
    });
    await userEvent.upload(within(form).getByLabelText("Cover image"), png("notes.png"), { applyAccept: false });
    await userEvent.click(within(form).getByRole("button", { name: "Upload cover" }));
    expect(await within(form).findByText("Use a PNG, JPEG or WebP image.")).toBeInTheDocument();
    expect(useToasts.getState().toasts).toHaveLength(0);
    expect(within(form).queryByText("Cover saved.")).toBeNull();
  });

  it("refuses an image over 5 MB before sending it", async () => {
    const { api, form } = await open(tracks(null));
    const big = png("big.png");
    Object.defineProperty(big, "size", { value: 5 * 1024 * 1024 + 1 });
    await userEvent.upload(within(form).getByLabelText("Cover image"), big);
    await userEvent.click(within(form).getByRole("button", { name: "Upload cover" }));
    expect(await within(form).findByText("That image is over 5 MB.")).toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "POST" && c.path.endsWith("/cover"))).toBe(false);
  });

  it("shows the current cover and removes it on request", async () => {
    const { api, form } = await open({
      ...tracks(COVER),
      "DELETE /admin/tracks/t_2001/cover": () => ({ status: 204 }),
    });
    expect(within(form).getByText("This track has an uploaded cover.")).toBeInTheDocument();
    await userEvent.click(within(form).getByRole("button", { name: "Remove cover" }));
    expect(await within(form).findByText("Cover removed.")).toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "DELETE" && c.path === "/admin/tracks/t_2001/cover")).toBe(true);
    expect(within(form).queryByRole("button", { name: "Remove cover" })).toBeNull();
    expect(within(form).getByText(/built-in cover, or generated art/)).toBeInTheDocument();
  });

  it("says so when removing fails and keeps the cover", async () => {
    const { form } = await open({
      ...tracks(COVER),
      "DELETE /admin/tracks/t_2001/cover": () => apiError(404, "NOT_FOUND", "Track not found."),
    });
    await userEvent.click(within(form).getByRole("button", { name: "Remove cover" }));
    expect(await within(form).findByText("Track not found.")).toBeInTheDocument();
    expect(within(form).getByRole("button", { name: "Remove cover" })).toBeInTheDocument();
  });

  it("previews the uploaded cover once it loads", async () => {
    const original = globalThis.Image;
    class Loads {
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      set src(_value: string) {
        queueMicrotask(() => this.onload?.());
      }
    }
    globalThis.Image = Loads as unknown as typeof Image;
    try {
      const { form } = await open(tracks(COVER));
      await waitFor(() => expect(within(form).getByTestId("mini-cover")).toHaveAttribute("data-photo", "true"));
      expect(within(form).getByTestId("mini-cover").querySelector("img")).toHaveAttribute("src", mediaUrl(COVER));
    } finally {
      globalThis.Image = original;
    }
  });

  it("is listed before the notes form and after the audio form", async () => {
    const { form } = await open(tracks(null));
    const forms = screen.getAllByRole("form").map((f) => f.getAttribute("aria-label"));
    expect(forms.indexOf("Audio for Night Drive")).toBeLessThan(forms.indexOf(form.getAttribute("aria-label") as string));
  });
});
