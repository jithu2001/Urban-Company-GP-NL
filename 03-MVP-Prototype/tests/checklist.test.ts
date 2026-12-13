import { cleanChecklist, scopeSuggestions } from '../src/lib/checklist';
import { confirmCart } from '../src/lib/bookings';
import { nextAvailable } from '../src/lib/availability';
import { getPro, seedState } from '../src/data/seed';
import { linePrice, clampQuantity } from '../src/data/catalogue';
import { loadState, STATE_KEY } from '../src/lib/storage';
import { sanitizeAiPayload } from '../src/lib/assistant';
import { readEvents } from '../src/lib/analytics';
import type { Cart, CartItem } from '../src/types';

const cart = (item: Partial<CartItem> & { serviceId: string; proId: string }): Cart => ({
  flowId: 'flow_c', source: 'direct', startedAt: new Date().toISOString(),
  items: [{ key: 'k1', details: '', ...nextAvailable(getPro(item.proId))!, ...item }],
});

describe('out-of-scope requests', () => {
  const ids = (serviceId: string, text: string) => scopeSuggestions(serviceId, text).map((x) => x.serviceId);

  it('suggests the service that covers a request outside the booked one', () => {
    expect(ids('bathroom-deep-clean', 'Also please fix the leaking tap in the bathroom')).toEqual(['tap-leak-repair']);
    expect(ids('kitchen-deep-clean', 'cockroaches near the sink')).toEqual(['general-pest-control']);
  });

  it('stays quiet for in-scope instructions and services the booking already covers', () => {
    expect(ids('bathroom-deep-clean', 'Hard-water stains on the shower glass need extra attention.')).toEqual([]);
    expect(ids('full-home-deep-clean', 'kitchen and bathroom need deep cleaning')).toEqual([]);
    expect(ids('bathroom-deep-clean', '')).toEqual([]);
    expect(ids('bathroom-deep-clean', 'Focus on the shower area')).toEqual([]);
    expect(ids('bathroom-deep-clean', 'Ring the bell at the back door')).toEqual([]);
  });
});

describe('checklist data', () => {
  it('keeps only tasks and preferences the service offers', () => {
    expect(cleanChecklist('bathroom-deep-clean', {
      priorities: ['Fittings and mirror descaling', 'Window cleaning'],
      preferences: ['Leave floors fully dry', 'Made up'],
      instructions: `  ${'x'.repeat(400)}  `,
    })).toEqual({ priorities: ['Fittings and mirror descaling'], preferences: ['Leave floors fully dry'], instructions: 'x'.repeat(300) });
  });

  it('confirming saves the checklist on the booking and as the default for next time', () => {
    const checklist = { priorities: ['Toilet and basin deep clean'], preferences: [], instructions: 'Gate code 1204' };
    const { state, created } = confirmCart(seedState(), cart({ serviceId: 'bathroom-deep-clean', proId: 'pro-kavya', checklist, quantity: 3 }));
    expect(created[0]).toMatchObject({ checklist, quantity: 3, price: 549 * 3 });
    expect(state.checklistPrefs['bathroom-deep-clean']).toEqual(checklist);
    expect(readEvents().find((e) => e.name === 'booking_confirmed')!.props).toMatchObject({ hasChecklist: true, quantity: 3 });
  });

  it('does not overwrite saved preferences when the customer opts out', () => {
    const seed = seedState();
    const { state } = confirmCart(seed, cart({ serviceId: 'bathroom-deep-clean', proId: 'pro-kavya', rememberChecklist: false,
      checklist: { priorities: [], preferences: [], instructions: 'one-off note' } }));
    expect(state.checklistPrefs['bathroom-deep-clean']).toEqual(seed.checklistPrefs['bathroom-deep-clean']);
  });

  it('loads state saved before checklists existed', () => {
    const { checklistPrefs: _, ...old } = seedState();
    void _;
    localStorage.setItem(STATE_KEY, JSON.stringify(old));
    expect(loadState().checklistPrefs).toEqual({});
  });
});

describe('quantities never invent prices', () => {
  it('multiplies only per-unit prices and clamps untrusted values', () => {
    expect(linePrice('ac-service', 2)).toBe(1198);
    expect(linePrice('ac-repair', 3)).toBe(499); // inspection visit: always one
    expect(clampQuantity('tap-leak-repair', 99)).toBe(10);
    expect(clampQuantity('tap-leak-repair', 'two')).toBe(1);
    expect(clampQuantity('tap-leak-repair', -4)).toBe(1);
  });

  it('clamps quantities coming from the LLM', () => {
    const r = sanitizeAiPayload({ recommendations: [
      { serviceId: 'ac-service', issue: '2 ACs', quantity: 2 },
      { serviceId: 'full-home-deep-clean', issue: '3 BHK', quantity: 3 },
      { serviceId: 'fan-repair', issue: 'fans', quantity: 1e9 },
    ] });
    expect(Object.fromEntries(r.recommendations.map((x) => [x.serviceId, x.quantity]))).toEqual({ 'ac-service': 2, 'full-home-deep-clean': 1, 'fan-repair': 10 });
  });
});
