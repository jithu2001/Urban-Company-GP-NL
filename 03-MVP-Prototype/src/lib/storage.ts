import type { AppState } from '../types';
import { STATE_VERSION, seedState } from '../data/seed';

export const STATE_KEY = 'myhome.state.v1';

export function loadState(): AppState {
  try {
    const raw = localStorage.getItem(STATE_KEY);
    if (raw) {
      const s = JSON.parse(raw) as AppState;
      // Fields added after v1 shipped are defaulted, so existing demo data keeps working.
      if (s?.version === STATE_VERSION && Array.isArray(s.bookings) && s.customer) return { ...s, checklistPrefs: s.checklistPrefs ?? {} };
    }
  } catch {
    // Corrupt storage: fall through to a fresh seed rather than crash the demo.
  }
  return seedState();
}

export function saveState(state: AppState): void {
  try {
    localStorage.setItem(STATE_KEY, JSON.stringify(state));
  } catch {
    // Storage blocked (private mode): the demo still works for this tab.
  }
}
