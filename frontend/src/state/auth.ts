import { create } from "zustand";

import * as api from "../api/endpoints";
import { onSessionChange, refreshSession } from "../api/http";
import type { User } from "../api/types";

export type AuthStatus = "unknown" | "authenticated" | "anonymous";

interface AuthState {
  status: AuthStatus;
  user: User | null;
  bootstrap: () => Promise<void>;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string, displayName: string) => Promise<void>;
  signOut: () => Promise<void>;
}

export const useAuth = create<AuthState>((set) => ({
  status: "unknown",
  user: null,

  bootstrap: async () => {
    const session = await refreshSession();
    set(
      session
        ? { status: "authenticated", user: session.user }
        : { status: "anonymous", user: null },
    );
  },

  signIn: async (email, password) => {
    const session = await api.login(email, password);
    set({ status: "authenticated", user: session.user });
  },

  signUp: async (email, password, displayName) => {
    const session = await api.register(email, password, displayName);
    set({ status: "authenticated", user: session.user });
  },

  signOut: async () => {
    try {
      await api.logout();
    } finally {
      set({ status: "anonymous", user: null });
    }
  },
}));

onSessionChange((session) => {
  const { status } = useAuth.getState();
  if (session) useAuth.setState({ status: "authenticated", user: session.user });
  else if (status === "authenticated") useAuth.setState({ status: "anonymous", user: null });
});
