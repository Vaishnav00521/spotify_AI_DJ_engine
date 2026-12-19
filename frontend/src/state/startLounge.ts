import { create } from "zustand";

interface StartLoungeState {
  isOpen: boolean;
  seedTrackId: string | null;
  open: (trackId?: string) => void;
  close: () => void;
}

export const useStartLounge = create<StartLoungeState>((set) => ({
  isOpen: false,
  seedTrackId: null,
  open: (trackId) => set({ isOpen: true, seedTrackId: trackId ?? null }),
  close: () => set({ isOpen: false, seedTrackId: null }),
}));
