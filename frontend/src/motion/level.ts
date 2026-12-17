import { create } from "zustand";

export type MotionSetting = "auto" | "full" | "reduced" | "off";
export type MotionLevel = "full" | "reduced" | "off";
export type Quality = 1 | 0.5 | 0;

const STORAGE_KEY = "aidj.motion";
const SETTINGS: readonly MotionSetting[] = ["auto", "full", "reduced", "off"];

function readStored(): MotionSetting {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY);
    return SETTINGS.includes(value as MotionSetting) ? (value as MotionSetting) : "auto";
  } catch {
    return "auto";
  }
}

function osPrefersReduced(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function remember(setting: MotionSetting): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, setting);
  } catch {
    return;
  }
}

interface MotionState {
  setting: MotionSetting;
  osReduced: boolean;
  quality: Quality;
  setSetting: (setting: MotionSetting) => void;
  setOsReduced: (value: boolean) => void;
  stepDown: () => void;
}

export const useMotion = create<MotionState>((set) => ({
  setting: readStored(),
  osReduced: osPrefersReduced(),
  quality: 1,
  setSetting: (setting) => {
    remember(setting);
    set({ setting, quality: 1 });
  },
  setOsReduced: (osReduced) => set({ osReduced }),
  stepDown: () => set((s) => ({ quality: s.quality === 1 ? 0.5 : 0 })),
}));

export function resolveLevel(setting: MotionSetting, osReduced: boolean): MotionLevel {
  if (setting === "auto") return osReduced ? "reduced" : "full";
  return setting;
}

export function useMotionLevel(): MotionLevel {
  return useMotion((s) => resolveLevel(s.setting, s.osReduced));
}

export function useQuality(): Quality {
  return useMotion((s) => s.quality);
}
