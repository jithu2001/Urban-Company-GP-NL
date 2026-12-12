import { useMemo, useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Bell, CalendarClock, ChevronDown, MapPin, Search, Sparkles, UserCircle2 } from 'lucide-react';
import { useStore } from '../state/store';
import { useStartRebook, useTrackOnce } from '../state/flows';
import { categories, getService } from '../data/catalogue';
import { getPro, professionals } from '../data/seed';
import { previousProIds, takenBy } from '../lib/availability';
import { daysBetween, formatDate, formatTime, today } from '../lib/date';
import { track } from '../lib/analytics';
import { validateDescription } from '../lib/assistant';
import { ProCard, ServiceThumb } from '../components/booking';
import { Button, CATEGORY_ICONS, Img, IconButton, Section, TextLink } from '../components/ui';

export function Wordmark() {
  return (
    <span className="inline-flex items-center gap-2" aria-label="My Home">
      <span aria-hidden className="flex h-8 w-8 items-center justify-center rounded-lg bg-ink text-[13px] font-bold text-white">MH</span>
      <span className="text-[17px] font-bold tracking-tight">My Home</span>
    </span>
  );
}

export function HomePage() {
  const { state, toggleSaved } = useStore();
  const nav = useNavigate();
  const rebook = useStartRebook();
  useTrackOnce('home_viewed');

  const [text, setText] = useState('');
  const [error, setError] = useState<string | null>(null);
  const opened = useRef(false);

  const prev = previousProIds(state.bookings);
  const taken = takenBy(state.bookings);
  const trusted = professionals.filter((p) => prev.has(p.id) || state.savedProIds.includes(p.id));
  // Most recent completed booking per service.
  const bookAgain = useMemo(() => {
    const seen = new Set<string>();
    return state.bookings
      .filter((b) => b.status === 'completed' && b.kind === 'standard')
      .sort((a, b) => b.date.localeCompare(a.date))
      .filter((b) => (seen.has(b.serviceId) ? false : (seen.add(b.serviceId), true)));
  }, [state.bookings]);
  const upcoming = state.bookings.filter((b) => b.status === 'upcoming').sort((a, b) => (a.date + a.time).localeCompare(b.date + b.time))[0];

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const err = validateDescription(text);
    if (err) return setError(err);
    nav('/assistant', { state: { text, autoSubmit: true } });
  };

  const onFocus = () => {
    if (opened.current) return;
    opened.current = true;
    track('ai_assistant_opened', { props: { entry: 'home' } });
  };

  return (
    <div className="animate-in">
      <header className="flex items-center justify-between px-4 pt-3">
        <Wordmark />
        <div className="flex items-center">
          <IconButton label={`Notifications${state.notifyRequests.length ? ` (${state.notifyRequests.length})` : ''}`} onClick={() => nav('/notifications')} className="relative">
            <Bell aria-hidden className="h-5 w-5" />
            {(state.notifyRequests.length > 0 || upcoming) && <span aria-hidden className="absolute top-2 right-2.5 h-2 w-2 rounded-full bg-brand-500" />}
          </IconButton>
          <IconButton label="Profile" onClick={() => nav('/profile')}><UserCircle2 aria-hidden className="h-6 w-6" /></IconButton>
        </div>
      </header>
      <Link to="/profile" className="flex items-center gap-1 px-4 pt-1 text-sm text-neutral-600">
        <MapPin aria-hidden className="h-4 w-4 text-ink" />
        <span className="font-semibold text-ink">{state.customer.address.label}</span>
        <span className="truncate">· Whitefield, {state.customer.city}</span>
        <ChevronDown aria-hidden className="h-4 w-4 shrink-0" />
      </Link>

      {/* AI Home Assistant */}
      <section aria-labelledby="assist-h" className="mx-4 mt-4 rounded-2xl border border-brand-100 bg-brand-50/60 p-4">
        <div className="mb-1 flex items-center gap-1.5 text-xs font-semibold tracking-wide text-brand-600 uppercase">
          <Sparkles aria-hidden className="h-3.5 w-3.5" /> Home assistant
        </div>
        <h1 id="assist-h" className="text-xl font-semibold tracking-tight">What can we help you with today?</h1>
        <p className="mt-1 text-sm text-neutral-600">Tell us what needs attention at home. We’ll find the right services for you.</p>
        <form onSubmit={submit} className="mt-3" noValidate>
          <label htmlFor="home-issue" className="sr-only">Describe what needs attention at home</label>
          <textarea id="home-issue" rows={3} value={text} onFocus={onFocus}
            onChange={(e) => { setText(e.target.value); setError(null); }}
            placeholder="My AC isn't cooling, the kitchen tap is leaking and my sofa needs cleaning..."
            aria-invalid={!!error} aria-describedby={error ? 'home-issue-err' : undefined}
            className="w-full resize-none rounded-xl border border-neutral-300 bg-white p-3 text-[15px] placeholder:text-neutral-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100" />
          {error && <p id="home-issue-err" role="alert" className="mt-1 text-sm text-red-700">{error}</p>}
          <Button type="submit" variant="brand" size="lg" className="mt-2"><Search aria-hidden className="h-4 w-4" />Find services</Button>
        </form>
      </section>

      {upcoming && (
        <Link to={`/bookings/${upcoming.id}`} className="mx-4 mt-4 flex items-center gap-3 rounded-2xl border border-neutral-200 p-3">
          <CalendarClock aria-hidden className="h-5 w-5 text-brand-500" />
          <div className="min-w-0 flex-1 text-sm">
            <p className="font-semibold">Upcoming: {getService(upcoming.serviceId).name}</p>
            <p className="text-neutral-600">{formatDate(upcoming.date)} · {formatTime(upcoming.time)} · {getPro(upcoming.proId).name}</p>
          </div>
        </Link>
      )}

      <Section title="Your trusted professionals" action={<TextLink to="/professionals">See all</TextLink>}>
        <div className="no-scrollbar -mx-4 flex snap-x gap-3 overflow-x-auto px-4 pb-1">
          {trusted.map((p) => (
            <ProCard key={p.id} pro={p} taken={taken} saved={state.savedProIds.includes(p.id)} previouslyBooked={prev.has(p.id)}
              onToggleSave={() => toggleSaved(p.id)} onBook={() => rebook(p.id, undefined, 'home_trusted_card')} />
          ))}
        </div>
      </Section>

      <Section title="Book again">
        <ul className="space-y-3">
          {bookAgain.map((b) => {
            const s = getService(b.serviceId);
            const pro = getPro(b.proId);
            return (
              <li key={b.id} className="flex items-center gap-3">
                <ServiceThumb serviceId={s.id} />
                <div className="min-w-0 flex-1">
                  <Link to={`/services/${s.id}`} className="block truncate font-medium">{s.name}</Link>
                  <p className="truncate text-xs text-neutral-500">with {pro.name} · {daysBetween(b.date, today())} days ago</p>
                </div>
                <Button size="sm" variant="secondary" onClick={() => rebook(pro.id, s.id, 'home_book_again')} aria-label={`Book ${s.name} again with ${pro.name}`}>Rebook</Button>
              </li>
            );
          })}
        </ul>
      </Section>

      <Section title="Explore services">
        <ul className="grid grid-cols-4 gap-x-2 gap-y-4">
          {categories.map((c) => (
            <li key={c.id}>
              <Link to={`/category/${c.id}`} className="flex flex-col items-center gap-1.5 text-center">
                <Img src={c.image} alt="" icon={CATEGORY_ICONS[c.id]} className="aspect-square w-full rounded-xl" />
                <span className="text-[11px] leading-tight font-medium">{c.name}</span>
              </Link>
            </li>
          ))}
        </ul>
      </Section>

      <p className="px-4 pt-2 pb-6 text-center text-xs text-neutral-400">
        Unofficial product concept · All people, prices and availability are simulated demo data. <Link to="/about" className="underline">About</Link>
      </p>
    </div>
  );
}
