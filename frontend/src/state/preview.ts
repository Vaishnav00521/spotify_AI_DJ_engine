import { create } from "zustand";

export interface PreviewTrack {
  trackId: string;
  title: string;
  audioAssetUrl: string;
}

interface PreviewState {
  current: PreviewTrack | null;
  play: (track: PreviewTrack) => void;
  stop: () => void;
  toggle: (track: PreviewTrack) => void;
}

export const usePreview = create<PreviewState>((set, get) => ({
  current: null,
  play: (track) => set({ current: track }),
  stop: () => set({ current: null }),
  toggle: (track) => {
    if (get().current?.trackId === track.trackId) set({ current: null });
    else set({ current: track });
  },
}));
