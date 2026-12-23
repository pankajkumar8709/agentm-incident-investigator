import { create } from 'zustand';

const KEY = 'agentm.reducedMotion';

function initialReduced(): boolean {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved !== null) return saved === '1';
  } catch {
    /* storage unavailable */
  }
  return typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
}

interface UiStore {
  /** true = 2D fallback, no WebGL, minimal animation */
  reducedMotion: boolean;
  setReducedMotion: (v: boolean) => void;
  /** Mock stream playback speed */
  speed: number;
  setSpeed: (v: number) => void;
  /** Most recent incident the user opened, so nav links can deep-link */
  currentIncident: string | null;
  setCurrentIncident: (id: string | null) => void;
}

export const useUi = create<UiStore>((set) => ({
  reducedMotion: initialReduced(),
  setReducedMotion: (v) => {
    try {
      localStorage.setItem(KEY, v ? '1' : '0');
    } catch {
      /* ignore */
    }
    set({ reducedMotion: v });
  },
  speed: 1,
  setSpeed: (speed) => set({ speed }),
  currentIncident: null,
  setCurrentIncident: (currentIncident) => set({ currentIncident }),
}));
