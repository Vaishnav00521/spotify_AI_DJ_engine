import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

import { describe, expect, it } from "vitest";


const SRC = join(__dirname, "..");

function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return sources(path);
    return /\.(ts|tsx)$/.test(name) && !/\.test\.tsx?$/.test(name) ? [path] : [];
  });
}

const files = sources(SRC).map((path) => ({ name: relative(SRC, path).replaceAll("\\", "/"), text: readFileSync(path, "utf8") }));

describe("frontend rules", () => {
  it("only the WebSocket client writes to the room store", () => {
    const writers = /\b(applyMessage|optimisticVote|rollbackVote|resetRoom|setConnection|setClockOffset|clearNotice|setMyEnergyVote|setMyLike|setMyClashVote|dismissBattleResult)\b/;
    const offenders = files
      .filter((f) => !["room/client.ts", "room/store.ts"].includes(f.name))
      .filter((f) => writers.test(f.text) || /useRoom\.setState/.test(f.text))
      .map((f) => f.name);
    expect(offenders).toEqual([]);
  });

  it("never sorts the queue on the client", () => {
    const offenders = files
      .filter((f) => /(queue|items)[^;\n]*\.(sort|toSorted)\(/.test(f.text) || /\.(sort|toSorted)\([^)]*voteCount/.test(f.text))
      .map((f) => f.name);
    expect(offenders).toEqual([]);
  });

  it("never uses dangerouslySetInnerHTML or any", () => {
    const offenders = files
      .filter((f) => /dangerouslySetInnerHTML/.test(f.text) || /:\s*any\b|<any>|as any\b/.test(f.text))
      .map((f) => f.name);
    expect(offenders).toEqual([]);
  });

  it("keeps the access token out of WebSocket URLs", () => {
    const client = files.find((f) => f.name === "room/client.ts")?.text ?? "";
    expect(client).not.toMatch(/[?&]token=/);
  });

  it("holds no secrets: only VITE_ variables are read", () => {
    const offenders = files.filter((f) => /import\.meta\.env\.(?!VITE_|DEV|PROD|MODE|BASE_URL)/.test(f.text)).map((f) => f.name);
    expect(offenders).toEqual([]);
  });
});
