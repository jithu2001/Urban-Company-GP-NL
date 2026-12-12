import { useNavigate } from 'react-router-dom';
import { Heart } from 'lucide-react';
import { useStore } from '../state/store';
import { useStartRebook } from '../state/flows';
import { professionals } from '../data/seed';
import { previousProIds, takenBy } from '../lib/availability';
import { ProRow } from '../components/booking';
import { Button, EmptyState, PageHeader, Section, TextLink } from '../components/ui';
import type { Professional } from '../types';

export function SavedPage() {
  const { state, toggleSaved } = useStore();
  const rebook = useStartRebook();
  const nav = useNavigate();
  const prev = previousProIds(state.bookings);
  const taken = takenBy(state.bookings);
  const favourites = professionals.filter((p) => state.savedProIds.includes(p.id));
  const trusted = professionals.filter((p) => prev.has(p.id) && !state.savedProIds.includes(p.id));

  const row = (p: Professional) => (
    <ProRow key={p.id} pro={p} taken={taken} saved={state.savedProIds.includes(p.id)} previouslyBooked={prev.has(p.id)} onToggleSave={() => toggleSaved(p.id)}>
      <Button size="sm" variant="secondary" className="flex-1" onClick={() => nav(`/professionals/${p.id}#availability`)}>View availability</Button>
      <Button size="sm" className="flex-1" onClick={() => rebook(p.id, undefined, 'saved')}>Book again</Button>
    </ProRow>
  );

  return (
    <div className="animate-in">
      <PageHeader title="Saved" back={false} right={<span className="pr-2"><TextLink to="/professionals">All trusted</TextLink></span>} />
      <Section title="Favourite professionals">
        {favourites.length ? <div className="space-y-3">{favourites.map(row)}</div> : (
          <EmptyState icon={Heart} title="No favourites yet" body="Tap the heart on a professional to keep them here." />
        )}
      </Section>
      <Section title="Previously booked">
        {trusted.length ? <div className="space-y-3">{trusted.map(row)}</div> : <p className="text-sm text-neutral-500">Everyone you’ve booked is already in your favourites.</p>}
      </Section>
    </div>
  );
}
