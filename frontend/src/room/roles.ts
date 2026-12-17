import type { LoungeRole } from "../api/types";

const RANK: Record<LoungeRole, number> = { listener: 0, co_dj: 1, host: 2, admin: 3 };

export const atLeast = (role: LoungeRole, needed: LoungeRole): boolean => RANK[role] >= RANK[needed];

export const roleLabel = (role: LoungeRole): string => (role === "co_dj" ? "Co-DJ" : role === "admin" ? "Admin" : role === "host" ? "Host" : "Listener");
