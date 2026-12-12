import { useState } from 'react';
import { Info } from 'lucide-react';
import { useStore } from '../state/store';
import { readEvents } from '../lib/analytics';
import { computeMetrics, eventCounts, type Metric } from '../lib/metrics';
import { repeatWindow } from '../lib/bookings';
import { getService } from '../data/catalogue';
import { formatDate } from '../lib/date';
import { Notice, PageHeader, Section } from '../components/ui';

function display(m: Metric): string {
  if (m.value === null) return '—';
  if (m.unit === 'duration') {
    const s = Math.round(m.value / 1000);
    return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${s % 60}s`;
  }
  return `${Math.round(m.value * 100)}%`;
}

export function MetricsPage() {
  const { state } = useStore();
  const [events] = useState(readEvents);
  const metrics = computeMetrics(events);
  const counts = eventCounts(events);
  const window90 = repeatWindow(state.bookings);

  return (
    <div className="animate-in pb-8">
      <PageHeader title="Product metrics" subtitle={`${events.length} events recorded in this browser`} />
      <div className="px-4 pt-4">
        <Notice icon={Info}>
          These numbers come only from interactions in this demo browser. They show <strong>how</strong> outcomes would be measured — not real results.
          The business metric (90-day repeat bookings) needs longitudinal customer transaction data and cannot be established from prototype interactions.
        </Notice>
      </div>

      <Section title="Outcome & guardrail metrics">
        <ul className="space-y-3">
          {metrics.map((m) => (
            <li key={m.id} className="rounded-2xl border border-neutral-200 p-3">
              <div className="flex items-start justify-between gap-3">
                <h3 className="text-sm font-semibold">{m.name}</h3>
                <span className="text-xl font-semibold tabular-nums">{display(m)}</span>
              </div>
              <p className="mt-1 text-xs text-neutral-600">{m.formula}</p>
              <p className="mt-1 text-xs text-neutral-500 tabular-nums">
                {m.unit === 'duration' ? `n = ${m.denominator} completed rebooking flows` : `${m.numerator} / ${m.denominator}`}
                {m.denominator === 0 && ' · no data yet'}
              </p>
              <p className="mt-2 text-xs text-neutral-500">{m.why}</p>
            </li>
          ))}
        </ul>
      </Section>

      <Section title="90-day repeat window (demo customer)">
        {window90 ? (
          <div className="rounded-2xl bg-neutral-50 p-3 text-sm">
            <p>Anchor: <strong>{getService(window90.anchor.serviceId).name}</strong>, completed {formatDate(window90.anchor.date)} ({window90.daysSinceAnchor} days ago).</p>
            <p className="mt-1">Qualifying repeat bookings completed within 90 days: <strong>{window90.repeats.length}</strong></p>
            <p className="mt-1 text-neutral-600">Confirmed but not yet completed (pending, not counted): {window90.pending.length}</p>
            <p className="mt-2 text-xs text-neutral-500">n = 1 customer. Use “Simulate service completion” on a booking to complete it. Rules: standard bookings only; cancelled, InstaHelp, redo, warranty and refunded bookings never qualify. Illustrative only.</p>
          </div>
        ) : <p className="text-sm text-neutral-500">No completed anchor booking.</p>}
      </Section>

      <Section title="Event counts">
        {events.length === 0 ? <p className="text-sm text-neutral-500">No events yet. Try a rebooking or the home assistant.</p> : (
          <table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-neutral-500"><th className="py-1 font-medium">Event</th><th className="py-1 text-right font-medium">Count</th></tr></thead>
            <tbody className="divide-y divide-neutral-100">
              {Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([k, v]) => (
                <tr key={k}><td className="py-1.5 font-mono text-xs">{k}</td><td className="py-1.5 text-right tabular-nums">{v}</td></tr>
              ))}
            </tbody>
          </table>
        )}
      </Section>

      <Section title="Recent events">
        <ol className="space-y-2">
          {events.slice(-25).reverse().map((e) => (
            <li key={e.id} className="rounded-xl bg-neutral-50 p-2 font-mono text-[11px] leading-relaxed break-all text-neutral-700">
              <span className="font-semibold text-ink">{e.name}</span> · {new Date(e.ts).toLocaleTimeString('en-IN')}<br />
              customer={e.customerId} session={e.sessionId}{e.flowId && ` flow=${e.flowId}`}{e.bookingId && ` booking=${e.bookingId}`}
              {Object.keys(e.props).length > 0 && <><br />{JSON.stringify(e.props)}</>}
            </li>
          ))}
        </ol>
      </Section>
    </div>
  );
}
