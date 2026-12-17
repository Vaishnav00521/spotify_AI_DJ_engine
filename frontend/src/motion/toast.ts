import { create } from "zustand";

export type ToastTone = "info" | "success" | "problem";

export interface ToastItem {
  id: number;
  text: string;
  tone: ToastTone;
}

interface ToastState {
  toasts: ToastItem[];
  show: (text: string, tone?: ToastTone) => number;
  dismiss: (id: number) => void;
  dismissNewest: () => void;
}

let nextId = 1;
const MAX_VISIBLE = 4;

export const useToasts = create<ToastState>((set) => ({
  toasts: [],
  show: (text, tone = "info") => {
    const id = nextId++;
    set((s) => ({ toasts: [...s.toasts, { id, text, tone }].slice(-MAX_VISIBLE) }));
    return id;
  },
  dismiss: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
  dismissNewest: () => set((s) => ({ toasts: s.toasts.slice(0, -1) })),
}));

export function showToast(text: string, tone: ToastTone = "info"): number {
  return useToasts.getState().show(text, tone);
}
