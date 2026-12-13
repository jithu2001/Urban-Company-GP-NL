import { useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { AlertTriangle, Bot, CheckCircle2, Clock, Pencil, Plus, Trash2, Ban, ListChecks, Undo2, CircleSlash } from 'lucide-react';
import { useStore } from '../state/store';
import { categories, getService, linePrice, servicesIn } from '../data/catalogue';
import { ScopeLists, QuantityStepper } from '../components/checklist';
import { previousProsFor } from '../lib/availability';
import { reasonFor } from '../lib/matcher';
import { track } from '../lib/analytics';
import { formatDuration, formatPrice } from '../lib/date';
import { ServiceThumb } from '../components/booking';
import { Badge, Button, EmptyState, Modal, Notice, PageHeader, StickyFooter, cx } from '../components/ui';
import type { AssistantSession, CartItem, Recommendation } from '../types';

export function RecommendationsPage() {
  const { state, setAssistant, startCart } = useStore();
  const nav = useNavigate();
  const [editing, setEditing] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const session = state.assistant;
  if (!session) return <Navigate to="/assistant" replace />;
  if (session.result.clarifications.length) return <Navigate to="/assistant/clarify" replace />;
  const { result } = session;
  const selectedIds = result.recommendations.filter((r) => session.selected[r.serviceId]).map((r) => r.serviceId);
  const qtyOf = (id: string) => result.recommendations.find((r) => r.serviceId === id)?.quantity ?? 1;
  const total = selectedIds.reduce((n, id) => n + linePrice(id, qtyOf(id)), 0);
  const removed = session.removed ?? [];
  const requirementCount = result.recommendations.reduce((n, r) => n + r.issues.length, 0) + removed.reduce((n, r) => n + r.issues.length, 0) + result.unsupported.length;

  const save = (patch: Partial<AssistantSession>) => setAssistant({ ...session, ...patch });

  const remove = (serviceId: string) => {
    track('recommendation_removed', { flowId: session.flowId, props: { serviceId } });
    const { [serviceId]: _, ...selected } = session.selected;
    void _;
    const gone = result.recommendations.find((r) => r.serviceId === serviceId);
    save({
      selected,
      result: { ...result, recommendations: result.recommendations.filter((r) => r.serviceId !== serviceId) },
      // Requirements the customer typed stay listed (and restorable); services they added themselves just go.
      removed: gone && !gone.added ? [...removed, gone] : removed,
    });
  };

  const addRec = (rec: Recommendation, via: 'catalogue' | 'exclusion' | 'restore') => {
    track('recommendation_added', { flowId: session.flowId, props: { serviceId: rec.serviceId, via } });
    const exists = result.recommendations.some((r) => r.serviceId === rec.serviceId);
    const recommendations = exists
      ? result.recommendations.map((r) => (r.serviceId === rec.serviceId ? { ...r, issues: [...new Set([...r.issues, ...rec.issues])] } : r))
      : [...result.recommendations, rec];
    save({
      result: { ...result, recommendations },
      selected: { ...session.selected, [rec.serviceId]: true },
      removed: via === 'restore' ? removed.filter((r) => r !== rec) : removed,
    });
  };
  const addFromCatalogue = (serviceId: string, issue: string, via: 'catalogue' | 'exclusion') => {
    setAdding(false);
    addRec({ serviceId, issues: [issue], reason: getService(serviceId).description, quantity: 1, added: true }, via);
  };

  const setQuantity = (serviceId: string, quantity: number) => {
    track('recommendation_quantity_changed', { flowId: session.flowId, props: { serviceId, quantity, where: 'plan' } });
    save({ result: { ...result, recommendations: result.recommendations.map((r) => (r.serviceId === serviceId ? { ...r, quantity } : r)) } });
  };

  const swap = (from: string, to: string) => {
    setEditing(null);
    if (from === to) return;
    track('recommendation_edited', { flowId: session.flowId, props: { kind: 'service', from, to } });
    const recs = result.recommendations.map((r) => (r.serviceId === from ? { ...r, serviceId: to, reason: reasonFor(to, r.issues.join('; ')) } : r));
    // If the target was already recommended, merge issues into it.
    const merged = recs.reduce<typeof recs>((acc, r) => {
      const ex = acc.find((x) => x.serviceId === r.serviceId);
      if (ex) {
        ex.issues = [...new Set([...ex.issues, ...r.issues])];
        if (getService(r.serviceId).unit) ex.quantity = Math.min(10, (ex.quantity ?? 1) + (r.quantity ?? 1));
      } else acc.push({ ...r, quantity: getService(r.serviceId).unit ? r.quantity ?? 1 : 1 });
      return acc;
    }, []);
    const { [from]: wasSelected, ...selected } = session.selected;
    save({ result: { ...result, recommendations: merged }, selected: { ...selected, [to]: wasSelected ?? true } });
  };

  const proceed = () => {
    if (!selectedIds.length) return;
    for (const id of selectedIds) track('recommendation_accepted', { flowId: session.flowId, props: { serviceId: id, mode: result.mode } });
    track('multi_service_booking_started', { flowId: session.flowId, props: { count: selectedIds.length } });
    // Coming back from the summary keeps the professional, slot and checklist already chosen for a service.
    const before = state.cart?.flowId === session.flowId ? state.cart.items : [];
    const strip = ({ key: _, ...rest }: CartItem) => { void _; return rest; };
    const planned = result.recommendations.filter((r) => session.selected[r.serviceId]).map((r) => {
      const prev = before.find((i) => i.serviceId === r.serviceId);
      return { ...(prev ? strip(prev) : {}), serviceId: r.serviceId, issue: r.issues.join('; '), details: r.issues.join('; '), quantity: r.quantity ?? 1 };
    });
    // Services added from a checklist suggestion are not recommendations; keep them too.
    const extras = before.filter((i) => !result.recommendations.some((r) => r.serviceId === i.serviceId)).map(strip);
    startCart('ai', [...planned, ...extras], session.flowId);
    nav('/checkout');
  };

  const editService = editing ? getService(editing) : null;

  return (
    <div className="animate-in flex flex-1 flex-col">
      <PageHeader title="Recommended services" back="/" />
      <div className="flex-1 space-y-4 p-4">
        {result.mode === 'ai' ? (
          <Badge tone="brand"><Bot aria-hidden className="h-3.5 w-3.5" />Live AI recommendations · checked against our catalogue</Badge>
        ) : (
          <Notice icon={ListChecks}>
            <p className="font-semibold">Catalogue match (offline mode)</p>
            <p>{result.note ?? 'Matched with keyword rules, not live AI.'}</p>
          </Notice>
        )}

        {result.safety.map((s) => (
          <div key={s.kind} role="alert" className="rounded-2xl border border-red-200 bg-red-50 p-4 text-red-900">
            <p className="flex items-center gap-2 font-semibold"><AlertTriangle aria-hidden className="h-5 w-5" />{s.title}</p>
            <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm">{s.steps.map((st) => <li key={st}>{st}</li>)}</ol>
          </div>
        ))}

        <div className="rounded-xl bg-neutral-50 p-3 text-sm">
          <p className="text-neutral-500">You said</p>
          <p className="mt-0.5 whitespace-pre-line">{session.text}</p>
          <div className="mt-2 flex gap-4">
            <Link to="/assistant?mode=edit" className="inline-flex items-center gap-1 font-semibold text-brand-600"><Pencil aria-hidden className="h-3.5 w-3.5" />Edit description</Link>
            <Link to="/assistant?mode=add" className="inline-flex items-center gap-1 font-semibold text-brand-600"><Plus aria-hidden className="h-3.5 w-3.5" />Add another requirement</Link>
          </div>
        </div>

        <section aria-label="Your requirements" className="rounded-2xl border border-neutral-200 p-3">
          <h2 className="text-sm font-semibold">{requirementCount} requirement{requirementCount === 1 ? '' : 's'} found</h2>
          <ul className="mt-2 space-y-1.5 text-sm">
            {result.recommendations.flatMap((r) => r.issues.map((issue) => (
              <li key={`${r.serviceId}-${issue}`} className="flex gap-2">
                {session.selected[r.serviceId]
                  ? <CheckCircle2 aria-label="Planned" className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                  : <CircleSlash aria-label="Not selected" className="mt-0.5 h-4 w-4 shrink-0 text-neutral-400" />}
                <span className="flex-1">{issue} <span className="text-neutral-500">→ {getService(r.serviceId).name}{session.selected[r.serviceId] ? '' : ' (not selected)'}</span></span>
              </li>
            )))}
            {removed.map((r) => (
              <li key={`removed-${r.serviceId}`} className="flex gap-2 text-neutral-500">
                <CircleSlash aria-hidden className="mt-0.5 h-4 w-4 shrink-0" />
                <span className="flex-1">{r.issues.join('; ')} → removed {getService(r.serviceId).name}</span>
                <button type="button" onClick={() => addRec(r, 'restore')} className="inline-flex items-center gap-1 font-semibold text-brand-600"><Undo2 aria-hidden className="h-3.5 w-3.5" />Restore</button>
              </li>
            ))}
            {result.unsupported.map((u, i) => (
              <li key={`u-${i}`} className="flex gap-2">
                <Ban aria-label="Not available" className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
                <span className="flex-1">{u.text} <span className="block text-neutral-500">{u.reason}</span></span>
              </li>
            ))}
          </ul>
        </section>

        {result.recommendations.length === 0 && (
          <EmptyState icon={ListChecks} title="No matching services" body="Try naming the item and the problem, like “bathroom tap leaking”, or browse categories from Home." />
        )}

        <ul className="space-y-3" aria-label="Recommended services">
          {result.recommendations.map((r) => {
            const s = getService(r.serviceId);
            const checked = !!session.selected[r.serviceId];
            const prev = previousProsFor(s.id, state.bookings)[0];
            return (
              <li key={r.serviceId} className={cx('rounded-2xl border p-3 transition-colors', checked ? 'border-ink' : 'border-neutral-200 opacity-80')}>
                <div className="flex gap-3">
                  <ServiceThumb serviceId={s.id} className="h-16 w-16" />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <Link to={`/services/${s.id}`} state={{ reviewOnly: true }} className="font-semibold leading-snug hover:underline">{s.name}</Link>
                      <input type="checkbox" checked={checked} aria-label={`Include ${s.name}`}
                        onChange={(e) => save({ selected: { ...session.selected, [s.id]: e.target.checked } })}
                        className="mt-0.5 h-5 w-5 shrink-0 accent-ink" />
                    </div>
                    <p className="mt-0.5 text-sm text-neutral-700">For: {r.issues.join('; ')}</p>
                    <p className="mt-1 flex items-center gap-2 text-xs text-neutral-500">
                      <span className="font-semibold text-ink">From {formatPrice(linePrice(s.id, r.quantity))}</span>
                      {s.unit && (r.quantity ?? 1) > 1 && <span>{formatPrice(s.priceFrom)} × {r.quantity}</span>}
                      <span className="inline-flex items-center gap-0.5"><Clock aria-hidden className="h-3 w-3" />{formatDuration(s.durationMins)}</span>
                    </p>
                  </div>
                </div>
                {s.unit && <div className="mt-2"><QuantityStepper serviceId={s.id} value={r.quantity ?? 1} onChange={(n) => setQuantity(s.id, n)} /></div>}
                <p className="mt-2 text-sm text-neutral-600">{r.reason}</p>
                <details className="mt-2 rounded-xl bg-neutral-50 px-3 py-2">
                  <summary className="cursor-pointer text-sm font-semibold">What’s included and not included</summary>
                  <div className="mt-2"><ScopeLists serviceId={s.id} compact addedIds={result.recommendations.map((x) => x.serviceId)}
                    onAdd={(id, text) => addFromCatalogue(id, text, 'exclusion')} /></div>
                </details>
                {prev && <p className="mt-2 text-xs text-brand-700">{prev.name} (previously booked) offers this service.</p>}
                <div className="mt-2 flex gap-1 border-t border-neutral-100 pt-2">
                  <Button size="sm" variant="ghost" onClick={() => setEditing(r.serviceId)}><Pencil aria-hidden className="h-3.5 w-3.5" />Change</Button>
                  <Button size="sm" variant="ghost" className="text-neutral-600" onClick={() => remove(r.serviceId)}><Trash2 aria-hidden className="h-3.5 w-3.5" />Remove</Button>
                  <Link to={`/services/${s.id}`} state={{ reviewOnly: true }} className="ml-auto self-center text-sm font-semibold text-neutral-600 hover:underline">Details</Link>
                </div>
              </li>
            );
          })}
        </ul>

        <Button variant="secondary" onClick={() => setAdding(true)}><Plus aria-hidden className="h-4 w-4" />Add a service from the catalogue</Button>
      </div>
      <StickyFooter>
        <div className="mb-2 flex justify-between text-sm">
          <span className="text-neutral-600">{selectedIds.length} service{selectedIds.length === 1 ? '' : 's'} · each a separate visit · estimated</span>
          <span className="font-semibold">from {formatPrice(total)}</span>
        </div>
        <Button size="lg" disabled={!selectedIds.length} onClick={proceed}>
          {selectedIds.length ? `Continue with ${selectedIds.length} service${selectedIds.length > 1 ? 's' : ''}` : 'Select at least one service'}
        </Button>
      </StickyFooter>

      <Modal open={adding} title="Add a service" onClose={() => setAdding(false)}>
        <div className="max-h-[60vh] space-y-4 overflow-y-auto">
          {categories.map((c) => (
            <section key={c.id} aria-label={c.name}>
              <h3 className="mb-1 text-xs font-semibold tracking-wide text-neutral-500 uppercase">{c.name}</h3>
              <ul className="space-y-1">
                {servicesIn(c.id).map((sv) => {
                  const there = result.recommendations.some((r) => r.serviceId === sv.id);
                  return (
                    <li key={sv.id}>
                      <button type="button" disabled={there} onClick={() => addFromCatalogue(sv.id, 'Added by you', 'catalogue')}
                        className="flex w-full items-center justify-between gap-3 rounded-xl border border-neutral-200 p-2.5 text-left text-sm disabled:opacity-50">
                        <span className="font-medium">{sv.name}</span>
                        <span className="text-xs text-neutral-500">{there ? 'In your plan' : `From ${formatPrice(sv.priceFrom)}`}</span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </div>
      </Modal>

      <Modal open={!!editService} title="Change service" onClose={() => setEditing(null)}>
        {editService && (
          <ul className="space-y-2">
            {servicesIn(editService.categoryId).map((s) => (
              <li key={s.id}>
                <button type="button" onClick={() => swap(editService.id, s.id)} aria-current={s.id === editService.id}
                  className={cx('flex w-full items-center gap-3 rounded-xl border p-3 text-left', s.id === editService.id ? 'border-ink' : 'border-neutral-200')}>
                  <ServiceThumb serviceId={s.id} className="h-10 w-10" />
                  <span className="flex-1"><span className="block font-medium">{s.name}</span><span className="text-xs text-neutral-500">From {formatPrice(s.priceFrom)}</span></span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </Modal>
    </div>
  );
}
