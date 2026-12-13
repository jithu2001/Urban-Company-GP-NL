import type { ServiceChecklist } from '../types';
import { getCategory, getService } from '../data/catalogue';
import { asksForWork, matchText } from './matcher';

export const MAX_INSTRUCTIONS = 300;

export const emptyChecklist = (): ServiceChecklist => ({ priorities: [], preferences: [], instructions: '' });

export const isEmptyChecklist = (c?: ServiceChecklist) => !c || (!c.priorities.length && !c.preferences.length && !c.instructions.trim());

/** Keep only options the service actually offers, so stale saved preferences never show tasks it doesn't include. */
export function cleanChecklist(serviceId: string, c: ServiceChecklist): ServiceChecklist {
  const s = getService(serviceId);
  const prefs = getCategory(s.categoryId).preferences;
  return {
    priorities: c.priorities.filter((p) => s.includes.includes(p)),
    preferences: c.preferences.filter((p) => prefs.includes(p)),
    instructions: c.instructions.trim().slice(0, MAX_INSTRUCTIONS),
  };
}

export interface ScopeSuggestion {
  serviceId: string;
  /** The words from the instructions that need the other service. */
  issue: string;
}

/**
 * Instructions that ask for work outside the booked service: run them through the catalogue matcher and
 * return the other services they need. The caller suggests these; nothing is added automatically.
 */
export function scopeSuggestions(serviceId: string, instructions: string): ScopeSuggestion[] {
  if (instructions.trim().length < 3) return [];
  const covered = new Set([serviceId, ...(getService(serviceId).covers ?? [])]);
  return matchText(instructions).recommendations
    .filter((r) => !covered.has(r.serviceId) && r.issues.some(asksForWork))
    .map((r) => ({ serviceId: r.serviceId, issue: r.issues.join('; ') }));
}
