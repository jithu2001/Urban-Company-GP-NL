import { useRef, useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { AlertCircle, ArrowRightLeft, Ban, CalendarClock, Home as HomeIcon, Info, ListChecks, Trash2, UserRound } from 'lucide-react';
import { useStore } from '../state/store';
import { getService, linePrice } from '../data/catalogue';
import { isEmptyChecklist, scopeSuggestions } from '../lib/checklist';
import { track } from '../lib/analytics';
import { ChecklistSummary, QuantityStepper } from '../components/checklist';
import { getPro } from '../data/seed';
import { previousProIds, validateCart } from '../lib/availability';
import { BookingError } from '../lib/bookings';
import { formatDate, formatPrice, formatTime } from '../lib/date';
import { ServiceThumb } from '../components/booking';
import { Avatar, Badge, Button, EmptyState, Notice, PageHeader, StickyFooter, cx } from '../components/ui';

export function CheckoutPage() {
  const { state, removeCartItem, confirm, clearCart, updateCartItem, addCartItem } = useStore();
  const nav = useNavigate();
  const [error, setError] = useState<{ key?: string; message: string } | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const inFlight = useRef(false);
  const cart = state.cart;
  // After a successful confirm the cart is cleared; don't redirect away from the confirmation navigation.
  if (!cart) return submitting ? null : <Navigate to="/bookings" replace />;

  if (cart.items.length === 0) {
    return (
      <div>
        <PageHeader title="Booking summary" back="/" />
        <EmptyState icon={CalendarClock} title="No services selected" body="You removed every service from this booking."
          action={<Button onClick={() => { clearCart(); nav('/'); }}>Back to Home</Button>} />
      </div>
    );
  }

  const prev = previousProIds(state.bookings);
  const total = cart.items.reduce((n, i) => n + linePrice(i.serviceId, i.quantity), 0);
  const inCart = cart.items.map((i) => i.serviceId);
  // Planner bookings: list every requirement that is not part of this booking, so nothing is lost silently.
  const plan = cart.source === 'ai' && state.assistant?.flowId === cart.flowId ? state.assistant : null;
  const notBooked = plan ? [
    ...plan.result.recommendations.filter((r) => !inCart.includes(r.serviceId)).map((r) => ({ text: r.issues.join('; '), reason: `${getService(r.serviceId).name} not selected` })),
    ...(plan.removed ?? []).map((r) => ({ text: r.issues.join('; '), reason: `Removed ${getService(r.serviceId).name}` })),
    ...plan.result.unsupported,
  ] : [];
  const addFromScope = (fromId: string, serviceId: string, issue: string) => {
    addCartItem({ serviceId, issue, details: issue });
    track('out_of_scope_service_added', { flowId: cart.flowId, props: { serviceId: fromId, addedServiceId: serviceId, via: 'checkout' } });
  };
  const anyInspection = cart.items.some((i) => getService(i.serviceId).inspection);
  const ready = cart.items.every((i) => i.proId && i.date && i.time);
  const multi = cart.items.length > 1;

  const submit = () => {
    if (inFlight.current) return; // guard against double taps before re-render
    const check = validateCart(cart.items, state.bookings);
    if (!check.ok) return setError({ key: check.key, message: check.message });
    inFlight.current = true;
    setSubmitting(true);
    try {
      const created = confirm();
      nav(`/confirmation?ids=${created.map((b) => b.id).join(',')}`, { replace: true });
    } catch (e) {
      inFlight.current = false;
      setSubmitting(false);
      setError({ message: e instanceof BookingError ? e.message : 'Something went wrong. Please try again.' });
    }
  };

  return (
    <div className="animate-in flex flex-1 flex-col">
      <PageHeader title="Booking summary" subtitle={multi ? `${cart.items.length} services · separate visits` : undefined} />
      <div className="flex-1 space-y-4 p-4">
        {multi && <Notice icon={Info}>Each service is a separate visit with its own professional and time. Choose them independently.</Notice>}
        <ul className="space-y-3">
          {cart.items.map((item) => {
            const s = getService(item.serviceId);
            const pro = item.proId ? getPro(item.proId) : null;
            const bad = error?.key === item.key;
            const qty = item.quantity ?? 1;
            // Notes typed on the slot screen are checked too, unless they are just the planner's issue text.
            const asked = [item.checklist?.instructions ?? '', item.details !== item.issue ? item.details : ''].filter(Boolean).join('. ');
            const outside = scopeSuggestions(s.id, asked).filter((x) => !inCart.includes(x.serviceId) && !item.scopeDismissed?.includes(x.serviceId));
            return (
              <li key={item.key} className={cx('rounded-2xl border p-3', bad ? 'border-red-300' : 'border-neutral-200')}>
                <div className="flex gap-3">
                  <ServiceThumb serviceId={s.id} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <Link to={`/services/${s.id}`} state={{ reviewOnly: true }} className="font-semibold leading-snug hover:underline">{s.name}</Link>
                      <span className="shrink-0 text-sm font-semibold">{formatPrice(linePrice(s.id, qty))}</span>
                    </div>
                    <p className="text-xs text-neutral-500">{s.unit && qty > 1 ? `${formatPrice(s.priceFrom)} × ${qty} · ` : ''}{s.priceNote}</p>
                    {item.issue && <p className="mt-1 text-xs text-neutral-600">For: {item.issue}</p>}
                    {s.unit && (
                      <div className="mt-2">
                        <QuantityStepper serviceId={s.id} value={qty} onChange={(n) => {
                          updateCartItem(item.key, { quantity: n });
                          track('recommendation_quantity_changed', { flowId: cart.flowId, props: { serviceId: s.id, quantity: n, where: 'checkout' } });
                        }} />
                      </div>
                    )}
                  </div>
                </div>
                <div className="mt-3 space-y-2">
                  <Link to={`/book/${item.key}/professional`} className="flex items-center gap-2 rounded-xl bg-neutral-50 p-2.5 text-sm">
                    {pro ? <Avatar src={pro.photo} name={pro.name} size={28} /> : <UserRound aria-hidden className="h-5 w-5 text-neutral-500" />}
                    <span className="flex-1">{pro ? pro.name : 'Choose a professional'}</span>
                    {pro && prev.has(pro.id) && <Badge tone="brand">Previously booked</Badge>}
                    <span className="font-semibold text-brand-600">{pro ? 'Change' : 'Choose'}</span>
                  </Link>
                  <Link to={pro ? `/book/${item.key}/slot` : `/book/${item.key}/professional`} className="flex items-center gap-2 rounded-xl bg-neutral-50 p-2.5 text-sm">
                    <CalendarClock aria-hidden className="h-5 w-5 text-neutral-500" />
                    <span className="flex-1">{item.date && item.time ? `${formatDate(item.date)} · ${formatTime(item.time)}` : 'Choose date & time'}</span>
                    <span className="font-semibold text-brand-600">{item.date ? 'Change' : 'Choose'}</span>
                  </Link>
                  <Link to={`/book/${item.key}/checklist`} className="block rounded-xl bg-neutral-50 p-2.5 text-sm">
                    <span className="flex items-center gap-2">
                      <ListChecks aria-hidden className="h-5 w-5 text-neutral-500" />
                      <span className="flex-1">{isEmptyChecklist(item.checklist) ? 'Add tasks, preferences & instructions' : 'Service checklist'}</span>
                      {item.checklistPrefilled && !isEmptyChecklist(item.checklist) && <Badge tone="brand">From last time</Badge>}
                      <span className="font-semibold text-brand-600">{isEmptyChecklist(item.checklist) ? 'Add' : 'Edit'}</span>
                    </span>
                    {!isEmptyChecklist(item.checklist) && <ChecklistSummary checklist={item.checklist!} className="mt-1.5 pl-7 text-xs" />}
                  </Link>
                  {outside.map((x) => (
                    <div key={x.serviceId} role="status" className="flex gap-2 rounded-xl bg-amber-50 p-2.5 text-xs text-amber-900">
                      <ArrowRightLeft aria-hidden className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                      <span className="flex-1">“{x.issue}” isn’t included in {s.name}. <button type="button" className="font-semibold underline" onClick={() => addFromScope(s.id, x.serviceId, x.issue)}>Add {getService(x.serviceId).name}</button>{' · '}<button type="button" className="underline" onClick={() => updateCartItem(item.key, { scopeDismissed: [...(item.scopeDismissed ?? []), x.serviceId] })}>Keep as a note</button></span>
                    </div>
                  ))}
                  {item.details && item.details !== item.issue && <p className="px-1 text-xs text-neutral-500">Notes: {item.details}</p>}
                </div>
                {bad && <p role="alert" className="mt-2 flex items-center gap-1 text-sm text-red-700"><AlertCircle aria-hidden className="h-4 w-4" />{error?.message}</p>}
                <div className="mt-2 flex justify-end">
                  <Button size="sm" variant="ghost" className="text-neutral-600" onClick={() => removeCartItem(item.key)} aria-label={`Remove ${s.name}`}>
                    <Trash2 aria-hidden className="h-3.5 w-3.5" />Remove
                  </Button>
                </div>
              </li>
            );
          })}
        </ul>

        {notBooked.length > 0 && (
          <section aria-label="Not in this booking" className="rounded-2xl border border-dashed border-neutral-300 p-3 text-sm">
            <h2 className="flex items-center gap-2 font-semibold"><Ban aria-hidden className="h-4 w-4" />Not in this booking</h2>
            <ul className="mt-1 space-y-1">{notBooked.map((u, i) => <li key={i}><span className="font-medium">{u.text}</span> <span className="text-neutral-500">— {u.reason}</span></li>)}</ul>
            <Link to="/assistant/results" className="mt-2 inline-block font-semibold text-brand-600">Review plan</Link>
          </section>
        )}

        <section aria-label="Address" className="flex gap-3 rounded-2xl border border-neutral-200 p-3 text-sm">
          <HomeIcon aria-hidden className="mt-0.5 h-5 w-5 shrink-0" />
          <div className="flex-1">
            <p className="font-semibold">{state.customer.address.label}</p>
            <p className="text-neutral-600">{state.customer.address.line}</p>
          </div>
          <Link to="/profile#address" className="font-semibold text-brand-600">Edit</Link>
        </section>

        <section aria-label="Price summary" className="rounded-2xl border border-neutral-200 p-3 text-sm">
          {cart.items.map((i) => {
            const s = getService(i.serviceId);
            const q = i.quantity ?? 1;
            return <p key={i.key} className="flex justify-between py-0.5"><span className="text-neutral-600">{s.name}{s.unit && q > 1 ? ` × ${q}` : ''}</span><span>{formatPrice(linePrice(s.id, q))}</span></p>;
          })}
          <p className="mt-2 flex justify-between border-t border-neutral-100 pt-2 font-semibold"><span>Estimated total</span><span>{formatPrice(total)}</span></p>
          {anyInspection && <p className="mt-1 text-xs text-neutral-500">Inspection visits: repair costs are quoted on site and need your approval.</p>}
        </section>

        <Notice tone="amber" icon={Info}>Simulated checkout — no payment is taken and no real professional is booked. Prices are demo prices.</Notice>
        {error && !error.key && <p role="alert" className="text-sm text-red-700">{error.message}</p>}
      </div>
      <StickyFooter>
        <Button size="lg" disabled={!ready || submitting} onClick={submit} aria-busy={submitting}>
          {submitting ? 'Confirming…' : !ready ? 'Choose a professional and slot for each service' : `Confirm ${multi ? `${cart.items.length} bookings` : 'booking'} · ${formatPrice(total)}`}
        </Button>
      </StickyFooter>
    </div>
  );
}
