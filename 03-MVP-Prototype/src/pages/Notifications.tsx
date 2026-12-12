import { Link } from 'react-router-dom';
import { BellOff, BellRing, CalendarClock } from 'lucide-react';
import { useStore } from '../state/store';
import { getPro } from '../data/seed';
import { getService } from '../data/catalogue';
import { nextAvailable, takenBy } from '../lib/availability';
import { formatDate, formatTime } from '../lib/date';
import { EmptyState, PageHeader } from '../components/ui';

export function NotificationsPage() {
  const { state } = useStore();
  const taken = takenBy(state.bookings);
  const upcoming = state.bookings.filter((b) => b.status === 'upcoming').sort((a, b) => (a.date + a.time).localeCompare(b.date + b.time));
  const empty = !upcoming.length && !state.notifyRequests.length;
  return (
    <div className="animate-in">
      <PageHeader title="Notifications" subtitle="Simulated — nothing is sent" />
      {empty ? <EmptyState icon={BellOff} title="You’re all caught up" /> : (
        <ul className="divide-y divide-neutral-100 px-4">
          {state.notifyRequests.map((n) => {
            const pro = getPro(n.proId);
            const next = nextAvailable(pro, taken);
            return (
              <li key={n.proId}>
                <Link to={`/professionals/${pro.id}#availability`} className="flex gap-3 py-4 text-sm">
                  <BellRing aria-hidden className="mt-0.5 h-5 w-5 text-brand-500" />
                  <span>We’ll alert you when <strong>{pro.name}</strong> opens slots for {getService(n.serviceId).name.toLowerCase()}.
                    {next && <span className="block text-neutral-500">Currently next available {formatDate(next.date)}, {formatTime(next.time)}.</span>}</span>
                </Link>
              </li>
            );
          })}
          {upcoming.map((b) => (
            <li key={b.id}>
              <Link to={`/bookings/${b.id}`} className="flex gap-3 py-4 text-sm">
                <CalendarClock aria-hidden className="mt-0.5 h-5 w-5 text-neutral-600" />
                <span>Reminder: <strong>{getService(b.serviceId).name}</strong> with {getPro(b.proId).name} on {formatDate(b.date)} at {formatTime(b.time)}.</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
