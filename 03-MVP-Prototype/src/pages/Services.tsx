import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { CheckCircle2, ChevronRight, Clock, Info } from 'lucide-react';
import { useStore } from '../state/store';
import { categories, services, servicesIn } from '../data/catalogue';
import { eligiblePros, previousProIds, takenBy } from '../lib/availability';
import { formatDuration, formatPrice } from '../lib/date';
import { ProRow, ServiceThumb } from '../components/booking';
import { Button, CATEGORY_ICONS, Img, Notice, PageHeader, Section, StickyFooter } from '../components/ui';
import { NotFoundPage } from './NotFound';

export function CategoryPage() {
  const { id } = useParams();
  const cat = categories.find((c) => c.id === id);
  if (!cat) return <NotFoundPage />;
  return (
    <div className="animate-in">
      <PageHeader title={cat.name} />
      <ul className="divide-y divide-neutral-100 px-4">
        {servicesIn(cat.id).map((s) => (
          <li key={s.id}>
            <Link to={`/services/${s.id}`} className="flex items-center gap-3 py-4">
              <ServiceThumb serviceId={s.id} className="h-16 w-16" />
              <div className="min-w-0 flex-1">
                <p className="font-semibold">{s.name}</p>
                <p className="line-clamp-2 text-sm text-neutral-600">{s.description}</p>
                <p className="mt-1 text-xs text-neutral-500">From {formatPrice(s.priceFrom)} · {formatDuration(s.durationMins)}</p>
              </div>
              <ChevronRight aria-hidden className="h-5 w-5 text-neutral-400" />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ServiceDetailsPage() {
  const { id } = useParams();
  const s = services.find((x) => x.id === id);
  const { state, startCart } = useStore();
  const nav = useNavigate();
  // Opened from a booking in progress: review only, so the current cart isn't replaced.
  const reviewOnly = !!(useLocation().state as { reviewOnly?: boolean } | null)?.reviewOnly;
  if (!s) return <NotFoundPage />;
  const prev = previousProIds(state.bookings);
  const taken = takenBy(state.bookings);
  const pros = eligiblePros(s.id).sort((a, b) => Number(prev.has(b.id)) - Number(prev.has(a.id)));

  const book = () => {
    const cart = startCart('direct', [{ serviceId: s.id, details: '' }]);
    nav(`/book/${cart.items[0]!.key}/professional`);
  };

  return (
    <div className="animate-in flex flex-1 flex-col">
      <PageHeader title={s.name} />
      <div className="flex-1">
        <Img src={s.image} alt={s.name} icon={CATEGORY_ICONS[s.categoryId]} className="aspect-[16/9] w-full" />
        <div className="px-4 pt-4">
          <h2 className="text-xl font-semibold">{s.name}</h2>
          <p className="mt-1 text-sm text-neutral-600">{s.description}</p>
          <p className="mt-3 flex items-center gap-3 text-sm">
            <span className="font-semibold">From {formatPrice(s.priceFrom)}</span>
            <span className="text-neutral-500">{s.priceNote}</span>
          </p>
          <p className="mt-1 flex items-center gap-1 text-sm text-neutral-600"><Clock aria-hidden className="h-4 w-4" />{formatDuration(s.durationMins)}</p>
          {s.inspection && (
            <div className="mt-3"><Notice icon={Info}>This is an inspection visit. The professional confirms the cause on site and quotes before any repair — nothing extra is charged without your approval.</Notice></div>
          )}
        </div>
        <Section title="What’s included">
          <ul className="space-y-2">
            {s.includes.map((i) => <li key={i} className="flex gap-2 text-sm"><CheckCircle2 aria-hidden className="h-4 w-4 shrink-0 text-emerald-600" />{i}</li>)}
          </ul>
        </Section>
        <Section title="Helps with">
          <div className="flex flex-wrap gap-2">{s.problems.map((p) => <span key={p} className="rounded-full bg-neutral-100 px-3 py-1 text-xs">{p}</span>)}</div>
        </Section>
        <Section title="Professionals for this service">
          <div className="space-y-3">
            {pros.map((p) => <ProRow key={p.id} pro={p} taken={taken} previouslyBooked={prev.has(p.id)} />)}
          </div>
        </Section>
      </div>
      <StickyFooter>{reviewOnly
        ? <Button size="lg" variant="secondary" onClick={() => nav(-1)}>Back</Button>
        : <Button size="lg" onClick={book}>Book this service · from {formatPrice(s.priceFrom)}</Button>}</StickyFooter>
    </div>
  );
}
