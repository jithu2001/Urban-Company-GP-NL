import { readEvents, track, EVENT_NAMES } from '../src/lib/analytics';
import { computeMetrics } from '../src/lib/metrics';
import { DEMO_CUSTOMER_ID } from '../src/data/seed';

const byId = () => Object.fromEntries(computeMetrics(readEvents()).map((m) => [m.id, m]));

describe('analytics event tracking', () => {
  it('stores events with timestamp, anonymous customer, session, flow and booking IDs', () => {
    track('booking_confirmed', { flowId: 'f1', bookingId: 'b1', props: { source: 'rebook' } });
    const [e] = readEvents();
    expect(e).toMatchObject({ name: 'booking_confirmed', customerId: DEMO_CUSTOMER_ID, flowId: 'f1', bookingId: 'b1', props: { source: 'rebook' } });
    expect(e!.sessionId).toMatch(/^sess_/);
    expect(Date.parse(e!.ts)).not.toBeNaN();
  });

  it('defines the 22 required events plus 8 checklist and planner events, with no duplicates', () => {
    expect(EVENT_NAMES).toHaveLength(30);
    expect(new Set(EVENT_NAMES).size).toBe(30);
  });

  it('shows no value when a denominator is zero', () => {
    expect(computeMetrics([]).every((m) => m.value === null)).toBe(true);
  });
});

describe('metrics from real interactions', () => {
  it('computes rebooking conversion, unavailable rate and cancellation rate', () => {
    track('rebooking_started', { flowId: 'r1' });
    track('preferred_professional_unavailable', { flowId: 'r1' });
    track('rebooking_started', { flowId: 'r2' });
    track('booking_confirmed', { flowId: 'r2', bookingId: 'b1', props: { source: 'rebook' } });
    track('rebooking_completed', { flowId: 'r2', bookingId: 'b1', props: { withPreviousPro: true } });
    track('booking_cancelled', { flowId: 'r2', bookingId: 'b1' });
    const m = byId();
    expect(m['preferred-rebook']).toMatchObject({ numerator: 1, denominator: 2, value: 0.5 });
    expect(m['unavailable']).toMatchObject({ numerator: 1, denominator: 2 });
    expect(m['cancellation']).toMatchObject({ numerator: 1, denominator: 1, value: 1 });
    expect(m['rebook-time']!.value).not.toBeNull();
  });

  it('computes AI acceptance, discovery-to-booking and cross-category conversion', () => {
    track('household_issues_submitted', { flowId: 'a1' });
    track('services_recommended', { flowId: 'a1', props: { count: 3, serviceIds: 'ac-repair,tap-leak-repair,sofa-cleaning' } });
    track('clarification_answered', { flowId: 'a1', props: { serviceId: 'washing-machine-repair' } });
    track('recommendation_accepted', { flowId: 'a1', props: { serviceId: 'ac-repair' } });
    track('recommendation_accepted', { flowId: 'a1', props: { serviceId: 'tap-leak-repair' } });
    track('recommendation_accepted', { flowId: 'a1', props: { serviceId: 'washing-machine-repair' } });
    track('recommendation_accepted', { flowId: 'a1', props: { serviceId: 'ac-repair' } }); // re-fired after Back → Continue
    track('booking_confirmed', { flowId: 'a1', props: { source: 'ai', newCategory: true } });
    track('household_issues_submitted', { flowId: 'a2' });
    track('services_recommended', { flowId: 'a2', props: { count: 0, serviceIds: '' } });
    const m = byId();
    expect(m['ai-acceptance']).toMatchObject({ numerator: 3, denominator: 4, value: 0.75 });
    expect(m['ai-conversion']).toMatchObject({ numerator: 1, denominator: 2 });
    expect(m['cross-category']).toMatchObject({ numerator: 1, denominator: 2 });
  });

  it('computes checklist adoption and planner requirement coverage', () => {
    track('booking_confirmed', { props: { hasChecklist: true } });
    track('booking_confirmed', { props: { hasChecklist: false } });
    track('services_recommended', { flowId: 'p1', props: { requirements: 4, matchedRequirements: 3 } });
    track('services_recommended', { flowId: 'p2', props: { requirements: 1, matchedRequirements: 1 } });
    const m = byId();
    expect(m['checklist-adoption']).toMatchObject({ numerator: 1, denominator: 2, value: 0.5 });
    expect(m['planner-coverage']).toMatchObject({ numerator: 4, denominator: 5, value: 0.8 });
  });
});
