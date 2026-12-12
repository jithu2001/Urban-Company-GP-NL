import { Link } from 'react-router-dom';
import { CalendarClock, ChevronRight, History } from 'lucide-react';
import type { Booking, Professional } from '../types';
import { getCategory, getService } from '../data/catalogue';
import { getPro } from '../data/seed';
import { availableSlots, bookableDates, isUnavailableSoon, nextAvailable, type Taken } from '../lib/availability';
import { formatDate, formatPrice, formatTime, parseDate } from '../lib/date';
import { Avatar, Badge, Button, CATEGORY_ICONS, Img, Rating, SaveButton, cx } from './ui';

export function NextSlot({ pro, taken }: { pro: Professional; taken: Taken[] }) {
  const next = nextAvailable(pro, taken);
  if (!next) return <span className="text-xs text-red-700">No slots in the next 2 weeks</span>;
  const soon = !isUnavailableSoon(pro, taken);
  return (
    <span className={cx('inline-flex items-center gap-1 text-xs', soon ? 'text-emerald-700' : 'text-amber-800')}>
      <CalendarClock aria-hidden className="h-3.5 w-3.5" />
      {soon ? 'Next' : 'On leave · next'}: {formatDate(next.date)}, {formatTime(next.time)}
    </span>
  );
}

/** Compact card for the horizontal Trusted Professionals rail on Home. */
export function ProCard({ pro, saved, previouslyBooked, taken, onToggleSave, onBook }: {
  pro: Professional; saved: boolean; previouslyBooked: boolean; taken: Taken[]; onToggleSave: () => void; onBook: () => void;
}) {
  return (
    <article className="relative flex w-60 shrink-0 snap-start flex-col rounded-2xl border border-neutral-200 p-3">
      <div className="absolute top-1.5 right-1.5"><SaveButton saved={saved} onToggle={onToggleSave} name={pro.name} /></div>
      <Link to={`/professionals/${pro.id}`} className="flex items-center gap-3 pr-8">
        <Avatar src={pro.photo} name={pro.name} size={52} />
        <div className="min-w-0">
          <h3 className="truncate font-semibold">{pro.name}</h3>
          <p className="truncate text-xs text-neutral-500">{getCategory(pro.categoryId).name}</p>
          <Rating value={pro.rating} />
        </div>
      </Link>
      <div className="mt-3 flex flex-wrap gap-1.5">
        {previouslyBooked && <Badge tone="brand"><History aria-hidden className="h-3 w-3" />Previously booked</Badge>}
        {saved && !previouslyBooked && <Badge>Saved</Badge>}
      </div>
      <div className="mt-2 min-h-5"><NextSlot pro={pro} taken={taken} /></div>
      <Button size="sm" className="mt-3" onClick={onBook} aria-label={`Book again with ${pro.name}`}>Book again</Button>
    </article>
  );
}

/** Full-width row used in lists (directory, saved, selection). */
export function ProRow({ pro, saved, previouslyBooked, taken, onToggleSave, children }: {
  pro: Professional; saved?: boolean; previouslyBooked?: boolean; taken: Taken[]; onToggleSave?: () => void; children?: React.ReactNode;
}) {
  return (
    <article className="rounded-2xl border border-neutral-200 p-3">
      <div className="flex items-start gap-3">
        <Link to={`/professionals/${pro.id}`} className="flex min-w-0 flex-1 gap-3">
          <Avatar src={pro.photo} name={pro.name} size={52} />
          <div className="min-w-0">
            <h3 className="font-semibold">{pro.name}</h3>
            <p className="text-xs text-neutral-500">{getCategory(pro.categoryId).name} · {pro.experienceYears} yrs exp</p>
            <div className="mt-0.5 flex flex-wrap items-center gap-2">
              <Rating value={pro.rating} count={pro.ratingCount} />
              {previouslyBooked && <Badge tone="brand">Previously booked</Badge>}
            </div>
            <div className="mt-1"><NextSlot pro={pro} taken={taken} /></div>
          </div>
        </Link>
        {onToggleSave && <SaveButton saved={!!saved} onToggle={onToggleSave} name={pro.name} />}
      </div>
      {children && <div className="mt-3 flex gap-2">{children}</div>}
    </article>
  );
}

