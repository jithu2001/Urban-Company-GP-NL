import { useEffect, useRef, useState } from 'react';
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom';
import { BellRing, CalendarX2, Check } from 'lucide-react';
import { useStore } from '../state/store';
import { getService, linePrice } from '../data/catalogue';
import { getPro } from '../data/seed';
import { isSlotAvailable, isUnavailableSoon, nextAvailable, takenBy } from '../lib/availability';
import { formatDate, formatPrice, formatTime } from '../lib/date';
import { track } from '../lib/analytics';
import { SlotPicker } from '../components/booking';
import { Avatar, Button, Notice, PageHeader, Rating, StickyFooter } from '../components/ui';
import { NotFoundPage } from './NotFound';

export function SlotPage() {
  const { key } = useParams();
  const { state, updateCartItem, requestNotify } = useStore();
  const nav = useNavigate();
  const cart = state.cart;
  const item = cart?.items.find((i) => i.key === key);
  const pro = item?.proId ? getPro(item.proId) : null;
  const taken = cart && item ? [...takenBy(state.bookings), ...cart.items.filter((i) => i.key !== item.key)] : [];
  const unavailable = !!pro && isUnavailableSoon(pro, taken);
  const isPreferred = !!pro && pro.id === item?.preferredProId;
  const reported = useRef<string | null>(null);

  useEffect(() => {
    if (!cart || !pro || !unavailable || !isPreferred || reported.current === pro.id) return;
    reported.current = pro.id;
    track('preferred_professional_unavailable', { flowId: cart.flowId, props: { proId: pro.id, serviceId: item!.serviceId, nextAvailable: nextAvailable(pro, taken)?.date ?? null } });
  });

  if (!cart || !item) return <Navigate to={cart ? '/checkout' : '/'} replace />;
  if (!pro) return <Navigate to={`/book/${item.key}/professional`} replace />;

  const service = getService(item.serviceId);
  const next = nextAvailable(pro, taken);
  const notified = state.notifyRequests.some((n) => n.proId === pro.id);
  const first = pro.name.split(' ')[0];
  const valid = !!item.date && !!item.time && isSlotAvailable(pro, item.date, item.time, taken);

  return (
    <div className="animate-in flex flex-1 flex-col">
      <PageHeader title="Select date & time" subtitle={service.name} />
      <div className="flex-1 space-y-5 p-4">
        <div className="flex items-center gap-3 rounded-2xl border border-neutral-200 p-3">
          <Avatar src={pro.photo} name={pro.name} size={44} />
          <div className="min-w-0 flex-1">
            <p className="font-semibold">{pro.name}</p>
            <Rating value={pro.rating} />
          </div>
          <Link to={`/book/${item.key}/professional`} className="text-sm font-semibold text-brand-600">Change</Link>
        </div>

        {unavailable && (
          <div className="space-y-3 rounded-2xl border border-amber-200 bg-amber-50 p-4" role="status">
            <p className="flex items-start gap-2 text-sm text-amber-900">
              <CalendarX2 aria-hidden className="mt-0.5 h-4 w-4 shrink-0" />
              <span>
                <span className="font-semibold">{first} isn’t available this week.</span>{' '}
                {next ? `Next available: ${formatDate(next.date)}, ${formatTime(next.time)}. You can book that slot below, or choose someone else.` : 'No open slots in the next two weeks.'}
              </span>
            </p>
            <div className="flex flex-wrap gap-2">
              {next && (
                <Button size="sm" onClick={() => {
                  updateCartItem(item.key, { date: next.date, time: next.time });
                  track('slot_selected', { flowId: cart.flowId, props: { proId: pro.id, serviceId: service.id, date: next.date, time: next.time, source: cart.source } });
                }}>Book {formatDate(next.date)}, {formatTime(next.time)}</Button>
              )}
              <Button size="sm" variant="secondary" onClick={() => nav(`/book/${item.key}/professional`)}>Choose another professional</Button>
              <Button size="sm" variant="ghost" disabled={notified} onClick={() => requestNotify(pro.id, service.id, cart.flowId)}>
                {notified ? <><Check aria-hidden className="h-4 w-4" />We’ll notify you</> : <><BellRing aria-hidden className="h-4 w-4" />Notify me when available</>}
              </Button>
            </div>
          </div>
        )}

        <SlotPicker pro={pro} taken={taken} date={item.date} time={item.time}
          onDate={(d) => updateCartItem(item.key, { date: d, time: undefined })}
          onTime={(t) => {
            updateCartItem(item.key, { time: t });
            track('slot_selected', { flowId: cart.flowId, props: { proId: pro.id, serviceId: service.id, date: item.date ?? '', time: t, source: cart.source } });
          }} />

        <div>
          <label htmlFor="details" className="text-sm font-semibold">Notes for {first}</label>
          {item.details && cart.source === 'rebook' && <p className="text-xs text-neutral-500">Prefilled from your last booking — edit if anything changed.</p>}
          <textarea id="details" rows={3} maxLength={300} value={item.details}
            onChange={(e) => updateCartItem(item.key, { details: e.target.value })}
            placeholder="E.g. number of rooms, access instructions"
            className="mt-1 w-full resize-none rounded-xl border border-neutral-300 p-3 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100" />
        </div>
      </div>
      <StickyFooter>
        <div className="mb-2 flex justify-between text-sm">
          <span className="text-neutral-600">{item.date && item.time ? `${formatDate(item.date)} · ${formatTime(item.time)}` : 'No slot selected'}</span>
          <span className="font-semibold">from {formatPrice(linePrice(service.id, item.quantity))}</span>
        </div>
        <Button size="lg" disabled={!valid} onClick={() => nav('/checkout')}>{valid ? 'Continue' : 'Select an available slot'}</Button>
      </StickyFooter>
    </div>
  );
}

export function ReschedulePage() {
  const { id } = useParams();
  const { state, reschedule } = useStore();
  const nav = useNavigate();
  const booking = state.bookings.find((b) => b.id === id);
  const [date, setDate] = useState<string>();
  const [time, setTime] = useState<string>();
  const [error, setError] = useState<string | null>(null);
  if (!booking) return <NotFoundPage title="Booking not found" />;
  if (booking.status !== 'upcoming') return <Navigate to={`/bookings/${booking.id}`} replace />;
  const pro = getPro(booking.proId);
  const taken = takenBy(state.bookings).filter((b) => b.id !== booking.id);

  const save = () => {
    if (!date || !time) return;
    try {
      reschedule(booking.id, date, time);
      nav(`/bookings/${booking.id}`, { replace: true, state: { flash: 'Booking rescheduled' } });
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not reschedule');
    }
  };

  return (
    <div className="animate-in flex flex-1 flex-col">
      <PageHeader title="Reschedule" subtitle={`${getService(booking.serviceId).name} · ${pro.name}`} />
      <div className="flex-1 space-y-4 p-4">
        <Notice>Currently {formatDate(booking.date)} at {formatTime(booking.time)}. Simulated rescheduling — free in this demo.</Notice>
        <SlotPicker pro={pro} taken={taken} date={date} time={time} onDate={(d) => { setDate(d); setTime(undefined); }} onTime={setTime} />
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      </div>
      <StickyFooter><Button size="lg" disabled={!date || !time} onClick={save}>Confirm new slot</Button></StickyFooter>
    </div>
  );
}
