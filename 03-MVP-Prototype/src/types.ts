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
}

export interface AppState {
  version: number;
  customer: Customer;
  bookings: Booking[];
  savedProIds: string[];
  notifyRequests: NotifyRequest[];
  cart: Cart | null;
  assistant: AssistantSession | null;
}
