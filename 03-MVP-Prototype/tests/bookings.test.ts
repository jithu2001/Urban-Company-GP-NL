import { cancelBooking, completeBookingSimulated, confirmCart, isQualifying, rescheduleBooking, BookingError } from '../src/lib/bookings';
import { nextAvailable, availableSlots } from '../src/lib/availability';
import { getPro, seedState } from '../src/data/seed';
import { loadState, saveState } from '../src/lib/storage';
import { readEvents } from '../src/lib/analytics';
import type { AppState, Cart } from '../src/types';

function cartFor(proId: string, serviceId: string, source: Cart['source'] = 'rebook'): Cart {
  const slot = nextAvailable(getPro(proId))!;
  return { flowId: 'flow_t', source, startedAt: new Date(Date.now() - 30_000).toISOString(), items: [{ key: 'k1', serviceId, proId, preferredProId: proId, details: 'notes', ...slot }] };
}

describe('booking creation and persistence', () => {
  it('creates an upcoming booking and persists it across reloads', () => {
    const state = seedState();
    const { state: next, created } = confirmCart(state, cartFor('pro-sunita', 'bathroom-deep-clean'));
    expect(created).toHaveLength(1);
    expect(created[0]).toMatchObject({ status: 'upcoming', serviceId: 'bathroom-deep-clean', price: 549, source: 'rebook', kind: 'standard' });
    expect(next.cart).toBeNull();
    saveState(next);
    expect(loadState().bookings.find((b) => b.id === created[0]!.id)).toBeTruthy();
  });

  it('creates one record per service for multi-service carts', () => {
    const s = seedState();
    const a = nextAvailable(getPro('pro-arjun'))!;
    const b = nextAvailable(getPro('pro-suresh'))!;
    const cart: Cart = { flowId: 'flow_ai', source: 'ai', startedAt: new Date().toISOString(), items: [
      { key: '1', serviceId: 'tap-leak-repair', proId: 'pro-arjun', details: '', ...a },
      { key: '2', serviceId: 'switch-socket-repair', proId: 'pro-suresh', details: '', ...b },
    ] };
    const { created } = confirmCart(s, cart);
    expect(created.map((x) => x.serviceId)).toEqual(['tap-leak-repair', 'switch-socket-repair']);
    expect(new Set(created.map((x) => x.ref)).size).toBe(2);
    const confirmed = readEvents().filter((e) => e.name === 'booking_confirmed');
    expect(confirmed).toHaveLength(2);
    expect(confirmed.every((e) => e.props.newCategory === true)).toBe(true);
  });

  it('refuses to confirm an unavailable slot', () => {
    const cart = cartFor('pro-sunita', 'bathroom-deep-clean');
    cart.items[0]!.time = '03:00';
    expect(() => confirmCart(seedState(), cart)).toThrow(BookingError);
  });

  it('refuses a slot already taken by an existing booking (double submit)', () => {
    const cart = cartFor('pro-sunita', 'bathroom-deep-clean');
    const once = confirmCart(seedState(), cart).state;
    expect(() => confirmCart(once, cart)).toThrow(/no longer available/);
  });

  it('falls back to seed data when storage is corrupt', () => {
    localStorage.setItem('myhome.state.v1', '{oops');
    expect(loadState().customer.name).toBe('Ananya Sharma');
  });
});

describe('cancellation, rescheduling and completion', () => {
  let state: AppState;
  let id: string;
  beforeEach(() => {
    const r = confirmCart(seedState(), cartFor('pro-sunita', 'bathroom-deep-clean'));
    state = r.state;
    id = r.created[0]!.id;
  });

  it('cancels upcoming bookings only, and cancelled bookings never qualify', () => {
    const next = cancelBooking(state, id, 'Plans changed');
    const b = next.bookings.find((x) => x.id === id)!;
    expect(b.status).toBe('cancelled');
    expect(isQualifying(b)).toBe(false);
    expect(() => cancelBooking(next, id, 'again')).toThrow(BookingError);
    expect(readEvents().some((e) => e.name === 'booking_cancelled' && e.bookingId === id)).toBe(true);
  });

  it('reschedules to an available slot and rejects unavailable ones', () => {
    const b = state.bookings.find((x) => x.id === id)!;
    const pro = getPro(b.proId);
    const other = availableSlots(pro, b.date).find((t) => t !== b.time);
    if (other) {
      const next = rescheduleBooking(state, id, b.date, other);
      expect(next.bookings.find((x) => x.id === id)!.time).toBe(other);
    }
    expect(() => rescheduleBooking(state, id, b.date, '03:00')).toThrow(/not available/);
  });

  it('only marks a service complete through the explicit demo action', () => {
    expect(state.bookings.find((x) => x.id === id)!.status).toBe('upcoming');
    const next = completeBookingSimulated(state, id);
    expect(next.bookings.find((x) => x.id === id)!.status).toBe('completed');
    expect(readEvents().filter((e) => e.name === 'service_completed_simulated')).toHaveLength(1);
  });

  it('InstaHelp and redo bookings never qualify', () => {
    const b = state.bookings[0]!;
    expect(isQualifying({ ...b, kind: 'instahelp' })).toBe(false);
    expect(isQualifying({ ...b, kind: 'redo' })).toBe(false);
  });
});

describe('90-day repeat window', () => {
  it('counts a repeat only once the service is completed', async () => {
    const { repeatWindow } = await import('../src/lib/bookings');
    const r = confirmCart(seedState(), cartFor('pro-sunita', 'bathroom-deep-clean'));
    const id = r.created[0]!.id;
    expect(repeatWindow(r.state.bookings)).toMatchObject({ repeats: [], pending: [expect.objectContaining({ id })] });
    const done = completeBookingSimulated(r.state, id);
    expect(repeatWindow(done.bookings)!.repeats.map((b) => b.id)).toEqual([id]);
    const cancelled = cancelBooking(r.state, id, 'x');
    expect(repeatWindow(cancelled.bookings)).toMatchObject({ repeats: [], pending: [] });
  });
});
