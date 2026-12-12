import { useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { AlertTriangle, Bot, Clock, Pencil, Plus, Trash2, Ban, ListChecks } from 'lucide-react';
import { useStore } from '../state/store';
import { getService, servicesIn } from '../data/catalogue';
import { previousProsFor } from '../lib/availability';
import { reasonFor } from '../lib/matcher';
import { track } from '../lib/analytics';
import { formatDuration, formatPrice } from '../lib/date';
import { ServiceThumb } from '../components/booking';
import { Badge, Button, EmptyState, Modal, Notice, PageHeader, StickyFooter, cx } from '../components/ui';
import type { AssistantSession } from '../types';

export function RecommendationsPage() {
  const { state, setAssistant, startCart } = useStore();
  const nav = useNavigate();
  const [editing, setEditing] = useState<string | null>(null);
  const session = state.assistant;
  if (!session) return <Navigate to="/assistant" replace />;
  if (session.result.clarifications.length) return <Navigate to="/assistant/clarify" replace />;
  const { result } = session;
  const selectedIds = result.recommendations.filter((r) => session.selected[r.serviceId]).map((r) => r.serviceId);
  const total = selectedIds.reduce((n, id) => n + getService(id).priceFrom, 0);

  const save = (patch: Partial<AssistantSession>) => setAssistant({ ...session, ...patch });

  const remove = (serviceId: string) => {
    track('recommendation_removed', { flowId: session.flowId, props: { serviceId } });
    const { [serviceId]: _, ...selected } = session.selected;
    void _;
    save({ selected, result: { ...result, recommendations: result.recommendations.filter((r) => r.serviceId !== serviceId) } });
  };

  const swap = (from: string, to: string) => {
    setEditing(null);
    if (from === to) return;
    track('recommendation_edited', { flowId: session.flowId, props: { kind: 'service', from, to } });
    const recs = result.recommendations.map((r) => (r.serviceId === from ? { ...r, serviceId: to, reason: reasonFor(to, r.issues.join('; ')) } : r));
    // If the target was already recommended, merge issues into it.
    const merged = recs.reduce<typeof recs>((acc, r) => {
      const ex = acc.find((x) => x.serviceId === r.serviceId);
      if (ex) ex.issues = [...new Set([...ex.issues, ...r.issues])];
      else acc.push({ ...r });
      return acc;
    }, []);
    const { [from]: wasSelected, ...selected } = session.selected;
    save({ result: { ...result, recommendations: merged }, selected: { ...selected, [to]: wasSelected ?? true } });
  };

  const proceed = () => {
    if (!selectedIds.length) return;
    for (const id of selectedIds) track('recommendation_accepted', { flowId: session.flowId, props: { serviceId: id, mode: result.mode } });
    track('multi_service_booking_started', { flowId: session.flowId, props: { count: selectedIds.length } });
    startCart('ai', result.recommendations.filter((r) => session.selected[r.serviceId]).map((r) => ({
      serviceId: r.serviceId,
      issue: r.issues.join('; '),
      details: r.issues.join('; '),
    })), session.flowId);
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
                      <span className="font-semibold text-ink">From {formatPrice(s.priceFrom)}</span>
                      <span className="inline-flex items-center gap-0.5"><Clock aria-hidden className="h-3 w-3" />{formatDuration(s.durationMins)}</span>
                    </p>
                  </div>
                </div>
                <p className="mt-2 text-sm text-neutral-600">{r.reason}</p>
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

        {result.unsupported.length > 0 && (
          <section aria-label="Not matched" className="rounded-2xl border border-dashed border-neutral-300 p-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold"><Ban aria-hidden className="h-4 w-4" />We couldn’t help with</h2>
            <ul className="mt-2 space-y-2 text-sm">
              {result.unsupported.map((u, i) => <li key={i}><span className="font-medium">{u.text}</span><span className="block text-neutral-500">{u.reason}</span></li>)}
            </ul>
          </section>
        )}
      </div>
      <StickyFooter>
        <div className="mb-2 flex justify-between text-sm">
          <span className="text-neutral-600">{selectedIds.length} selected · estimated</span>
          <span className="font-semibold">from {formatPrice(total)}</span>
        </div>
        <Button size="lg" disabled={!selectedIds.length} onClick={proceed}>
          {selectedIds.length ? `Continue with ${selectedIds.length} service${selectedIds.length > 1 ? 's' : ''}` : 'Select at least one service'}
        </Button>
      </StickyFooter>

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
