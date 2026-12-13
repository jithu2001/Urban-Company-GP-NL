import { DEMO_CUSTOMER_ID } from '../data/seed';

export const EVENT_NAMES = [
  'home_viewed',
  'trusted_professional_viewed',
  'professional_saved',
  'previous_professional_selected',
  'alternative_professional_selected',
  'preferred_professional_unavailable',
  'availability_notification_requested',
  'rebooking_started',
  'slot_selected',
  'rebooking_completed',
  'ai_assistant_opened',
  'household_issues_submitted',
  'clarification_requested',
  'clarification_answered',
  'services_recommended',
  'recommendation_accepted',
  'recommendation_removed',
  'recommendation_edited',
  'multi_service_booking_started',
  'booking_confirmed',
  'service_completed_simulated',
  'booking_cancelled',
  // Service checklist
  'checklist_opened',
  'checklist_prefilled',
  'checklist_saved',
  'out_of_scope_suggested',
  'out_of_scope_service_added',
  // AI service planner
  'clarification_skipped',
  'recommendation_added',
  'recommendation_quantity_changed',
] as const;

export type EventName = (typeof EVENT_NAMES)[number];
type Primitive = string | number | boolean | null;

export interface AnalyticsEvent {
  id: string;
  name: EventName;
  ts: string;
  customerId: string;
  sessionId: string;
  flowId?: string;
  bookingId?: string;
  props: Record<string, Primitive>;
}

const KEY = 'myhome.events.v1';
const MAX_EVENTS = 5000;

export const uid = (prefix: string) => `${prefix}_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`;

function sessionId(): string {
  let id = sessionStorage.getItem('myhome.session');
  if (!id) {
    id = uid('sess');
    sessionStorage.setItem('myhome.session', id);
  }
  return id;
}

export function readEvents(): AnalyticsEvent[] {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? '[]');
    return Array.isArray(v) ? v : [];
  } catch {
    return [];
  }
}

export function track(name: EventName, opts: { flowId?: string; bookingId?: string; props?: Record<string, Primitive> } = {}): AnalyticsEvent {
  const event: AnalyticsEvent = {
    id: uid('evt'),
    name,
    ts: new Date().toISOString(),
    customerId: DEMO_CUSTOMER_ID,
    sessionId: sessionId(),
    flowId: opts.flowId,
    bookingId: opts.bookingId,
    props: opts.props ?? {},
  };
  const events = readEvents();
  events.push(event);
  try {
    localStorage.setItem(KEY, JSON.stringify(events.slice(-MAX_EVENTS)));
  } catch {
    // Storage full or blocked: analytics must never break the booking flow.
  }
  return event;
}

export const clearEvents = () => localStorage.removeItem(KEY);
