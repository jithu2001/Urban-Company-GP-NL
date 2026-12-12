import { availableSlots, bookableDates, eligiblePros, isSlotAvailable, isUnavailableSoon, nextAvailable, previousProsFor, validateCart } from '../src/lib/availability';
import { getPro, seedState } from '../src/data/seed';
import { addDays } from '../src/lib/date';

const FROM = '2026-12-12';

describe('professional eligibility', () => {
  it('only lists professionals who offer the service', () => {
    expect(eligiblePros('ac-repair').map((p) => p.id).sort()).toEqual(['pro-ramesh', 'pro-vikram']);
    expect(eligiblePros('not-a-service')).toEqual([]);
  });

  it('marks previously booked professionals for a service', () => {
    const { bookings } = seedState();
    expect(previousProsFor('ac-repair', bookings).map((p) => p.id)).toEqual(['pro-ramesh']);
    expect(previousProsFor('sofa-cleaning', bookings).map((p) => p.id)).toEqual(['pro-irfan']);
    expect(previousProsFor('tap-leak-repair', bookings)).toEqual([]);
  });
});

describe('availability and unavailable slot validation', () => {
  it('is deterministic for a given date', () => {
    const vikram = getPro('pro-vikram');
    expect(availableSlots(vikram, addDays(FROM, 3), [], FROM)).toEqual(availableSlots(vikram, addDays(FROM, 3), [], FROM));
  });

  it('never offers slots while a professional is on leave', () => {
    const ramesh = getPro('pro-ramesh');
    for (const d of bookableDates(FROM).slice(0, 9)) expect(availableSlots(ramesh, d, [], FROM)).toEqual([]);
    expect(isUnavailableSoon(ramesh, [], FROM)).toBe(true);
    const next = nextAvailable(ramesh, [], FROM);
    expect(next && next.date > addDays(FROM, 9)).toBe(true);
  });

  it('rejects past, out-of-horizon, off-roster and already-taken slots', () => {
    const vikram = getPro('pro-vikram');
    const next = nextAvailable(vikram, [], FROM)!;
    expect(isSlotAvailable(vikram, next.date, next.time, [], FROM)).toBe(true);
    expect(isSlotAvailable(vikram, FROM, next.time, [], FROM)).toBe(false);
    expect(isSlotAvailable(vikram, addDays(FROM, 30), next.time, [], FROM)).toBe(false);
    expect(isSlotAvailable(vikram, next.date, '03:00', [], FROM)).toBe(false);
    expect(isSlotAvailable(vikram, next.date, next.time, [{ proId: vikram.id, date: next.date, time: next.time }], FROM)).toBe(false);
  });

  it('validateCart catches two cart items taking the same professional and slot', () => {
    const vikram = getPro('pro-vikram');
    const next = nextAvailable(vikram, [], FROM)!;
    const item = { serviceId: 'ac-repair', proId: vikram.id, date: next.date, time: next.time, details: '' };
    expect(validateCart([{ ...item, key: 'a' }], [], FROM)).toEqual({ ok: true });
    expect(validateCart([{ ...item, key: 'a' }, { ...item, serviceId: 'ac-service', key: 'b' }], [], FROM)).toMatchObject({ ok: false, key: 'b' });
  });

  it('validateCart rejects a professional who does not offer the service', () => {
    const r = validateCart([{ key: 'a', serviceId: 'sofa-cleaning', proId: 'pro-vikram', date: addDays(FROM, 2), time: '10:30', details: '' }], [], FROM);
    expect(r).toMatchObject({ ok: false, message: expect.stringMatching(/does not offer/) });
  });
});