export function ServiceThumb({ serviceId, className = 'h-14 w-14' }: { serviceId: string; className?: string }) {
  const s = getService(serviceId);
  return <Img src={s.image} alt={s.name} icon={CATEGORY_ICONS[s.categoryId]} className={cx('shrink-0 rounded-xl', className)} />;
}

/** Date strip + time grid. Only bookable slots are rendered as selectable. */
export function SlotPicker({ pro, taken, date, time, onDate, onTime }: {
  pro: Professional; taken: Taken[]; date?: string; time?: string; onDate: (d: string) => void; onTime: (t: string) => void;
}) {
  const dates = bookableDates();
  const slots = date ? availableSlots(pro, date, taken) : [];
  return (
    <div>
      <h3 className="mb-2 text-sm font-semibold">Select date</h3>
      <div role="radiogroup" aria-label="Date" className="no-scrollbar -mx-4 flex snap-x gap-2 overflow-x-auto px-4 pb-1">
        {dates.map((d) => {
          const free = availableSlots(pro, d, taken).length;
          const selected = d === date;
          const dt = parseDate(d);
          return (
            <button key={d} type="button" role="radio" aria-checked={selected} disabled={!free}
              aria-label={`${formatDate(d, { weekday: 'long', day: 'numeric', month: 'long' })}${free ? '' : ', unavailable'}`}
              onClick={() => onDate(d)}
              className={cx('flex w-14 shrink-0 snap-start flex-col items-center rounded-xl border py-2 text-xs transition-colors',
                selected ? 'border-ink bg-ink text-white' : 'border-neutral-200',
                !free && 'cursor-not-allowed border-dashed bg-neutral-50 text-neutral-400 line-through')}>
              <span>{dt.toLocaleDateString('en-IN', { weekday: 'short' })}</span>
              <span className="text-base font-semibold">{dt.getDate()}</span>
            </button>
          );
        })}
      </div>
      <h3 className="mt-5 mb-2 text-sm font-semibold">Select time</h3>
      {!date ? (
        <p className="text-sm text-neutral-500">Pick a date to see {pro.name.split(' ')[0]}’s open slots.</p>
      ) : (
        <div role="radiogroup" aria-label="Time" className="grid grid-cols-3 gap-2">
          {slots.map((t) => (
            <button key={t} type="button" role="radio" aria-checked={t === time} onClick={() => onTime(t)}
              className={cx('rounded-xl border py-2.5 text-sm font-medium', t === time ? 'border-ink bg-ink text-white' : 'border-neutral-200 hover:border-neutral-400')}>
              {formatTime(t)}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

const STATUS_TONE = { upcoming: 'brand', completed: 'green', cancelled: 'red' } as const;

export function BookingCard({ booking, actions }: { booking: Booking; actions?: React.ReactNode }) {
  const s = getService(booking.serviceId);
  const pro = getPro(booking.proId);
  return (
    <article className="rounded-2xl border border-neutral-200 p-3">
      <Link to={`/bookings/${booking.id}`} className="flex gap-3" aria-label={`View details for ${s.name} on ${formatDate(booking.date)}`}>
        <ServiceThumb serviceId={s.id} />
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <h3 className="font-semibold leading-snug">{s.name}</h3>
            <Badge tone={STATUS_TONE[booking.status]}>{booking.status[0]!.toUpperCase() + booking.status.slice(1)}</Badge>
          </div>
          <p className="text-sm text-neutral-600">with {pro.name}</p>
          <p className="text-sm text-neutral-600">{formatDate(booking.date)} · {formatTime(booking.time)}</p>
          <p className="mt-1 flex items-center justify-between text-xs text-neutral-500">
            <span>{booking.ref} · {formatPrice(booking.price)}</span>
            <span className="inline-flex items-center font-semibold text-brand-600">View details<ChevronRight aria-hidden className="h-4 w-4" /></span>
          </p>
        </div>
      </Link>
      {actions && <div className="mt-3 flex gap-2 border-t border-neutral-100 pt-3">{actions}</div>}
    </article>
  );
}
