import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Users } from 'lucide-react';
import { useStore } from '../state/store';
import { useStartRebook } from '../state/flows';
import { professionals } from '../data/seed';
import { getCategory } from '../data/catalogue';
import { previousProIds, takenBy } from '../lib/availability';
import { ProRow } from '../components/booking';
import { Button, EmptyState, PageHeader, cx } from '../components/ui';
import type { CategoryId } from '../types';
import { useNavigate } from 'react-router-dom';

type Segment = 'all' | 'previous' | 'saved';

export function ProfessionalsPage() {
  const { state, toggleSaved } = useStore();
  const rebook = useStartRebook();
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const [segment, setSegment] = useState<Segment>('all');
  const category = params.get('category') as CategoryId | null;

  const prev = previousProIds(state.bookings);
  const taken = takenBy(state.bookings);
  const trusted = professionals.filter((p) => prev.has(p.id) || state.savedProIds.includes(p.id));
  const cats = [...new Set(trusted.map((p) => p.categoryId))];
  const list = trusted
    .filter((p) => (segment === 'previous' ? prev.has(p.id) : segment === 'saved' ? state.savedProIds.includes(p.id) : true))
    .filter((p) => !category || p.categoryId === category);

  const chip = (active: boolean) => cx('shrink-0 rounded-full border px-3 py-1.5 text-sm', active ? 'border-ink bg-ink text-white' : 'border-neutral-300');

  return (
    <div className="animate-in">
      <PageHeader title="Trusted professionals" subtitle="People you’ve booked or saved" />
      <div className="px-4 pt-3">
        <div role="tablist" aria-label="Show" className="grid grid-cols-3 rounded-xl bg-neutral-100 p-1 text-sm">
          {([['all', 'All'], ['previous', 'Previously booked'], ['saved', 'Saved']] as const).map(([k, label]) => (
            <button key={k} role="tab" aria-selected={segment === k} onClick={() => setSegment(k)}
              className={cx('rounded-lg py-1.5 font-medium', segment === k ? 'bg-white shadow-sm' : 'text-neutral-600')}>{label}</button>
          ))}
        </div>
        <div className="no-scrollbar -mx-4 mt-3 flex gap-2 overflow-x-auto px-4" aria-label="Filter by service category">
          <button className={chip(!category)} aria-pressed={!category} onClick={() => setParams({})}>All categories</button>
          {cats.map((c) => (
            <button key={c} className={chip(category === c)} aria-pressed={category === c} onClick={() => setParams({ category: c })}>{getCategory(c).name}</button>
          ))}
        </div>
      </div>
      <div className="space-y-3 p-4">
        {list.length === 0 ? (
          <EmptyState icon={Users} title="No professionals here yet" body="Save a professional or complete a booking and they’ll appear here." />
        ) : list.map((p) => (
          <ProRow key={p.id} pro={p} taken={taken} saved={state.savedProIds.includes(p.id)} previouslyBooked={prev.has(p.id)} onToggleSave={() => toggleSaved(p.id)}>
            <Button size="sm" variant="secondary" className="flex-1" onClick={() => nav(`/professionals/${p.id}#availability`)}>View availability</Button>
            <Button size="sm" className="flex-1" onClick={() => rebook(p.id, undefined, 'directory')}>Book again</Button>
          </ProRow>
        ))}
      </div>
    </div>
  );
}
