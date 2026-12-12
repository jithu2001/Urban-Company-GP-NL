import { useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import {
  AirVent, ArrowLeft, Bookmark, Bug, CalendarCheck, Droplets, Hammer, Heart, Home, ImageOff, Scissors, Sparkles, SprayCan, Star, User, X, Zap,
  type LucideIcon,
} from 'lucide-react';
import type { CategoryId } from '../types';

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(' ');

export const CATEGORY_ICONS: Record<CategoryId, LucideIcon> = {
  'ac-appliance': AirVent,
  cleaning: SprayCan,
  plumbing: Droplets,
  electrician: Zap,
  carpentry: Hammer,
  'salon-women': Sparkles,
  'salon-men': Scissors,
  'pest-control': Bug,
};

// ---- Buttons ----

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'brand';
const VARIANTS: Record<Variant, string> = {
  primary: 'bg-ink text-white hover:bg-black disabled:bg-neutral-300',
  brand: 'bg-brand-500 text-white hover:bg-brand-600 disabled:bg-neutral-300',
  secondary: 'bg-white text-ink border border-neutral-300 hover:border-neutral-500 disabled:text-neutral-400',
  ghost: 'text-brand-600 hover:bg-brand-50 disabled:text-neutral-400',
  danger: 'bg-white text-red-700 border border-red-200 hover:bg-red-50',
};

export function Button({ variant = 'primary', size = 'md', className, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: 'sm' | 'md' | 'lg' }) {
  return (
    <button
      type="button"
      {...rest}
      className={cx(
        'inline-flex items-center justify-center gap-1.5 rounded-xl font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-500 disabled:cursor-not-allowed',
        size === 'sm' && 'h-9 px-3 text-sm',
        size === 'md' && 'h-11 px-4 text-sm',
        size === 'lg' && 'h-12 px-5 text-base w-full',
        VARIANTS[variant],
        className,
      )}
    />
  );
}

export function IconButton({ label, children, className, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { label: string }) {
  return (
    <button type="button" aria-label={label} title={label} {...rest}
      className={cx('inline-flex h-10 w-10 items-center justify-center rounded-full hover:bg-neutral-100 focus-visible:outline-2 focus-visible:outline-brand-500', className)}>
      {children}
    </button>
  );
}

// ---- Images ----

export function Img({ src, alt, className, icon: Icon = ImageOff }: { src?: string; alt: string; className?: string; icon?: LucideIcon }) {
  const [failed, setFailed] = useState(false);
  if (!src || failed) {
    return (
      <div role="img" aria-label={alt} className={cx('flex items-center justify-center bg-brand-50 text-brand-500', className)}>
        <Icon aria-hidden className="h-1/3 w-1/3 min-h-5 min-w-5" />
      </div>
    );
  }
  return <img src={src} alt={alt} loading="lazy" onError={() => setFailed(true)} className={cx('object-cover bg-neutral-100', className)} />;
}

export function Avatar({ src, name, size = 48 }: { src: string; name: string; size?: number }) {
  const [failed, setFailed] = useState(false);
  const initials = name.split(' ').map((p) => p[0]).slice(0, 2).join('');
  const style = { width: size, height: size };
  if (failed || !src) {
    return <div style={style} className="flex shrink-0 items-center justify-center rounded-full bg-neutral-200 text-sm font-semibold text-neutral-700" aria-hidden>{initials}</div>;
  }
  return <img src={src} alt="" style={style} onError={() => setFailed(true)} className="shrink-0 rounded-full object-cover bg-neutral-100" />;
}

export function Rating({ value, count }: { value: number; count?: number }) {
  return (
    <span className="inline-flex items-center gap-1 text-sm text-neutral-700">
      <Star aria-hidden className="h-3.5 w-3.5 fill-ink text-ink" />
      <span className="font-medium">{value.toFixed(2)}</span>
      {count !== undefined && <span className="text-neutral-500">({count.toLocaleString('en-IN')})</span>}
      <span className="sr-only">out of 5</span>
    </span>
  );
}

export function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'neutral' | 'brand' | 'green' | 'amber' | 'red' }) {
  const tones = {
    neutral: 'bg-neutral-100 text-neutral-700',
    brand: 'bg-brand-50 text-brand-700',
    green: 'bg-emerald-50 text-emerald-700',
    amber: 'bg-amber-50 text-amber-800',
    red: 'bg-red-50 text-red-700',
  };
  return <span className={cx('inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium', tones[tone])}>{children}</span>;
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cx('animate-pulse rounded-lg bg-neutral-200/70', className)} />;
}

