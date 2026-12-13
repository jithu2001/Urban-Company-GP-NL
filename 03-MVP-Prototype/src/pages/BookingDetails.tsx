import { useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { CheckCircle2, FlaskConical, Info } from 'lucide-react';
import { useStore } from '../state/store';
import { useStartRebook } from '../state/flows';
import { getService } from '../data/catalogue';
import { getPro } from '../data/seed';
import { formatDate, formatPrice, formatTime } from '../lib/date';
import { ServiceThumb } from '../components/booking';
import { ChecklistSummary, ScopeLists } from '../components/checklist';
import { unitLabel } from '../data/catalogue';
import { Avatar, Badge, Button, Modal, Notice, PageHeader, Rating, Section, cx } from '../components/ui';
import { NotFoundPage } from './NotFound';

const REASONS = ['Plans changed', 'Booked by mistake', 'Problem got fixed', 'Found another option', 'Other'];

export function BookingDetailsPage() {
  const { id } = useParams();
  const { state, cancel, completeSimulated, toggleSaved } = useStore();
  const rebook = useStartRebook();
  const nav = useNavigate();
  const flash = (useLocation().state as { flash?: string } | null)?.flash;
  const [cancelling, setCancelling] = useState(false);
  const [reason, setReason] = useState(REASONS[0]!);
  const b = state.bookings.find((x) => x.id === id);
  if (!b) return <NotFoundPage title="Booking not found" />;
  const s = getService(b.serviceId);
  const pro = getPro(b.proId);
  const saved = state.savedProIds.includes(pro.id);
  const tone = { upcoming: 'brand', completed: 'green', cancelled: 'red' } as const;

  const rows: [string, string][] = [
    ['Booking reference', b.ref],
    ['Date & time', `${formatDate(b.date, { weekday: 'long', day: 'numeric', month: 'long' })}, ${formatTime(b.time)}`],
    ['Address', state.customer.address.line],
    ...(s.unit ? [['Quantity', unitLabel(s.id, b.quantity ?? 1)] as [string, string]] : []),
    ['Price', s.unit && (b.quantity ?? 1) > 1 ? `${formatPrice(b.price)} (${formatPrice(b.price / b.quantity!)} × ${b.quantity})` : `${formatPrice(b.price)} (${s.priceNote})`],
    ['Booked via', { seed: 'Earlier booking (demo history)', rebook: 'Smart rebooking', ai: 'Home assistant', direct: 'Service page' }[b.source]],
  ];

  return (
    <div className="animate-in flex flex-1 flex-col">
      <PageHeader title="Booking details" subtitle={b.ref} />
      <div className="flex-1 space-y-1">
        {flash && <div className="px-4 pt-3"><Notice tone="brand" icon={CheckCircle2}>{flash}</Notice></div>}
        <div className="flex gap-3 px-4 pt-4">
          <ServiceThumb serviceId={s.id} className="h-16 w-16" />
          <div>
            <h2 className="text-lg font-semibold">{s.name}</h2>
            <Badge tone={tone[b.status]}>{b.status[0]!.toUpperCase() + b.status.slice(1)}</Badge>
          </div>
        </div>
        <Section title="Professional">
          <Link to={`/professionals/${pro.id}`} className="flex items-center gap-3">
            <Avatar src={pro.photo} name={pro.name} size={44} />
            <div className="flex-1"><p className="font-semibold">{pro.name}</p><Rating value={pro.rating} /></div>
            <span className="text-sm font-semibold text-brand-600">Profile</span>
          </Link>
        </Section>
        <Section title="Your checklist">
          {b.checklist ? <ChecklistSummary checklist={b.checklist} /> : <p className="text-sm text-neutral-500">No tasks or instructions were added to this booking.</p>}
          <details className="mt-3 rounded-xl bg-neutral-50 px-3 py-2">
            <summary className="cursor-pointer text-sm font-semibold">What this service includes</summary>
            <div className="mt-2"><ScopeLists serviceId={s.id} compact /></div>
          </details>
        </Section>
        <dl className="divide-y divide-neutral-100 px-4">
          {rows.map(([k, v]) => (
            <div key={k} className="flex justify-between gap-4 py-3 text-sm"><dt className="text-neutral-500">{k}</dt><dd className="text-right">{v}</dd></div>
          ))}
          {b.details && <div className="py-3 text-sm"><dt className="text-neutral-500">Notes</dt><dd className="mt-1">{b.details}</dd></div>}
          {b.rating && <div className="flex justify-between py-3 text-sm"><dt className="text-neutral-500">Your rating</dt><dd>{'★'.repeat(b.rating)}</dd></div>}
        </dl>

        <div className="space-y-2 px-4 py-4">
          {b.status === 'upcoming' && (
            <>
              <div className="flex gap-2">
                <Button variant="secondary" className="flex-1" onClick={() => nav(`/bookings/${b.id}/reschedule`)}>Reschedule</Button>
                <Button variant="danger" className="flex-1" onClick={() => setCancelling(true)}>Cancel booking</Button>
              </div>
              <div className="mt-4 rounded-2xl border border-dashed border-neutral-300 p-3">
                <p className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-neutral-500 uppercase"><FlaskConical aria-hidden className="h-3.5 w-3.5" />Demo only</p>
                <p className="mt-1 text-sm text-neutral-600">Confirming a booking is not the same as completing the service. Use this to simulate the visit happening so the booking counts as completed.</p>
                <Button size="sm" variant="secondary" className="mt-2" onClick={() => completeSimulated(b.id)}>Simulate service completion</Button>
              </div>
            </>
          )}
          {b.status !== 'upcoming' && (
            <div className="flex gap-2">
              <Button className="flex-1" onClick={() => rebook(pro.id, s.id, 'booking_details')}>Book again</Button>
              {b.status === 'completed' && (
                <Button variant="secondary" className="flex-1" aria-pressed={saved} onClick={() => toggleSaved(pro.id)}>{saved ? 'Saved ✓' : 'Save professional'}</Button>
              )}
            </div>
          )}
          {b.status === 'cancelled' && <Notice icon={Info}>Cancelled bookings never count as repeat bookings in the product metrics.</Notice>}
        </div>
      </div>

      <Modal open={cancelling} title="Cancel this booking?" onClose={() => setCancelling(false)}>
        <p className="text-sm text-neutral-600">{s.name} with {pro.name} on {formatDate(b.date)}. Simulated — no fee in this demo.</p>
        <fieldset className="mt-3 space-y-2">
          <legend className="mb-1 text-sm font-semibold">Reason</legend>
          {REASONS.map((r) => (
            <label key={r} className={cx('flex items-center gap-2 rounded-xl border p-2.5 text-sm', reason === r ? 'border-ink' : 'border-neutral-200')}>
              <input type="radio" name="reason" value={r} checked={reason === r} onChange={() => setReason(r)} className="accent-ink" />{r}
            </label>
          ))}
        </fieldset>
        <div className="mt-4 flex gap-2">
          <Button variant="secondary" className="flex-1" onClick={() => setCancelling(false)}>Keep booking</Button>
          <Button variant="primary" className="flex-1 !bg-red-700" onClick={() => { cancel(b.id, reason); setCancelling(false); }}>Cancel booking</Button>
        </div>
      </Modal>
    </div>
  );
}
