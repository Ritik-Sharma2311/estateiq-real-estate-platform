import { create } from "zustand";

/** True while the (free-tier) backend is waking up: requests are failing with 502/503/504 or no answer yet. */
export const useServerStatus = create<{ waking: boolean; set: (waking: boolean) => void }>((set) => ({
  waking: false,
  set: (waking) => set((s) => (s.waking === waking ? s : { waking })),
}));
