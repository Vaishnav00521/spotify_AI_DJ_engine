import { beforeEach, describe, expect, it } from "vitest";

import { resolveLevel, useMotion } from "./level";

beforeEach(() => {
  useMotion.setState({ setting: "auto", osReduced: false, quality: 1 });
});

describe("resolveLevel", () => {
  it.each([
    ["auto", false, "full"],
    ["auto", true, "reduced"],
    ["full", true, "full"],
    ["reduced", false, "reduced"],
    ["off", false, "off"],
    ["off", true, "off"],
  ] as const)("setting %s with the device reduced=%s gives %s", (setting, os, expected) => {
    expect(resolveLevel(setting, os)).toBe(expected);
  });
});

describe("the motion store", () => {
  it("remembers a chosen setting and restores full quality", () => {
    useMotion.setState({ quality: 0.5 });
    useMotion.getState().setSetting("reduced");
    expect(window.localStorage.getItem("aidj.motion")).toBe("reduced");
    expect(useMotion.getState().setting).toBe("reduced");
    expect(useMotion.getState().quality).toBe(1);
  });

  it("still applies the choice when storage is blocked", () => {
    const original = Storage.prototype.setItem;
    Storage.prototype.setItem = () => {
      throw new DOMException("blocked", "SecurityError");
    };
    try {
      useMotion.getState().setSetting("off");
      expect(useMotion.getState().setting).toBe("off");
    } finally {
      Storage.prototype.setItem = original;
    }
  });

  it("steps quality down from full to half to none and stays there", () => {
    const { stepDown } = useMotion.getState();
    stepDown();
    expect(useMotion.getState().quality).toBe(0.5);
    stepDown();
    expect(useMotion.getState().quality).toBe(0);
    stepDown();
    expect(useMotion.getState().quality).toBe(0);
  });
});
