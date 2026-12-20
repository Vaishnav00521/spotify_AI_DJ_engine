import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

import { getAccessToken, onSessionChange, refreshSession } from "../api/http";
import { RoomClient } from "./client";

const WS_URL: string = import.meta.env.VITE_WS_URL ?? "ws://localhost:8000";

const Context = createContext<RoomClient | null>(null);

export function RoomClientProvider({ loungeId, children }: { loungeId: string; children: ReactNode }) {
  const [client, setClient] = useState<RoomClient | null>(null);

  useEffect(() => {
    const created = new RoomClient({
      loungeId,
      wsUrl: WS_URL,
      getToken: getAccessToken,
      refreshToken: async () => (await refreshSession())?.accessToken ?? null,
      subscribeToken: (listener) => onSessionChange((session) => listener(session?.accessToken ?? null)),
    });
    let started = false;
    const timer = setTimeout(() => {
      started = true;
      created.start();
      setClient(created);
    }, 0);
    return () => {
      clearTimeout(timer);
      if (started) created.stop();
      setClient(null);
    };
  }, [loungeId]);

  return <Context.Provider value={client}>{children}</Context.Provider>;
}

export function useRoomActions(): RoomClient | null {
  return useContext(Context);
}
