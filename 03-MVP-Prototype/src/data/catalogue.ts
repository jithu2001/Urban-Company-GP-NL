import raw from './catalogue.json';
import type { Category, CategoryId, Service } from '../types';

export const categories = raw.categories as Category[];
export const services = raw.services as Service[];

const byId = new Map(services.map((s) => [s.id, s]));

export const isServiceId = (id: unknown): id is string => typeof id === 'string' && byId.has(id);

export function getService(id: string): Service {
  const s = byId.get(id);
  if (!s) throw new Error(`Unknown service ${id}`);
  return s;
}

export const getCategory = (id: CategoryId): Category => categories.find((c) => c.id === id)!;
export const servicesIn = (id: CategoryId) => services.filter((s) => s.categoryId === id);

export const MAX_QUANTITY = 10;

/** Quantity is only meaningful for per-unit prices; anything else (inspections, packages) is always 1. */
export function clampQuantity(serviceId: string, q: unknown): number {
  if (!getService(serviceId).unit) return 1;
  const n = Math.round(Number(q));
  return Number.isFinite(n) ? Math.min(MAX_QUANTITY, Math.max(1, n)) : 1;
}

/** The one place a line price is computed: catalogue price × quantity. No discounts, no other rules. */
export const linePrice = (serviceId: string, quantity?: number) => getService(serviceId).priceFrom * clampQuantity(serviceId, quantity ?? 1);

export const unitLabel = (serviceId: string, quantity = 1) => {
  const u = getService(serviceId).unit;
  if (!u) return '';
  return `${quantity} ${quantity === 1 ? u : u === 'person' ? 'people' : u === 'switch' ? 'switches' : `${u}s`}`;
};
