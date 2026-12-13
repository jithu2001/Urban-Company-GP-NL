import type { AssistantResult, Clarification, Recommendation, Unsupported } from '../types';
import { clampQuantity, isServiceId } from '../data/catalogue';
import { detectSafety, matchText, mergeRecommendations, reasonFor } from './matcher';

export const MIN_LEN = 3;
export const MAX_LEN = 600;

export function validateDescription(text: string): string | null {
  const t = text.trim();
  if (t.length < MIN_LEN) return 'Tell us a little about what needs attention at home.';
  if (t.length > MAX_LEN) return `Please keep it under ${MAX_LEN} characters.`;
  if (!/[a-z]/i.test(t)) return 'Please describe the problem in words.';
  return null;
}

const str = (v: unknown, max = 240) => (typeof v === 'string' ? v.trim().slice(0, max) : '');
const arr = (v: unknown): unknown[] => (Array.isArray(v) ? v.slice(0, 12) : []);

/**
 * Validate an untrusted LLM payload against the catalogue. Unknown service IDs never reach the UI:
 * they are reported as unmatched instead. Prices and durations always come from the catalogue.
 */
export function sanitizeAiPayload(payload: unknown): Omit<AssistantResult, 'safety' | 'mode'> {
  const p = (payload ?? {}) as Record<string, unknown>;
  const unsupported: Unsupported[] = [];
  const recs: Recommendation[] = [];
  for (const raw of arr(p.recommendations)) {
    const r = (raw ?? {}) as Record<string, unknown>;
    const issue = str(r.issue) || 'Described issue';
    if (!isServiceId(r.serviceId)) {
      unsupported.push({ text: issue, reason: 'We could not match this to a service in our catalogue.' });
      continue;
    }
    recs.push({ serviceId: r.serviceId, issues: [issue], reason: str(r.reason, 400) || reasonFor(r.serviceId, issue), quantity: clampQuantity(r.serviceId, r.quantity ?? 1) });
  }
  const clarifications: Clarification[] = arr(p.clarifications).flatMap((raw, i) => {
    const c = (raw ?? {}) as Record<string, unknown>;
    const options = arr(c.options).map((o) => {
      const op = (o ?? {}) as Record<string, unknown>;
      return { label: str(op.label, 60), serviceId: isServiceId(op.serviceId) ? op.serviceId : null, issue: str(op.issue) || str(op.label, 60) };
    }).filter((o) => o.label);
    const question = str(c.question, 160);
    return question && options.length >= 2 ? [{ id: `clarify-${i + 1}`, question, context: str(c.context) || question, options }] : [];
  });
  for (const raw of arr(p.unsupported)) {
    const u = (raw ?? {}) as Record<string, unknown>;
    if (str(u.text)) unsupported.push({ text: str(u.text), reason: str(u.reason) || 'This is not something we offer yet.' });
  }
  const merged = mergeRecommendations(recs);
  for (const r of merged) if (r.issues.length > 1) r.reason = reasonFor(r.serviceId, r.issues.join('; '));
  return { recommendations: merged, clarifications, unsupported };
}

const TIMEOUT_MS = 15_000;

/**
 * Ask the server-side LLM; on any failure (no key, offline, static hosting, bad JSON) use the
 * deterministic matcher. Safety guidance is always computed locally, never by the model.
 */
export async function analyse(text: string, fetchImpl: typeof fetch = fetch): Promise<AssistantResult> {
  const safety = detectSafety(text);
  const fallback = (note: string): AssistantResult => ({ ...matchText(text), note });
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), TIMEOUT_MS);
  try {
    const res = await fetchImpl('/api/recommend', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: text.trim() }),
      signal: ctrl.signal,
    });
    if (res.status === 503) return fallback('Live AI is not configured on this deployment, so these are catalogue matches.');
    if (!res.ok || !res.headers.get('content-type')?.includes('application/json')) return fallback('The AI service is unavailable right now, so these are catalogue matches.');
    const body = (await res.json()) as { result?: unknown };
    const clean = sanitizeAiPayload(body.result);
    const local = matchText(text);
    // Gas leaks always surface as needing emergency help, whatever the model said.
    const unsupported = safety.some((s) => s.kind === 'gas') && !clean.unsupported.some((u) => /gas/i.test(u.text))
      ? [...local.unsupported.filter((u) => /gas/i.test(u.text)), ...clean.unsupported]
      : clean.unsupported;
    if (!clean.recommendations.length && !clean.clarifications.length && !unsupported.length) {
      return fallback('The AI returned no usable matches, so these are catalogue matches.');
    }
    return { mode: 'ai', ...clean, unsupported, safety };
  } catch {
    return fallback('The AI service did not respond, so these are catalogue matches.');
  } finally {
    clearTimeout(timer);
  }
}
