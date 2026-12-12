import { useNavigate, useSearchParams } from 'react-router-dom';
import { CalendarX2 } from 'lucide-react';
import { useStore } from '../state/store';
import { useStartRebook } from '../state/flows';
import { BookingCard } from '../components/booking';
import { Button, EmptyState, PageHeader, cx } from '../components/ui';
import type { BookingStatus } from '../types';

const TABS: { id: BookingStatus; label: string }[] = [
  { id: 'upcoming', label: 'Upcoming' },
  { id: 'completed', label: 'Completed' },
  { id: 'cancelled', label: 'Cancelled' },
];

export function BookingsPage() {
  const { state, toggleSaved } = useStore();
  const rebook = useStartRebook();
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const tab = (TABS.find((t) => t.id === params.get('tab'))?.id ?? 'upcoming') as BookingStatus;
  const list = state.bookings
    .filter((b) => b.status === tab)
    .sort((a, b) => (tab === 'upcoming' ? 1 : -1) * (a.date + a.time).localeCompare(b.date + b.time));

  return (
    <div className="animate-in flex flex-1 flex-col">
      <PageHeader title="My bookings" back={false} />
      <div role="tablist" aria-label="Booking status" className="flex border-b border-neutral-200 px-4">
        {TABS.map((t) => {
          const n = state.bookings.filter((b) => b.status === t.id).length;
          return (
            <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => setParams({ tab: t.id }, { replace: true })}
              className={cx('-mb-px flex-1 border-b-2 py-3 text-sm font-medium', tab === t.id ? 'border-ink text-ink' : 'border-transparent text-neutral-500')}>
              {t.label} <span className="text-neutral-400">{n}</span>
            </button>
          );
        })}
      </div>
      <div role="tabpanel" className="space-y-3 p-4">
        {list.length === 0 ? (
          <EmptyState icon={CalendarX2} title={`No ${tab} bookings`} body={tab === 'upcoming' ? 'Book a trusted professional or describe a problem at home.' : undefined}
            action={tab === 'upcoming' ? <Button onClick={() => nav('/')}>Find a service</Button> : undefined} />
        ) : list.map((b) => (
          <BookingCard key={b.id} booking={b} actions={b.status === 'completed' ? (
            <>
              <Button size="sm" className="flex-1" onClick={() => rebook(b.proId, b.serviceId, 'bookings_completed')}>Book again</Button>
              <Button size="sm" variant="secondary" className="flex-1" onClick={() => toggleSaved(b.proId)} aria-pressed={state.savedProIds.includes(b.proId)}>
                {state.savedProIds.includes(b.proId) ? 'Saved ✓' : 'Save professional'}
              </Button>
            </>
          ) : undefined} />
        ))}
      </div>
    </div>
  );
}
