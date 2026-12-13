import { useNavigate, useSearchParams } from 'react-router-dom';
import { CheckCircle2 } from 'lucide-react';
import { useStore } from '../state/store';
import { BookingCard } from '../components/booking';
import { ChecklistSummary } from '../components/checklist';
import { Button, Notice } from '../components/ui';
import { formatPrice } from '../lib/date';
import { NotFoundPage } from './NotFound';

export function ConfirmationPage() {
  const [params] = useSearchParams();
  const { state } = useStore();
  const nav = useNavigate();
  const ids = (params.get('ids') ?? '').split(',').filter(Boolean);
  const bookings = state.bookings.filter((b) => ids.includes(b.id));
  if (!bookings.length) return <NotFoundPage title="Booking not found" body="This confirmation link has expired. Your bookings are in the Bookings tab." />;
  const total = bookings.reduce((n, b) => n + b.price, 0);

  return (
    <div className="animate-in flex flex-1 flex-col p-4">
      <div className="flex flex-col items-center pt-8 pb-6 text-center">
        <CheckCircle2 aria-hidden className="h-14 w-14 text-emerald-600" />
        <h1 className="mt-3 text-2xl font-semibold tracking-tight">{bookings.length > 1 ? `${bookings.length} bookings confirmed` : 'Booking confirmed'}</h1>
        <p className="mt-1 text-sm text-neutral-600">Estimated total {formatPrice(total)} · pay after the service (simulated)</p>
      </div>
      <ul className="space-y-3">{bookings.map((b) => (
        <li key={b.id}>
          <BookingCard booking={b} />
          {b.checklist && <div className="mt-1.5 rounded-xl bg-neutral-50 px-3 py-2.5"><p className="mb-1 text-xs font-semibold text-neutral-500">Shared with your professional</p><ChecklistSummary checklist={b.checklist} className="text-xs" /></div>}
        </li>
      ))}</ul>
      <div className="mt-4"><Notice>Your professional’s details and reminders would arrive by SMS in the real app. Nothing is sent in this demo.</Notice></div>
      <div className="mt-auto space-y-2 pt-6">
        <Button size="lg" onClick={() => nav('/bookings')}>View my bookings</Button>
        <Button size="lg" variant="secondary" onClick={() => nav('/')}>Back to Home</Button>
      </div>
    </div>
  );
}
