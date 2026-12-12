import { useState } from 'react';
import { useParams } from 'react-router-dom';
import { BadgeCheck, CalendarX2, Languages } from 'lucide-react';
import { useStore } from '../state/store';
import { useStartRebook, useTrackOnce } from '../state/flows';
import { professionals } from '../data/seed';
import { getCategory, getService } from '../data/catalogue';
import { availableSlots, bookableDates, nextAvailable, previousProIds, takenBy } from '../lib/availability';
import { formatDate, formatPrice, formatTime } from '../lib/date';
import { ServiceThumb } from '../components/booking';
import { Avatar, Badge, Button, Modal, Notice, PageHeader, Rating, SaveButton, Section, StickyFooter, cx } from '../components/ui';
import { NotFoundPage } from './NotFound';

export function ProfessionalProfilePage() {
  const { id } = useParams();
  const pro = professionals.find((p) => p.id === id);
  const { state, toggleSaved } = useStore();
  const rebook = useStartRebook();
  const [picking, setPicking] = useState(false);
  useTrackOnce('trusted_professional_viewed', { props: { proId: id ?? '', previouslyBooked: previousProIds(state.bookings).has(id ?? '') } }, !!pro);

  if (!pro) return <NotFoundPage />;
  const taken = takenBy(state.bookings);
  const history = state.bookings.filter((b) => b.proId === pro.id).sort((a, b) => b.date.localeCompare(a.date));
  const saved = state.savedProIds.includes(pro.id);
  const prev = previousProIds(state.bookings).has(pro.id);
  const next = nextAvailable(pro, taken);
  const week = bookableDates().slice(0, 7);
  const lastServiceId = history.find((b) => b.status === 'completed')?.serviceId;
  const ordered = [...pro.serviceIds].sort((a, b) => Number(b === lastServiceId) - Number(a === lastServiceId));

  return (
    <div className="animate-in flex flex-1 flex-col">
      <PageHeader title={pro.name} right={<SaveButton saved={saved} onToggle={() => toggleSaved(pro.id)} name={pro.name} />} />
      <div className="flex-1">
        <div className="flex items-center gap-4 px-4 pt-5">
          <Avatar src={pro.photo} name={pro.name} size={76} />
          <div>
            <h2 className="text-xl font-semibold">{pro.name}</h2>
            <p className="text-sm text-neutral-600">{getCategory(pro.categoryId).name}</p>
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <Rating value={pro.rating} count={pro.ratingCount} />
              {prev && <Badge tone="brand">Previously booked</Badge>}
            </div>
          </div>
        </div>
        <dl className="mx-4 mt-4 grid grid-cols-3 divide-x divide-neutral-200 rounded-2xl border border-neutral-200 py-3 text-center">
          <div><dt className="text-xs text-neutral-500">Experience</dt><dd className="font-semibold">{pro.experienceYears} yrs</dd></div>
          <div><dt className="text-xs text-neutral-500">Services done</dt><dd className="font-semibold">{pro.jobsCompleted.toLocaleString('en-IN')}</dd></div>
          <div><dt className="text-xs text-neutral-500">With you</dt><dd className="font-semibold">{history.filter((b) => b.status === 'completed').length}</dd></div>
        </dl>
        <p className="mt-3 flex items-center gap-1.5 px-4 text-sm text-neutral-600"><Languages aria-hidden className="h-4 w-4" />Speaks {pro.languages.join(', ')}</p>
        <p className="mt-1 flex items-center gap-1.5 px-4 text-sm text-neutral-600"><BadgeCheck aria-hidden className="h-4 w-4" />Background-verified · Bengaluru</p>

        <div id="availability" className="scroll-mt-14">
          <Section title="Availability (next 7 days)">
            {!next || !week.includes(next.date) ? (
              <Notice tone="amber" icon={CalendarX2}>
                {pro.name.split(' ')[0]} has no open slots this week.{next ? ` Next available ${formatDate(next.date)} at ${formatTime(next.time)}.` : ''}
              </Notice>
            ) : null}
            <ul className="mt-3 space-y-2">
              {week.map((d) => {
                const slots = availableSlots(pro, d, taken);
                return (
                  <li key={d} className="flex items-baseline gap-3 text-sm">
                    <span className="w-24 shrink-0 font-medium">{formatDate(d)}</span>
                    <span className={cx(slots.length ? 'text-neutral-700' : 'text-neutral-400')}>
                      {slots.length ? slots.map(formatTime).join(' · ') : 'Not available'}
                    </span>
                  </li>
                );
              })}
            </ul>
          </Section>
        </div>

        <Section title="Services offered">
          <ul className="space-y-3">
            {ordered.map((sid) => {
              const s = getService(sid);
              return (
                <li key={sid} className="flex items-center gap-3">
                  <ServiceThumb serviceId={sid} className="h-12 w-12" />
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">{s.name}</p>
                    <p className="text-xs text-neutral-500">From {formatPrice(s.priceFrom)} · {s.priceNote}</p>
                  </div>
                  {sid === lastServiceId && <Badge tone="brand">Last booked</Badge>}
                </li>
              );
            })}
          </ul>
        </Section>

        <Section title="Your history together">
          {history.length === 0 ? <p className="text-sm text-neutral-500">You haven’t booked {pro.name.split(' ')[0]} yet.</p> : (
            <ul className="space-y-3">
              {history.map((b) => (
                <li key={b.id} className="rounded-xl bg-neutral-50 p-3 text-sm">
                  <div className="flex justify-between gap-2">
                    <span className="font-medium">{getService(b.serviceId).name}</span>
                    <span className="text-neutral-500">{formatDate(b.date, { day: 'numeric', month: 'short', year: 'numeric' })}</span>
                  </div>
                  <p className="mt-1 text-neutral-600">{b.details || 'No notes'}</p>
                  <p className="mt-1 text-xs text-neutral-500">{formatPrice(b.price)} · {b.status}{b.rating ? ` · You rated ${b.rating}★` : ''}</p>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>
      <StickyFooter>
        <Button size="lg" onClick={() => setPicking(true)}>Book again with {pro.name.split(' ')[0]}</Button>
      </StickyFooter>

      <Modal open={picking} title="Choose a service" onClose={() => setPicking(false)}>
        <ul className="space-y-2">
          {ordered.map((sid) => {
            const s = getService(sid);
            return (
              <li key={sid}>
                <button type="button" onClick={() => rebook(pro.id, sid, 'profile')}
                  className="flex w-full items-center gap-3 rounded-xl border border-neutral-200 p-3 text-left hover:border-neutral-400">
                  <ServiceThumb serviceId={sid} className="h-11 w-11" />
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium">{s.name}</span>
                    <span className="block text-xs text-neutral-500">From {formatPrice(s.priceFrom)}{sid === lastServiceId ? ' · your last booking — details will be prefilled' : ''}</span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      </Modal>
    </div>
  );
}
