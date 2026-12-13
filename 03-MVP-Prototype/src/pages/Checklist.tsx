import { useEffect, useRef, useState } from 'react';
import { Navigate, useNavigate, useParams } from 'react-router-dom';
import { ArrowRightLeft, History, Star } from 'lucide-react';
import { useStore } from '../state/store';
import { useTrackOnce } from '../state/flows';
import { getCategory, getService } from '../data/catalogue';
import { cleanChecklist, emptyChecklist, MAX_INSTRUCTIONS, scopeSuggestions } from '../lib/checklist';
import { formatPrice } from '../lib/date';
import { track } from '../lib/analytics';
import { ScopeLists } from '../components/checklist';
import { Button, Notice, PageHeader, Section, StickyFooter, cx } from '../components/ui';
import type { ServiceChecklist } from '../types';

export function ChecklistPage() {
  const { key } = useParams();
  const { state, updateCartItem, addCartItem, forgetChecklist } = useStore();
  const nav = useNavigate();
  const cart = state.cart;
  const item = cart?.items.find((i) => i.key === key);
  const [draft, setDraft] = useState<ServiceChecklist>(() => item?.checklist ?? emptyChecklist());
  const [remember, setRemember] = useState(item?.rememberChecklist !== false);
  const [dismissed, setDismissed] = useState<string[]>(() => item?.scopeDismissed ?? []);
  const shown = useRef(new Set<string>());
  useTrackOnce('checklist_opened', { flowId: cart?.flowId, props: { serviceId: item?.serviceId ?? null, prefilled: !!item?.checklistPrefilled, source: cart?.source ?? null } }, !!item);

  const suggestions = item ? scopeSuggestions(item.serviceId, draft.instructions).filter((x) => !dismissed.includes(x.serviceId)) : [];
  const suggestionKey = suggestions.map((x) => x.serviceId).join(',');
  useEffect(() => {
    for (const x of suggestions) {
      if (shown.current.has(x.serviceId)) continue;
      shown.current.add(x.serviceId);
      track('out_of_scope_suggested', { flowId: cart?.flowId, props: { serviceId: item!.serviceId, suggestedServiceId: x.serviceId, via: 'instructions' } });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [suggestionKey]);

  if (!cart || !item) return <Navigate to={cart ? '/checkout' : '/'} replace />;
  const s = getService(item.serviceId);
  const options = getCategory(s.categoryId).preferences;
  const inCart = cart.items.map((i) => i.serviceId);
  const toggle = (list: string[], v: string) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);

  const addService = (serviceId: string, issue: string, via: 'instructions' | 'exclusion') => {
    if (inCart.includes(serviceId)) return;
    addCartItem({ serviceId, issue, details: issue });
    track('out_of_scope_service_added', { flowId: cart.flowId, props: { serviceId: s.id, addedServiceId: serviceId, via } });
  };

  const save = () => {
    const clean = cleanChecklist(s.id, draft);
    updateCartItem(item.key, { checklist: clean, checklistPrefilled: false, rememberChecklist: remember, scopeDismissed: dismissed });
    track('checklist_saved', {
      flowId: cart.flowId,
      props: {
        serviceId: s.id, priorities: clean.priorities.length, preferences: clean.preferences.length, hasInstructions: !!clean.instructions,
        wasPrefilled: !!item.checklistPrefilled, edited: JSON.stringify(clean) !== JSON.stringify(item.checklist ?? emptyChecklist()),
        remember, outOfScopeKeptAsNote: scopeSuggestions(s.id, clean.instructions).filter((x) => dismissed.includes(x.serviceId)).length,
      },
    });
    nav('/checkout', { replace: true });
  };

  const chip = (on: boolean) => cx('rounded-full border px-3 py-1.5 text-sm', on ? 'border-ink bg-ink text-white' : 'border-neutral-300 text-neutral-700');

  return (
    <div className="animate-in flex flex-1 flex-col">
      <PageHeader title="Service checklist" subtitle={s.name} />
      <div className="flex-1">
        {item.checklistPrefilled && (
          <div className="px-4 pt-4">
            <Notice tone="brand" icon={History}>
              Prefilled from your last {s.name.toLowerCase()} booking. Change anything that’s different this time.{' '}
              {state.checklistPrefs[s.id] && (
                <button type="button" className="font-semibold underline" onClick={() => { forgetChecklist(s.id); setDraft(emptyChecklist()); setRemember(false); }}>Start fresh</button>
              )}
            </Notice>
          </div>
        )}

        <Section title="Mark what matters most">
          <p className="-mt-1 mb-2 text-sm text-neutral-500">Tap the tasks you want the professional to focus on. Everything listed is included.</p>
          <ul className="space-y-2">
            {s.includes.map((task) => {
              const on = draft.priorities.includes(task);
              return (
                <li key={task}>
                  <button type="button" aria-pressed={on} onClick={() => setDraft({ ...draft, priorities: toggle(draft.priorities, task) })}
                    className={cx('flex w-full items-center gap-3 rounded-xl border p-3 text-left text-sm', on ? 'border-amber-400 bg-amber-50' : 'border-neutral-200')}>
                    <Star aria-hidden className={cx('h-5 w-5 shrink-0', on ? 'fill-amber-400 text-amber-500' : 'text-neutral-300')} />
                    <span className="flex-1">{task}</span>
                    <span className="text-xs text-neutral-500">{on ? 'Important' : 'Mark important'}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        </Section>

        <Section title="Not included">
          <p className="-mt-1 mb-2 text-sm text-neutral-500">Need one of these? Add the right service instead of asking the professional on the day.</p>
          <ScopeLists serviceId={s.id} hideIncludes addedIds={inCart} onAdd={(id, text) => addService(id, text, 'exclusion')} />
        </Section>

        <Section title="Preferences">
          <div className="flex flex-wrap gap-2">
            {options.map((p) => {
              const on = draft.preferences.includes(p);
              return <button key={p} type="button" aria-pressed={on} className={chip(on)} onClick={() => setDraft({ ...draft, preferences: toggle(draft.preferences, p) })}>{p}</button>;
            })}
          </div>
        </Section>

        <Section title="Special instructions">
          <label htmlFor="instructions" className="sr-only">Special instructions for {s.name}</label>
          <textarea id="instructions" rows={3} maxLength={MAX_INSTRUCTIONS} value={draft.instructions}
            onChange={(e) => setDraft({ ...draft, instructions: e.target.value })}
            placeholder="E.g. the shower glass has hard-water stains; the gate code is 1204"
            className="w-full resize-none rounded-xl border border-neutral-300 p-3 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100" />
          <p className="text-right text-xs text-neutral-400">{draft.instructions.length}/{MAX_INSTRUCTIONS}</p>
          {suggestions.length > 0 && (
            <ul className="mt-2 space-y-2" aria-label="Requests outside this service">
              {suggestions.map((x) => {
                const other = getService(x.serviceId);
                const added = inCart.includes(other.id);
                return (
                  <li key={x.serviceId} role="status" className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
                    <p className="flex gap-2"><ArrowRightLeft aria-hidden className="mt-0.5 h-4 w-4 shrink-0" />
                      <span>“{x.issue}” isn’t part of {s.name}. It needs <span className="font-semibold">{other.name}</span> (from {formatPrice(other.priceFrom)}), booked as its own visit.</span>
                    </p>
                    {added ? <p className="mt-2 font-semibold text-emerald-800">Added to this booking — pick a professional and slot in the summary.</p> : (
                      <div className="mt-2 flex gap-2">
                        <Button size="sm" onClick={() => addService(other.id, x.issue, 'instructions')}>Add {other.name}</Button>
                        <Button size="sm" variant="ghost" onClick={() => setDismissed([...dismissed, x.serviceId])}>Keep as a note</Button>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </Section>

        <div className="px-4 pb-6">
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} className="mt-0.5 h-4 w-4 accent-ink" />
            <span>Remember this for my next {s.name.toLowerCase()} booking<span className="block text-xs text-neutral-500">Saved when you confirm. You can edit it every time.</span></span>
          </label>
        </div>
      </div>
      <StickyFooter><Button size="lg" onClick={save}>Save checklist</Button></StickyFooter>
    </div>
  );
}
