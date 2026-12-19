import { afterEach, describe, expect, it, vi } from "vitest";

import { COVER_EDGE, MAX_COVER_BYTES, prepareCover } from "./prepareCover";

interface Drawn {
  args: number[];
}

function stubBrowser(options: { width: number; height: number; type?: string; size?: number; context?: boolean; fail?: boolean }) {
  const drawn: Drawn = { args: [] };
  const closed = vi.fn();
  const sizes: number[] = [];
  vi.stubGlobal("createImageBitmap", async () => {
    if (options.fail) throw new Error("cannot decode");
    return { width: options.width, height: options.height, close: closed };
  });
  vi.stubGlobal(
    "OffscreenCanvas",
    class {
      constructor(width: number, height: number) {
        sizes.push(width, height);
      }
      getContext() {
        return options.context === false ? null : { drawImage: (...args: number[]) => (drawn.args = args.slice(1)) };
      }
      async convertToBlob() {
        return new Blob([new Uint8Array(options.size ?? 1000)], { type: options.type ?? "image/webp" });
      }
    },
  );
  return { drawn, closed, sizes };
}

const photo = (size = 200_000, type = "image/jpeg") => new File([new Uint8Array(size)], "holiday.jpg", { type });

afterEach(() => vi.unstubAllGlobals());

describe("preparing a cover", () => {
  it("returns the file untouched where the browser cannot resize", async () => {
    vi.stubGlobal("createImageBitmap", undefined);
    const file = photo();
    expect(await prepareCover(file)).toBe(file);
  });

  it("crops to the centre square and shrinks to at most 800 px", async () => {
    const { drawn, sizes, closed } = stubBrowser({ width: 4000, height: 3000 });
    const out = await prepareCover(photo());
    expect(sizes).toEqual([COVER_EDGE, COVER_EDGE]);
    expect(drawn.args).toEqual([500, 0, 3000, 3000, 0, 0, COVER_EDGE, COVER_EDGE]);
    expect(out.type).toBe("image/webp");
    expect(out.name).toBe("cover.webp");
    expect(closed).toHaveBeenCalled();
  });

  it("never enlarges a small image", async () => {
    const { sizes } = stubBrowser({ width: 300, height: 500 });
    await prepareCover(photo());
    expect(sizes).toEqual([300, 300]);
  });

  it("keeps the original when the result would be bigger", async () => {
    stubBrowser({ width: 600, height: 600, size: 90_000 });
    const file = photo(20_000);
    expect(await prepareCover(file)).toBe(file);
  });

  it("uses the result when the original is over the limit, even if the result is bigger than nothing", async () => {
    stubBrowser({ width: 6000, height: 6000, size: 150_000 });
    const out = await prepareCover(photo(MAX_COVER_BYTES + 10));
    expect(out.type).toBe("image/webp");
    expect(out.size).toBe(150_000);
  });

  it("returns the original when the browser cannot decode the file", async () => {
    stubBrowser({ width: 10, height: 10, fail: true });
    const file = photo();
    expect(await prepareCover(file)).toBe(file);
  });

  it("returns the original when there is no drawing context", async () => {
    const { closed } = stubBrowser({ width: 800, height: 800, context: false });
    const file = photo();
    expect(await prepareCover(file)).toBe(file);
    expect(closed).toHaveBeenCalled();
  });

  it("returns the original when the browser cannot write WebP", async () => {
    stubBrowser({ width: 800, height: 800, type: "image/png" });
    const file = photo();
    expect(await prepareCover(file)).toBe(file);
  });
});