export function SaveButton({ saved, onToggle, name }: { saved: boolean; onToggle: () => void; name: string }) {
  return (
    <IconButton label={saved ? `Remove ${name} from favourites` : `Save ${name} to favourites`} aria-pressed={saved} onClick={onToggle}>
      <Heart aria-hidden className={cx('h-5 w-5', saved ? 'fill-brand-500 text-brand-500' : 'text-neutral-600')} />
    </IconButton>
  );
}

// ---- Layout ----

export function Section({ title, action, children, className }: { title: string; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cx('px-4 py-5', className)} aria-label={title}>
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h2 className="text-lg font-semibold tracking-tight">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

export function PageHeader({ title, subtitle, back = true, right }: { title: string; subtitle?: string; back?: boolean | string; right?: ReactNode }) {
  const nav = useNavigate();
  return (
    <header className="sticky top-0 z-20 flex items-center gap-1 border-b border-neutral-100 bg-white/95 px-2 py-2 backdrop-blur">
      {back && (
        <IconButton label="Go back" onClick={() => (typeof back === 'string' ? nav(back) : nav(-1))}>
          <ArrowLeft aria-hidden className="h-5 w-5" />
        </IconButton>
      )}
      <div className={cx('min-w-0 flex-1', !back && 'pl-2')}>
        <h1 className="truncate text-base font-semibold">{title}</h1>
        {subtitle && <p className="truncate text-xs text-neutral-500">{subtitle}</p>}
      </div>
      {right}
    </header>
  );
}

export function StickyFooter({ children }: { children: ReactNode }) {
  return (
    <div className="sticky bottom-0 z-20 border-t border-neutral-100 bg-white px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
      {children}
    </div>
  );
}

export function EmptyState({ icon: Icon, title, body, action }: { icon: LucideIcon; title: string; body?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-6 py-12 text-center">
      <div className="mb-3 rounded-full bg-neutral-100 p-3"><Icon aria-hidden className="h-6 w-6 text-neutral-500" /></div>
      <p className="font-semibold">{title}</p>
      {body && <p className="mt-1 max-w-xs text-sm text-neutral-500">{body}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Notice({ tone = 'neutral', children, icon: Icon }: { tone?: 'neutral' | 'brand' | 'amber' | 'red'; children: ReactNode; icon?: LucideIcon }) {
  const tones = { neutral: 'bg-neutral-50 text-neutral-700', brand: 'bg-brand-50 text-brand-700', amber: 'bg-amber-50 text-amber-900', red: 'bg-red-50 text-red-800' };
  return (
    <div className={cx('flex gap-2 rounded-xl px-3 py-2.5 text-sm', tones[tone])}>
      {Icon && <Icon aria-hidden className="mt-0.5 h-4 w-4 shrink-0" />}
      <div className="min-w-0">{children}</div>
    </div>
  );
}

export function Modal({ open, title, onClose, children }: { open: boolean; title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement as HTMLElement | null;
    ref.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      prev?.focus();
    };
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center" onClick={onClose}>
      <div ref={ref} role="dialog" aria-modal="true" aria-label={title} tabIndex={-1} onClick={(e) => e.stopPropagation()}
        className="animate-in w-full max-w-[480px] rounded-t-2xl bg-white p-4 pb-6 outline-none sm:rounded-2xl">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-base font-semibold">{title}</h2>
          <IconButton label="Close" onClick={onClose}><X aria-hidden className="h-5 w-5" /></IconButton>
        </div>
        {children}
      </div>
    </div>
  );
}

export function DemoTag() {
  return <span className="rounded bg-neutral-100 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-neutral-500">Demo data</span>;
}

// ---- Navigation ----

const TABS = [
  { to: '/', label: 'Home', icon: Home, end: true },
  { to: '/bookings', label: 'Bookings', icon: CalendarCheck, end: false },
  { to: '/saved', label: 'Saved', icon: Bookmark, end: false },
  { to: '/profile', label: 'Profile', icon: User, end: false },
];

export function BottomNav() {
  return (
    <nav aria-label="Main" className="sticky bottom-0 z-30 grid grid-cols-4 border-t border-neutral-200 bg-white pb-[env(safe-area-inset-bottom)]">
      {TABS.map(({ to, label, icon: Icon, end }) => (
        <NavLink key={to} to={to} end={end}
          className={({ isActive }) => cx('flex flex-col items-center gap-0.5 py-2 text-[11px] font-medium', isActive ? 'text-ink' : 'text-neutral-500')}>
          {({ isActive }) => (
            <>
              <Icon aria-hidden className={cx('h-5 w-5', isActive && 'stroke-[2.4]')} />
              {label}
            </>
          )}
        </NavLink>
      ))}
    </nav>
  );
}

export function TextLink({ to, children }: { to: string; children: ReactNode }) {
  return <Link to={to} className="text-sm font-semibold text-brand-600 hover:underline">{children}</Link>;
}
