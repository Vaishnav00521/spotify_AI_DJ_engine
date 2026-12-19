import { create } from "zustand";

import { fetchLikes, likeTrack, unlikeTrack } from "../api/endpoints";
import { showToast } from "../motion/toast";
import { useAuth } from "./auth";

type Status = "idle" | "loading" | "ready" | "error";

interface LikesState {
  liked: Record<string, true>;
  status: Status;
  load: (force?: boolean) => Promise<void>;
  toggle: (trackId: string, title: string) => Promise<void>;
  reset: () => void;
}

const empty = { liked: {}, status: "idle" as Status };

export const useLikes = create<LikesState>((set, get) => ({
  ...empty,

  load: async (force = false) => {
    const { status } = get();
    if (!force && (status === "loading" || status === "ready")) return;
    set({ status: "loading" });
    try {
      const page = await fetchLikes();
      set({ liked: Object.fromEntries(page.items.map((t) => [t.trackId, true as const])), status: "ready" });
    } catch {
      set({ status: "error" });
    }
  },

  toggle: async (trackId, title) => {
    const before = get().liked;
    const wasLiked = before[trackId] === true;
    const next = { ...before };
    if (wasLiked) delete next[trackId];
    else next[trackId] = true;
    set({ liked: next });
    try {
      await (wasLiked ? unlikeTrack(trackId) : likeTrack(trackId));
      showToast(wasLiked ? `Removed ${title} from your likes` : `Liked ${title}`, "success");
    } catch {
      set({ liked: before });
      showToast(`Couldn't update your likes for ${title}. Try again.`, "problem");
    }
  },

  reset: () => set({ ...empty }),
}));

useAuth.subscribe((state, previous) => {
  if (state.status !== previous.status && state.status !== "authenticated") useLikes.getState().reset();
});
