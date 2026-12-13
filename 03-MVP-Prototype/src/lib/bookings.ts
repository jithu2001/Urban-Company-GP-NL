import type { AppState, Booking, Cart } from '../types';
import { clampQuantity, getService, linePrice } from '../data/catalogue';
import { cleanChecklist, isEmptyChecklist } from './checklist';
import { getPro } from '../data/seed';
import { isSlotAvailable, takenBy, validateCart } from './availability';
import { daysBetween, today } from './date';
import { track, uid } from './analytics';

export class BookingError extends Error {}

function newRef(existing: Booking[]): string {
  const refs = new Set(existing.map((b) => b.ref));
  let ref: string;
  do ref = `UC-DEMO-${Math.floor(1000 + Math.random() * 9000)}`;
  while (refs.has(ref));
  return ref;
}

/** Categories the customer had completed or upcoming bookings in before this booking. */
const knownCategories = (bookings: Booking[]) =>
  new Set(bookings.filter((b) => b.status !== 'cancelled').map((b) => getService(b.serviceId).categoryId));

/** Turn a validated cart into individual booking records. Throws BookingError if any slot is invalid. */
export function confirmCart(state: AppState, cart: Cart, now = new Date()): { state: AppState; created: Booking[] } {
  const check = validateCart(cart.items, state.bookings, today());
  if (!check.ok) throw new BookingError(check.message);
  if (cart.items.length === 0) throw new BookingError('Your cart is empty.');

  const known = knownCategories(state.bookings);
  const prev = new Set(state.bookings.filter((b) => b.status === 'completed').map((b) => b.proId));
  const created: Booking[] = [];
  const checklistPrefs = { ...state.checklistPrefs };
  for (const item of cart.items) {
    const service = getService(item.serviceId);
    const quantity = clampQuantity(service.id, item.quantity ?? 1);
    const checklist = item.checklist ? cleanChecklist(service.id, item.checklist) : undefined;
    const hasChecklist = !isEmptyChecklist(checklist);
    if (hasChecklist && item.rememberChecklist !== false) checklistPrefs[service.id] = checklist!;
    const booking: Booking = {
      id: uid('bk'),
      ref: newRef([...state.bookings, ...created]),
      serviceId: item.serviceId,
      proId: item.proId!,
      date: item.date!,
      time: item.time!,
      status: 'upcoming',
      price: linePrice(service.id, quantity),
      quantity,
      ...(hasChecklist ? { checklist } : {}),
      details: item.details.trim(),
      createdAt: now.toISOString(),
      source: cart.source,
      kind: 'standard',
      flowId: cart.flowId,
    };
    created.push(booking);
    const withPreviousPro = prev.has(booking.proId);
    track('booking_confirmed', {
      flowId: cart.flowId,
      bookingId: booking.id,
      props: {
        source: cart.source,
        serviceId: service.id,
        categoryId: service.categoryId,
        newCategory: !known.has(service.categoryId),
        withPreviousPro,
        price: booking.price,
        quantity,
        hasChecklist,
        checklistPrefilled: !!item.checklistPrefilled,
      },
    });
    if (cart.source === 'rebook') {
      track('rebooking_completed', {
        flowId: cart.flowId,
        bookingId: booking.id,
        props: { withPreviousPro, withPreferredPro: booking.proId === item.preferredProId, durationMs: now.getTime() - new Date(cart.startedAt).getTime() },
      });
    }
  }
  return { state: { ...state, bookings: [...created, ...state.bookings], cart: null, checklistPrefs }, created };
}

function update(state: AppState, id: string, fn: (b: Booking) => Booking): AppState {
  const b = state.bookings.find((x) => x.id === id);
  if (!b) throw new BookingError('Booking not found.');
  return { ...state, bookings: state.bookings.map((x) => (x.id === id ? fn(x) : x)) };
}

export function cancelBooking(state: AppState, id: string, reason: string, now = new Date()): AppState {
  const b = state.bookings.find((x) => x.id === id);
  if (b?.status !== 'upcoming') throw new BookingError('Only upcoming bookings can be cancelled.');
  track('booking_cancelled', { flowId: b.flowId, bookingId: id, props: { source: b.source, serviceId: b.serviceId, reason } });
  return update(state, id, (x) => ({ ...x, status: 'cancelled', cancelledAt: now.toISOString() }));
}

export function rescheduleBooking(state: AppState, id: string, date: string, time: string): AppState {
  const b = state.bookings.find((x) => x.id === id);
  if (b?.status !== 'upcoming') throw new BookingError('Only upcoming bookings can be rescheduled.');
  const others = takenBy(state.bookings).filter((x) => x.id !== id);
  if (!isSlotAvailable(getPro(b.proId), date, time, others)) throw new BookingError('That slot is not available.');
  return update(state, id, (x) => ({ ...x, date, time }));
}

/** Demo-only: a confirmed booking is not a completed service until this is triggered. */
export function completeBookingSimulated(state: AppState, id: string, now = new Date()): AppState {
  const b = state.bookings.find((x) => x.id === id);
  if (b?.status !== 'upcoming') throw new BookingError('Only upcoming bookings can be completed.');
  track('service_completed_simulated', { flowId: b.flowId, bookingId: id, props: { source: b.source, serviceId: b.serviceId } });
  return update(state, id, (x) => ({ ...x, status: 'completed', completedAt: now.toISOString() }));
}

/** Qualifying booking rule for the 90-day repeat metric: standard, not cancelled; InstaHelp and redos never qualify. */
export const isQualifying = (b: Booking) => b.kind === 'standard' && b.status !== 'cancelled';

/**
 * Demo illustration of the business metric for the single demo customer: anchor = most recent qualifying
 * completed seed booking; repeat = a later qualifying booking, created within 90 days of the anchor, whose
 * service has been completed. Upcoming bookings are reported separately as pending: confirmation is not completion.
 */
export function repeatWindow(bookings: Booking[], now = today()) {
  const completed = bookings
    .filter((b) => b.status === 'completed' && isQualifying(b) && b.source === 'seed')
    .sort((a, b) => b.date.localeCompare(a.date));
  const anchor = completed[0];
  if (!anchor) return null;
  const inWindow = bookings.filter(
    (b) => b.id !== anchor.id && isQualifying(b) && b.source !== 'seed' && daysBetween(anchor.date, b.createdAt.slice(0, 10)) <= 90,
  );
  return {
    anchor,
    repeats: inWindow.filter((b) => b.status === 'completed'),
    pending: inWindow.filter((b) => b.status === 'upcoming'),
    daysSinceAnchor: daysBetween(anchor.date, now),
  };
}
