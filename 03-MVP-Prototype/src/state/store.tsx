import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import type { AppState, AssistantSession, Booking, Cart, CartItem, Customer } from '../types';
import { loadState, saveState } from '../lib/storage';
import { seedState } from '../data/seed';
import { track, uid, clearEvents } from '../lib/analytics';
import { cancelBooking, completeBookingSimulated, confirmCart, rescheduleBooking } from '../lib/bookings';

interface Store {
  state: AppState;
  toggleSaved: (proId: string) => void;
  requestNotify: (proId: string, serviceId: string, flowId?: string) => void;
  startCart: (source: Cart['source'], items: Omit<CartItem, 'key'>[], flowId?: string) => Cart;
  /** Add one more service to the cart in progress (e.g. an out-of-scope request); returns its key. */
  addCartItem: (item: Omit<CartItem, 'key'>) => string | null;
  updateCartItem: (key: string, patch: Partial<CartItem>) => void;
  forgetChecklist: (serviceId: string) => void;
  removeCartItem: (key: string) => void;
  clearCart: () => void;
  confirm: () => Booking[];
  cancel: (id: string, reason: string) => void;
  reschedule: (id: string, date: string, time: string) => void;
  completeSimulated: (id: string) => void;
  setAssistant: (s: AssistantSession | null) => void;
  updateCustomer: (patch: Partial<Customer>) => void;
  reset: () => void;
}

const Ctx = createContext<Store | null>(null);

/** Give a new cart item a key and, if the customer saved a checklist for this service, prefill it (editable). */
function withSavedChecklist(state: AppState, item: Omit<CartItem, 'key'>, flowId: string): CartItem {
  const saved = state.checklistPrefs[item.serviceId];
  if (item.checklist || !saved) return { ...item, key: uid('item') };
  track('checklist_prefilled', { flowId, props: { serviceId: item.serviceId, priorities: saved.priorities.length, preferences: saved.preferences.length, hasInstructions: !!saved.instructions } });
  return { ...item, key: uid('item'), checklist: saved, checklistPrefilled: true };
}

export function StoreProvider({ children, initial }: { children: ReactNode; initial?: AppState }) {
  const [state, setState] = useState<AppState>(() => initial ?? loadState());
  useEffect(() => saveState(state), [state]);

  const store = useMemo<Store>(() => ({
    state,
    toggleSaved: (proId) => {
      const saved = !state.savedProIds.includes(proId);
      track('professional_saved', { props: { proId, saved } });
      setState((s) => ({ ...s, savedProIds: saved ? [...s.savedProIds, proId] : s.savedProIds.filter((x) => x !== proId) }));
    },
    requestNotify: (proId, serviceId, flowId) => {
      track('availability_notification_requested', { flowId, props: { proId, serviceId } });
      setState((s) => ({ ...s, notifyRequests: [...s.notifyRequests.filter((n) => n.proId !== proId), { proId, serviceId, requestedAt: new Date().toISOString() }] }));
    },
    startCart: (source, items, flowId) => {
      const id = flowId ?? uid('flow');
      const cart: Cart = { flowId: id, source, startedAt: new Date().toISOString(), items: items.map((i) => withSavedChecklist(state, i, id)) };
      setState((s) => ({ ...s, cart }));
      return cart;
    },
    addCartItem: (item) => {
      if (!state.cart) return null;
      const added = withSavedChecklist(state, item, state.cart.flowId);
      setState((s) => (s.cart ? { ...s, cart: { ...s.cart, items: [...s.cart.items, added] } } : s));
      return added.key;
    },
    forgetChecklist: (serviceId) => setState((s) => {
      const { [serviceId]: _, ...rest } = s.checklistPrefs;
      void _;
      return { ...s, checklistPrefs: rest };
    }),
    updateCartItem: (key, patch) =>
      setState((s) => (s.cart ? { ...s, cart: { ...s.cart, items: s.cart.items.map((i) => (i.key === key ? { ...i, ...patch } : i)) } } : s)),
    removeCartItem: (key) => setState((s) => (s.cart ? { ...s, cart: { ...s.cart, items: s.cart.items.filter((i) => i.key !== key) } } : s)),
    clearCart: () => setState((s) => ({ ...s, cart: null })),
    confirm: () => {
      if (!state.cart) throw new Error('Nothing to confirm.');
      const { state: next, created } = confirmCart(state, state.cart);
      setState({ ...next, assistant: state.cart.source === 'ai' ? null : state.assistant });
      return created;
    },
    cancel: (id, reason) => setState(cancelBooking(state, id, reason)),
    reschedule: (id, date, time) => setState(rescheduleBooking(state, id, date, time)),
    completeSimulated: (id) => setState(completeBookingSimulated(state, id)),
    setAssistant: (assistant) => setState((s) => ({ ...s, assistant })),
    updateCustomer: (patch) => setState((s) => ({ ...s, customer: { ...s.customer, ...patch } })),
    reset: () => {
      clearEvents();
      sessionStorage.clear();
      setState(seedState());
    },
  }), [state]);

  return <Ctx.Provider value={store}>{children}</Ctx.Provider>;
}

export function useStore(): Store {
  const s = useContext(Ctx);
  if (!s) throw new Error('useStore outside StoreProvider');
  return s;
}
