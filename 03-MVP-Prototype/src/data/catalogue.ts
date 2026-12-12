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
