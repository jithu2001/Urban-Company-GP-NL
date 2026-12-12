import { useRef, useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { AlertCircle, CalendarClock, Home as HomeIcon, Info, Trash2, UserRound } from 'lucide-react';
import { useStore } from '../state/store';
import { getService } from '../data/catalogue';
import { getPro } from '../data/seed';
import { previousProIds, validateCart } from '../lib/availability';
import { BookingError } from '../lib/bookings';
import { formatDate, formatPrice, formatTime } from '../lib/date';
import { ServiceThumb } from '../components/booking';
import { Avatar, Badge, Button, EmptyState, Notice, PageHeader, StickyFooter, cx } from '../components/ui';

export function CheckoutPage() {
  const { state, removeCartItem, confirm, clearCart } = useStore();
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
  const total = cart.items.reduce((n, i) => n + getService(i.serviceId).priceFrom, 0);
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
            return (
              <li key={item.key} className={cx('rounded-2xl border p-3', bad ? 'border-red-300' : 'border-neutral-200')}>
                <div className="flex gap-3">
                  <ServiceThumb serviceId={s.id} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <Link to={`/services/${s.id}`} state={{ reviewOnly: true }} className="font-semibold leading-snug hover:underline">{s.name}</Link>
                      <span className="shrink-0 text-sm font-semibold">{formatPrice(s.priceFrom)}</span>
                    </div>
                    <p className="text-xs text-neutral-500">{s.priceNote}</p>
                    {item.issue && <p className="mt-1 text-xs text-neutral-600">For: {item.issue}</p>}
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
            return <p key={i.key} className="flex justify-between py-0.5"><span className="text-neutral-600">{s.name}</span><span>{formatPrice(s.priceFrom)}</span></p>;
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
