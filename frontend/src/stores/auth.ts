import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { TokenResponse, User } from "@/types";

interface AuthState {
  user: User | null;
  accessToken: string | null;
  refreshToken: string | null;
  setSession: (tokens: TokenResponse) => void;
  setUser: (user: User) => void;
  clear: () => void;
}

export const useAuth = create<AuthState>()(
  persist(
    (set) => ({
      user: null,
      accessToken: null,
      refreshToken: null,
      setSession: (t) => set({ user: t.user, accessToken: t.access_token, refreshToken: t.refresh_token }),
      setUser: (user) => set({ user }),
      clear: () => set({ user: null, accessToken: null, refreshToken: null }),
    }),
    { name: "estateiq-auth" },
  ),
);
