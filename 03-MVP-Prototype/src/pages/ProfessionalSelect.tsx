import { Navigate, useNavigate, useParams } from 'react-router-dom';
import { Check } from 'lucide-react';
import { useStore } from '../state/store';
import { getService } from '../data/catalogue';
import { eligiblePros, nextAvailable, previousProIds, takenBy } from '../lib/availability';
import { track } from '../lib/analytics';
import { ProRow } from '../components/booking';
import { Button, PageHeader } from '../components/ui';
import type { Professional } from '../types';

export function ProfessionalSelectPage() {
  const { key } = useParams();
  const { state, updateCartItem } = useStore();
  const nav = useNavigate();
  const cart = state.cart;
  const item = cart?.items.find((i) => i.key === key);
  if (!cart || !item) return <Navigate to={cart ? '/checkout' : '/'} replace />;

  const service = getService(item.serviceId);
  const prevIds = previousProIds(state.bookings);
  // Other cart items also hold slots, so availability reflects them.
  const taken = [...takenBy(state.bookings), ...cart.items.filter((i) => i.key !== item.key)];
  const pros = eligiblePros(service.id);
  const previous = pros.filter((p) => prevIds.has(p.id));
  const others = pros.filter((p) => !prevIds.has(p.id));

  const choose = (pro: Professional) => {
    const isPrev = prevIds.has(pro.id);
    track(isPrev ? 'previous_professional_selected' : 'alternative_professional_selected', {
      flowId: cart.flowId,
      props: { proId: pro.id, serviceId: service.id, preferredProId: item.preferredProId ?? null, entry: 'professional_selection' },
    });
    updateCartItem(item.key, { proId: pro.id, date: undefined, time: undefined });
    nav(`/book/${item.key}/slot`, { replace: true });
  };

  const row = (p: Professional) => {
    const selected = item.proId === p.id;
    const next = nextAvailable(p, taken);
    return (
      <ProRow key={p.id} pro={p} taken={taken} previouslyBooked={prevIds.has(p.id)}>
        <Button size="sm" className="flex-1" variant={selected ? 'primary' : 'secondary'} disabled={!next} onClick={() => choose(p)} aria-label={`Choose ${p.name}`}>
          {selected && <Check aria-hidden className="h-4 w-4" />}{!next ? 'No slots in 2 weeks' : selected ? 'Selected — pick a slot' : 'Choose & see slots'}
        </Button>
      </ProRow>
    );
  };

  return (
    <div className="animate-in">
      <PageHeader title="Choose a professional" subtitle={service.name} />
      <section className="p-4" aria-labelledby="prev-h">
        <h2 id="prev-h" className="font-semibold">Book with my previous professional</h2>
        <p className="mb-3 text-sm text-neutral-500">People you’ve booked before who offer {service.name.toLowerCase()}.</p>
        {previous.length ? <div className="space-y-3">{previous.map(row)}</div> : (
          <p className="rounded-xl bg-neutral-50 p-3 text-sm text-neutral-600">You haven’t booked anyone for this service before.</p>
        )}
      </section>
      <section className="px-4 pb-6" aria-labelledby="other-h">
        <h2 id="other-h" className="font-semibold">Book with another available professional</h2>
        <p className="mb-3 text-sm text-neutral-500">Verified professionals in {state.customer.city} with open slots.</p>
        <div className="space-y-3">{others.map(row)}</div>
      </section>
    </div>
  );
}
