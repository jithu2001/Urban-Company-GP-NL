import type { AnalyticsEvent, EventName } from './analytics';

export interface Metric {
  id: string;
  name: string;
  formula: string;
  numerator: number;
  denominator: number;
  /** Ratio in 0..1, or a duration in ms for the timing metric; null when the denominator is 0. */
  value: number | null;
  unit: 'percent' | 'duration';
  why: string;
}

const flowsWith = (events: AnalyticsEvent[], name: EventName, pred: (e: AnalyticsEvent) => boolean = () => true) =>
  new Set(events.filter((e) => e.name === name && e.flowId && pred(e)).map((e) => e.flowId!));

const count = (events: AnalyticsEvent[], name: EventName, pred: (e: AnalyticsEvent) => boolean = () => true) =>
  events.filter((e) => e.name === name && pred(e)).length;

const ratio = (n: number, d: number) => (d === 0 ? null : n / d);

function median(xs: number[]): number | null {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m]! : (s[m - 1]! + s[m]!) / 2;
}

export function computeMetrics(events: AnalyticsEvent[]): Metric[] {
  const rebookFlows = flowsWith(events, 'rebooking_started');
  const rebookPreferred = flowsWith(events, 'rebooking_completed', (e) => e.props.withPreviousPro === true);
  const unavailable = flowsWith(events, 'preferred_professional_unavailable', (e) => rebookFlows.has(e.flowId!));

  const starts = new Map(events.filter((e) => e.name === 'rebooking_started' && e.flowId).map((e) => [e.flowId!, e.ts]));
  const durations: number[] = [];
  const seen = new Set<string>();
  for (const e of events) {
    if (e.name !== 'rebooking_completed' || !e.flowId || seen.has(e.flowId) || !starts.has(e.flowId)) continue;
    seen.add(e.flowId);
    durations.push(new Date(e.ts).getTime() - new Date(starts.get(e.flowId)!).getTime());
  }

  // Per flow: distinct services ever shown (initial results, clarification answers, swaps) vs distinct services kept.
  const shown = new Map<string, Set<string>>();
  const kept = new Map<string, Set<string>>();
  const add = (m: Map<string, Set<string>>, flow: string, ids: string[]) => {
    const s = m.get(flow) ?? new Set<string>();
    ids.filter(Boolean).forEach((id) => s.add(id));
    m.set(flow, s);
  };
  for (const e of events) {
    if (!e.flowId) continue;
    if (e.name === 'services_recommended') add(shown, e.flowId, String(e.props.serviceIds ?? '').split(','));
    if (e.name === 'clarification_answered' && e.props.serviceId) add(shown, e.flowId, [String(e.props.serviceId)]);
    if (e.name === 'recommendation_edited' && e.props.to) add(shown, e.flowId, [String(e.props.to)]);
    if (e.name === 'recommendation_accepted') add(kept, e.flowId, [String(e.props.serviceId)]);
  }
  const recommended = [...shown.values()].reduce((n, s) => n + s.size, 0);
  const accepted = [...kept.entries()].reduce((n, [f, s]) => n + [...s].filter((id) => shown.get(f)?.has(id)).length, 0);

  const aiFlows = flowsWith(events, 'household_issues_submitted');
  const aiBooked = flowsWith(events, 'booking_confirmed', (e) => e.props.source === 'ai' && aiFlows.has(e.flowId!));
  const aiNewCategory = flowsWith(events, 'booking_confirmed', (e) => e.props.source === 'ai' && e.props.newCategory === true && aiFlows.has(e.flowId!));

  const confirmed = count(events, 'booking_confirmed');
  const withChecklist = count(events, 'booking_confirmed', (e) => e.props.hasChecklist === true);
  // Planner coverage: of every requirement the planner identified, how many ended up mapped to a catalogue service.
  let reqTotal = 0;
  let reqMatched = 0;
  for (const e of events) {
    if (e.name !== 'services_recommended' || typeof e.props.requirements !== 'number') continue;
    reqTotal += e.props.requirements;
    reqMatched += Number(e.props.matchedRequirements ?? 0);
  }
  const cancelled = count(events, 'booking_cancelled');

  return [
    {
      id: 'preferred-rebook', name: 'Preferred-professional rebooking conversion', unit: 'percent',
      formula: 'Rebooking flows confirmed with a previously booked professional ÷ rebooking flows started',
      numerator: rebookPreferred.size, denominator: rebookFlows.size, value: ratio(rebookPreferred.size, rebookFlows.size),
      why: 'Tests hypothesis 1: customers want their trusted professional and drop off when rebooking them is hard.',
    },
    {
      id: 'rebook-time', name: 'Median time to complete rebooking', unit: 'duration',
      formula: 'Median of (rebooking_completed − rebooking_started) per completed rebooking flow',
      numerator: durations.length, denominator: durations.length, value: median(durations),
      why: 'Friction proxy. Lower is better, provided conversion does not fall.',
    },
    {
      id: 'ai-acceptance', name: 'AI recommendation acceptance rate', unit: 'percent',
      formula: 'Distinct services kept at Continue ÷ distinct services shown, summed over assistant flows (includes services added by clarifications)',
      numerator: accepted, denominator: recommended, value: ratio(accepted, recommended),
      why: 'Relevance guardrail: low acceptance means the assistant is suggesting the wrong services.',
    },
    {
      id: 'ai-conversion', name: 'AI discovery-to-booking conversion', unit: 'percent',
      formula: 'Assistant flows with ≥1 confirmed booking ÷ assistant flows where issues were submitted',
      numerator: aiBooked.size, denominator: aiFlows.size, value: ratio(aiBooked.size, aiFlows.size),
      why: 'Tests hypothesis 2: describing a problem is easier than finding the right category.',
    },
    {
      id: 'cross-category', name: 'Cross-category booking conversion', unit: 'percent',
      formula: 'Assistant flows with a booking in a category the customer never booked before ÷ assistant flows submitted',
      numerator: aiNewCategory.size, denominator: aiFlows.size, value: ratio(aiNewCategory.size, aiFlows.size),
      why: 'Tests hypothesis 3: customers do not associate the platform with all their household needs.',
    },
    {
      id: 'unavailable', name: 'Unavailable preferred-professional rate', unit: 'percent',
      formula: 'Rebooking flows where the preferred professional had no slot in 7 days ÷ rebooking flows started',
      numerator: unavailable.size, denominator: rebookFlows.size, value: ratio(unavailable.size, rebookFlows.size),
      why: 'Supply guardrail: a high rate means rebooking promises customers something supply cannot meet.',
    },
    {
      id: 'checklist-adoption', name: 'Service checklist adoption', unit: 'percent',
      formula: 'Confirmed bookings carrying marked tasks, preferences or instructions ÷ confirmed bookings',
      numerator: withChecklist, denominator: confirmed, value: ratio(withChecklist, confirmed),
      why: 'Tests hypothesis 4: customers want to state expectations once instead of re-explaining and supervising every visit.',
    },
    {
      id: 'planner-coverage', name: 'Planner requirement coverage', unit: 'percent',
      formula: 'Requirements matched to a catalogue service ÷ requirements identified (matched + clarifications + unsupported), per planner run',
      numerator: reqMatched, denominator: reqTotal, value: ratio(reqMatched, reqTotal),
      why: 'Completeness guardrail: unmatched requirements are what customers would otherwise discover when the professional arrives.',
    },
    {
      id: 'cancellation', name: 'Booking cancellation rate', unit: 'percent',
      formula: 'booking_cancelled events ÷ booking_confirmed events',
      numerator: cancelled, denominator: confirmed, value: ratio(cancelled, confirmed),
      why: 'Quality guardrail: bookings that are later cancelled do not count as repeat demand.',
    },
  ];
}

export function eventCounts(events: AnalyticsEvent[]): Record<string, number> {
  const out: Record<string, number> = {};
  for (const e of events) out[e.name] = (out[e.name] ?? 0) + 1;
  return out;
}
