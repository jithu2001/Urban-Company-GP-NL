import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { BarChart3, ChevronRight, FileText, Home as HomeIcon, Info, RotateCcw, Users } from 'lucide-react';
import { useStore } from '../state/store';
import { Avatar, Button, DemoTag, Modal, PageHeader, Section, cx } from '../components/ui';
import type { Customer } from '../types';

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex items-center justify-between py-2.5 text-sm">
      <span>{label}</span>
      <button type="button" role="switch" aria-checked={checked} aria-label={label} onClick={() => onChange(!checked)}
        className={cx('relative h-6 w-11 rounded-full transition-colors', checked ? 'bg-ink' : 'bg-neutral-300')}>
        <span className={cx('absolute top-0.5 left-0.5 h-5 w-5 rounded-full bg-white transition-transform', checked && 'translate-x-5')} />
      </button>
    </label>
  );
}

export function ProfilePage() {
  const { state, updateCustomer, reset } = useStore();
  const nav = useNavigate();
  const c = state.customer;
  const [editing, setEditing] = useState(false);
  const [line, setLine] = useState(c.address.line);
  const [error, setError] = useState<string | null>(null);
  const [confirmReset, setConfirmReset] = useState(false);

  const setNotif = (k: keyof Customer['notifications'], v: boolean) => updateCustomer({ notifications: { ...c.notifications, [k]: v } });
  const saveAddress = () => {
    if (line.trim().length < 10) return setError('Please enter a complete address.');
    updateCustomer({ address: { ...c.address, line: line.trim() } });
    setEditing(false);
    setError(null);
  };

  const links = [
    { to: '/professionals', label: 'Trusted professionals', icon: Users },
    { to: '/about', label: 'About this MVP & product research', icon: Info },
    { to: '/metrics', label: 'Product metrics', icon: BarChart3 },
    { to: '/about#limitations', label: 'Research limitations', icon: FileText },
  ];

  return (
    <div className="animate-in">
      <PageHeader title="Profile" back={false} />
      <div className="flex items-center gap-3 px-4 pt-4">
        <Avatar src="" name={c.name} size={56} />
        <div>
          <h2 className="text-lg font-semibold">{c.name}</h2>
          <p className="text-sm text-neutral-500">{c.phone} · {c.city}</p>
          <DemoTag />
        </div>
      </div>

      <Section title="Saved address">
        <div id="address" className="rounded-2xl border border-neutral-200 p-3 text-sm">
          <p className="flex items-center gap-2 font-semibold"><HomeIcon aria-hidden className="h-4 w-4" />{c.address.label}</p>
          {editing ? (
            <div className="mt-2">
              <label htmlFor="addr" className="sr-only">Address</label>
              <textarea id="addr" rows={3} value={line} onChange={(e) => setLine(e.target.value)} aria-invalid={!!error}
                className="w-full resize-none rounded-xl border border-neutral-300 p-2 focus:border-brand-500 focus:outline-none" />
              {error && <p role="alert" className="text-red-700">{error}</p>}
              <div className="mt-2 flex gap-2">
                <Button size="sm" onClick={saveAddress}>Save</Button>
                <Button size="sm" variant="secondary" onClick={() => { setEditing(false); setLine(c.address.line); setError(null); }}>Cancel</Button>
              </div>
            </div>
          ) : (
            <>
              <p className="mt-1 text-neutral-600">{c.address.line}</p>
              <Button size="sm" variant="ghost" className="-ml-3 mt-1" onClick={() => setEditing(true)}>Edit address</Button>
            </>
          )}
        </div>
      </Section>

      <Section title="Notifications">
        <div className="divide-y divide-neutral-100">
          <Toggle label="Booking updates" checked={c.notifications.bookingUpdates} onChange={(v) => setNotif('bookingUpdates', v)} />
          <Toggle label="When a saved professional has open slots" checked={c.notifications.proAvailability} onChange={(v) => setNotif('proAvailability', v)} />
          <Toggle label="Service reminders" checked={c.notifications.serviceReminders} onChange={(v) => setNotif('serviceReminders', v)} />
        </div>
      </Section>

      <Section title="About this MVP">
        <ul className="divide-y divide-neutral-100">
          {links.map(({ to, label, icon: Icon }) => (
            <li key={to}>
              <Link to={to} className="flex items-center gap-3 py-3 text-sm">
                <Icon aria-hidden className="h-5 w-5 text-neutral-600" /><span className="flex-1">{label}</span><ChevronRight aria-hidden className="h-4 w-4 text-neutral-400" />
              </Link>
            </li>
          ))}
        </ul>
      </Section>

      <div className="px-4 pb-8">
        <Button variant="danger" size="lg" onClick={() => setConfirmReset(true)}><RotateCcw aria-hidden className="h-4 w-4" />Reset demo data</Button>
        <p className="mt-2 text-center text-xs text-neutral-500">Unofficial product concept · not affiliated with Urban Company.</p>
      </div>

      <Modal open={confirmReset} title="Reset demo data?" onClose={() => setConfirmReset(false)}>
        <p className="text-sm text-neutral-600">This restores Ananya’s original profile, professionals and booking history, and clears all recorded analytics events.</p>
        <div className="mt-4 flex gap-2">
          <Button variant="secondary" className="flex-1" onClick={() => setConfirmReset(false)}>Keep my data</Button>
          <Button className="flex-1" onClick={() => { reset(); setConfirmReset(false); nav('/'); }}>Reset</Button>
        </div>
      </Modal>
    </div>
  );
}
