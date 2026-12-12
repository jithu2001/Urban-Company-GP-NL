import type { Booking, CartItem, Professional } from '../types';
import { professionals } from '../data/seed';
import { addDays, daysBetween, today } from './date';

export const SLOT_TIMES = ['09:00', '10:30', '12:00', '14:00', '15:30', '17:00', '18:30'];
/** Bookable window: tomorrow up to this many days ahead. */
export const HORIZON_DAYS = 14;
/** A preferred professional with no slot inside this many days counts as "unavailable". */
export const UNAVAILABLE_WITHIN_DAYS = 7;

// Small deterministic hash so simulated availability is stable across refreshes and testable.
function hash(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return h >>> 0;
}

export function bookableDates(from = today()): string[] {
  return Array.from({ length: HORIZON_DAYS }, (_, i) => addDays(from, i + 1));
}

/** Simulated roster: which slots a professional works on a date, before customer bookings. */
function rosterSlots(pro: Professional, date: string, from: string): string[] {
  const offset = daysBetween(from, date);
  if (offset < 1 || offset > HORIZON_DAYS) return [];
  if (pro.unavailableForDays && offset <= pro.unavailableForDays) return [];
  if (hash(`${pro.id}|off|${date}`) % 7 === 0) return []; // weekly-ish day off
  return SLOT_TIMES.filter((t) => hash(`${pro.id}|${date}|${t}`) % 5 > 1);
}

export interface Taken {
  proId?: string;
  date?: string;
  time?: string;
}

/** Slots that are actually bookable: on the roster and not already taken. */
export function availableSlots(pro: Professional, date: string, taken: Taken[] = [], from = today()): string[] {
  const busy = new Set(taken.filter((b) => b.proId === pro.id && b.date === date).map((b) => b.time));
  return rosterSlots(pro, date, from).filter((t) => !busy.has(t));
}

export function isSlotAvailable(pro: Professional, date: string, time: string, taken: Taken[] = [], from = today()): boolean {
  return availableSlots(pro, date, taken, from).includes(time);
}

export function nextAvailable(pro: Professional, taken: Taken[] = [], from = today()): { date: string; time: string } | null {
  for (const date of bookableDates(from)) {
    const [time] = availableSlots(pro, date, taken, from);
    if (time) return { date, time };
  }
  return null;
}

export function isUnavailableSoon(pro: Professional, taken: Taken[] = [], from = today()): boolean {
  const next = nextAvailable(pro, taken, from);
  if (!next) return true;
  return daysBetween(from, next.date) > UNAVAILABLE_WITHIN_DAYS;
}

/** Customer's upcoming bookings that occupy a professional's time. */
export const takenBy = (bookings: Booking[]): Booking[] => bookings.filter((b) => b.status === 'upcoming');

/** Professionals who can perform this service in the customer's city (all demo pros are in Bengaluru). */
export const eligiblePros = (serviceId: string): Professional[] => professionals.filter((p) => p.serviceIds.includes(serviceId));

/** Pros the customer has completed a booking with. */
export function previousProIds(bookings: Booking[]): Set<string> {
  return new Set(bookings.filter((b) => b.status === 'completed').map((b) => b.proId));
}

/** Previously booked pros who are eligible for this service, best first. */
export function previousProsFor(serviceId: string, bookings: Booking[]): Professional[] {
  const prev = previousProIds(bookings);
  return eligiblePros(serviceId).filter((p) => prev.has(p.id));
}

/** Validate every cart item's slot against the roster, existing bookings and the other cart items. */
export function validateCart(items: CartItem[], bookings: Booking[], from = today()): { ok: true } | { ok: false; key: string; message: string } {
  const taken: Taken[] = takenBy(bookings);
  for (const item of items) {
    if (!item.proId || !item.date || !item.time) return { ok: false, key: item.key, message: 'Choose a professional and time slot.' };
    const pro = professionals.find((p) => p.id === item.proId);
    if (!pro || !pro.serviceIds.includes(item.serviceId)) return { ok: false, key: item.key, message: 'This professional does not offer this service.' };
    if (!isSlotAvailable(pro, item.date, item.time, taken, from)) return { ok: false, key: item.key, message: 'That slot is no longer available. Please pick another.' };
    taken.push(item);
  }
  return { ok: true };
}
