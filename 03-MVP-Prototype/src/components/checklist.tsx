import { Link } from 'react-router-dom';
import { CheckCircle2, Minus, Plus, Star, XCircle } from 'lucide-react';
import type { ServiceChecklist } from '../types';
import { getService, MAX_QUANTITY, unitLabel } from '../data/catalogue';
import { cx } from './ui';

/** Shown only for per-unit services; inspections and packages are always one visit. */
export function QuantityStepper({ serviceId, value, onChange }: { serviceId: string; value: number; onChange: (n: number) => void }) {
  const s = getService(serviceId);
  if (!s.unit) return null;
  const btn = 'grid h-8 w-8 place-items-center rounded-lg text-ink disabled:text-neutral-300';
  return (
    <div role="group" aria-label={`Quantity for ${s.name}`} className="inline-flex items-center rounded-xl border border-neutral-300">
      <button type="button" className={btn} aria-label={`Decrease ${s.name} quantity`} disabled={value <= 1} onClick={() => onChange(value - 1)}>
        <Minus aria-hidden className="h-4 w-4" />
      </button>
      <span aria-live="polite" className="min-w-[4.5rem] text-center text-sm font-semibold">{unitLabel(serviceId, value)}</span>
      <button type="button" className={btn} aria-label={`Increase ${s.name} quantity`} disabled={value >= MAX_QUANTITY} onClick={() => onChange(value + 1)}>
        <Plus aria-hidden className="h-4 w-4" />
      </button>
    </div>
  );
}

/**
 * What the service does and does not cover. Each exclusion names the service that does cover it:
 * `onAdd` adds that service to the booking in progress; without it the exclusion links to the service page.
 */
export function ScopeLists({ serviceId, onAdd, addedIds = [], compact, hideIncludes }: {
  serviceId: string;
  hideIncludes?: boolean;
  onAdd?: (serviceId: string, reason: string) => void;
  addedIds?: string[];
  compact?: boolean;
}) {
  const s = getService(serviceId);
  const text = compact ? 'text-xs' : 'text-sm';
  return (
    <div className={cx('grid gap-3', !compact && !hideIncludes && 'sm:grid-cols-2')}>
      <div hidden={hideIncludes}>
        <p className={cx('mb-1 font-semibold', text)}>Included</p>
        <ul className="space-y-1">
          {s.includes.map((i) => <li key={i} className={cx('flex gap-1.5', text)}><CheckCircle2 aria-hidden className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />{i}</li>)}
        </ul>
      </div>
      <div>
        {!hideIncludes && <p className={cx('mb-1 font-semibold', text)}>Not included</p>}
        <ul className="space-y-1">
          {s.excludes.map((e) => {
            const other = e.serviceId ? getService(e.serviceId) : null;
            const added = other && addedIds.includes(other.id);
            return (
              <li key={e.text} className={cx('flex gap-1.5', text)}>
                <XCircle aria-hidden className="mt-0.5 h-3.5 w-3.5 shrink-0 text-neutral-400" />
                <span className="flex-1">
                  {e.text}
                  {other && (added ? <span className="block text-emerald-700">{other.name} is in this booking</span>
                    : onAdd ? <button type="button" onClick={() => onAdd(other.id, e.text)} className="block font-semibold text-brand-600">+ Add {other.name}</button>
                      : <Link to={`/services/${other.id}`} className="block font-semibold text-brand-600">Book {other.name} separately</Link>)}
                </span>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}

export function ChecklistSummary({ checklist, className }: { checklist: ServiceChecklist; className?: string }) {
  return (
    <dl className={cx('space-y-1 text-sm', className)}>
      {checklist.priorities.length > 0 && (
        <div><dt className="inline font-medium"><Star aria-hidden className="mr-1 inline h-3.5 w-3.5 fill-amber-400 text-amber-400" />Important: </dt><dd className="inline text-neutral-700">{checklist.priorities.join(', ')}</dd></div>
      )}
      {checklist.preferences.length > 0 && <div><dt className="inline font-medium">Preferences: </dt><dd className="inline text-neutral-700">{checklist.preferences.join(', ')}</dd></div>}
      {checklist.instructions && <div><dt className="inline font-medium">Instructions: </dt><dd className="inline text-neutral-700">“{checklist.instructions}”</dd></div>}
    </dl>
  );
}
