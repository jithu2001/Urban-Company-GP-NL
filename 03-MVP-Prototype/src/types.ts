export type CategoryId =
  | 'ac-appliance'
  | 'cleaning'
  | 'plumbing'
  | 'electrician'
  | 'carpentry'
  | 'salon-women'
  | 'salon-men'
  | 'pest-control';

export interface Category {
  id: CategoryId;
  name: string;
  image?: string;
  /** Preference chips offered on the service checklist. */
  preferences: string[];
}

export interface Exclusion {
  text: string;
  /** The catalogue service that does cover this, suggested instead of silently including it. */
  serviceId?: string;
}

export interface Service {
  id: string;
  name: string;
  categoryId: CategoryId;
  description: string;
  /** Customer problems this service addresses; shown in details and given to the LLM. */
  problems: string[];
  includes: string[];
  priceFrom: number;
  priceNote: string;
  durationMins: number;
  image?: string;
  /** Inspection services: final repair cost is quoted on site before any work starts. */
  inspection?: boolean;
  /** Set when the price is per unit (per AC, per tap...): only then can quantity be above 1. */
  unit?: string;
  excludes: Exclusion[];
  /** Other services this one already covers (full-home clean covers the kitchen), so they are never suggested as extras. */
  covers?: string[];
}

/** What the customer wants from a visit; saved per service and prefilled next time. */
export interface ServiceChecklist {
  /** Tasks from the service's includes that the customer marked as important. */
  priorities: string[];
  preferences: string[];
  instructions: string;
}

export interface Professional {
  id: string;
  name: string;
  photo: string;
  categoryId: CategoryId;
  serviceIds: string[];
  rating: number;
  ratingCount: number;
  experienceYears: number;
  jobsCompleted: number;
  languages: string[];
  /** Simulated leave: no slots until this many days from today. */
  unavailableForDays?: number;
}

export type BookingStatus = 'upcoming' | 'completed' | 'cancelled';
/** Only 'standard' bookings can qualify for the 90-day repeat metric. */
export type BookingKind = 'standard' | 'instahelp' | 'redo';
export type BookingSource = 'seed' | 'rebook' | 'ai' | 'direct';

export interface Booking {
  id: string;
  ref: string;
  serviceId: string;
  proId: string;
  date: string; // YYYY-MM-DD
  time: string; // HH:MM
  status: BookingStatus;
  price: number;
  details: string;
  createdAt: string;
  source: BookingSource;
  kind: BookingKind;
  flowId?: string;
  quantity?: number;
  checklist?: ServiceChecklist;
  rating?: number;
  cancelledAt?: string;
  completedAt?: string;
}

export interface Customer {
  id: string;
  name: string;
  phone: string;
  city: string;
  address: { label: string; line: string };
  notifications: { bookingUpdates: boolean; proAvailability: boolean; serviceReminders: boolean };
}

export interface NotifyRequest {
  proId: string;
  serviceId: string;
  requestedAt: string;
}

export interface CartItem {
  key: string;
  serviceId: string;
  proId?: string;
  /** The professional the customer started from (rebooking); never replaced silently. */
  preferredProId?: string;
  date?: string;
  time?: string;
  details: string;
  issue?: string;
  quantity?: number;
  checklist?: ServiceChecklist;
  /** The checklist was copied from saved preferences and has not been reviewed in this booking yet. */
  checklistPrefilled?: boolean;
  /** Save this checklist as the default for the service when the booking is confirmed (default true). */
  rememberChecklist?: boolean;
  /** Out-of-scope suggestions the customer chose to keep as a note (service IDs); not warned about again. */
  scopeDismissed?: string[];
}

export interface Cart {
  flowId: string;
  source: Exclude<BookingSource, 'seed'>;
  items: CartItem[];
  startedAt: string;
}

// ---- AI assistant ----

export interface Recommendation {
  serviceId: string;
  issues: string[];
  reason: string;
  /** Units for per-unit services (2 ACs); always 1 otherwise. */
  quantity?: number;
  /** Added by the customer from the catalogue rather than recommended. */
  added?: boolean;
}

export interface ClarificationOption {
  label: string;
  serviceId: string | null;
  issue: string;
}

export interface Clarification {
  id: string;
  question: string;
  context: string;
  options: ClarificationOption[];
}

export interface Unsupported {
  text: string;
  reason: string;
}

export interface SafetyNotice {
  kind: 'gas' | 'electrical' | 'water';
  title: string;
  steps: string[];
}

export interface AssistantResult {
  mode: 'ai' | 'fallback';
  recommendations: Recommendation[];
  clarifications: Clarification[];
  unsupported: Unsupported[];
  safety: SafetyNotice[];
  /** Why the fallback was used, when it was. */
  note?: string;
}

export interface AssistantSession {
  flowId: string;
  text: string;
  result: AssistantResult;
  answered: Record<string, string>;
  /** serviceId -> selected */
  selected: Record<string, boolean>;
  /** Recommendations the customer removed, kept so every requirement stays accounted for (and can be restored). */
  removed?: Recommendation[];
}

export interface AppState {
  version: number;
  customer: Customer;
  bookings: Booking[];
  savedProIds: string[];
  notifyRequests: NotifyRequest[];
  cart: Cart | null;
  assistant: AssistantSession | null;
  /** serviceId -> last confirmed checklist, prefilled into the next booking of that service. */
  checklistPrefs: Record<string, ServiceChecklist>;
}
