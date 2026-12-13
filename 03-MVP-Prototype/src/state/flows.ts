import { useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { useStore } from './store';
import { getPro } from '../data/seed';
import { track, type EventName } from '../lib/analytics';
import { previousProIds } from '../lib/availability';

/** Fire an event once per mount (StrictMode-safe). */
export function useTrackOnce(name: EventName, opts: Parameters<typeof track>[1] = {}, enabled = true) {
  const done = useRef(false);
  useEffect(() => {
    if (!enabled || done.current) return;
    done.current = true;
    track(name, opts);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled]);
}

/** Start a rebooking with a trusted professional. Prefills details from the last booking of that service. */
export function useStartRebook() {
  const { state, startCart } = useStore();
  const nav = useNavigate();
  return (proId: string, serviceId?: string, entry = 'unknown') => {
    const pro = getPro(proId);
    const last = state.bookings.find((b) => b.proId === proId && b.status === 'completed' && (!serviceId || b.serviceId === serviceId));
    const sid = serviceId ?? last?.serviceId ?? pro.serviceIds[0]!;
    const previous = state.bookings.find((b) => b.proId === proId && b.serviceId === sid && b.status === 'completed');
    const cart = startCart('rebook', [{ serviceId: sid, proId, preferredProId: proId, details: previous?.details ?? '', quantity: previous?.quantity }]);
    track('rebooking_started', { flowId: cart.flowId, props: { proId, serviceId: sid, entry } });
    if (previousProIds(state.bookings).has(proId)) track('previous_professional_selected', { flowId: cart.flowId, props: { proId, serviceId: sid, entry } });
    nav(`/book/${cart.items[0]!.key}/slot`);
  };
}
