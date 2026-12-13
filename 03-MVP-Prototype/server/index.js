// Minimal server: serves the built app and proxies one LLM call. API keys stay here, never in the browser.
import { createServer } from 'node:http';
import { readFile, readFileSync, existsSync } from 'node:fs';
import { extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const dist = join(root, 'dist');

// Load .env without a dependency. Existing environment variables win.
const envFile = join(root, '.env');
if (existsSync(envFile)) {
  for (const line of readFileSync(envFile, 'utf8').split('\n')) {
    const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$/);
    if (m && process.env[m[1]] === undefined) process.env[m[1]] = m[2].replace(/^["']|["']$/g, '');
  }
}

const env = {
  key: process.env.LLM_API_KEY ?? '',
  baseUrl: (process.env.LLM_BASE_URL || 'https://generativelanguage.googleapis.com/v1beta/openai').replace(/\/$/, ''),
  model: process.env.LLM_MODEL || 'gemini-2.5-flash-lite',
  timeoutMs: Number(process.env.LLM_TIMEOUT_MS || 12000),
  port: Number(process.env.PORT || 8787),
};

const catalogue = JSON.parse(readFileSync(join(root, 'src/data/catalogue.json'), 'utf8'));
const serviceIds = new Set(catalogue.services.map((s) => s.id));
const perUnit = new Set(catalogue.services.filter((s) => s.unit).map((s) => s.id));
const catalogueForPrompt = catalogue.services
  .map((s) => `- ${s.id} | ${s.name} | ${s.categoryId} | ${s.unit ? `priced per ${s.unit}` : 'one visit'} | problems: ${s.problems.join('; ')}`)
  .join('\n');

export const SYSTEM_PROMPT = `You map a customer's description of household problems to services from a fixed catalogue for a home-services app in India.

Catalogue (id | name | category | pricing unit | problems it covers):
${catalogueForPrompt}

Rules:
- Split the text into separate issues. One recommendation per distinct issue; if two issues need the same service, return that service once per issue (the app merges them).
- Use ONLY ids from the catalogue. Never invent services, prices, durations or availability.
- If an issue is too vague to pick a service (e.g. "washing machine not working properly"), add a clarification with 2-4 short options, each mapped to a catalogue id (or null), and do NOT also recommend for that issue.
- If an issue is not covered by the catalogue, put it in "unsupported" with a short reason.
- Do not diagnose. Phrase reasons as what the service checks or does, e.g. "A technician will inspect the AC and quote before any repair".
- Understand informal English, Hinglish and spelling mistakes.
- Never suggest extra services the customer did not ask about.
- Every requirement the customer mentions must appear in exactly one of the three arrays; never drop one.
- "quantity" is the number of units the customer stated for a service priced per unit (e.g. "2 ACs" -> 2). Use 1 when no number is given and for services priced per visit. Never infer a number from durations or home size (3 days, 2 BHK).

Respond with JSON only:
{"recommendations":[{"serviceId":"","issue":"customer's words, short","reason":"one sentence","quantity":1}],
 "clarifications":[{"question":"","context":"the vague issue","options":[{"label":"","serviceId":"" ,"issue":""}]}],
 "unsupported":[{"text":"","reason":""}]}`;

export async function recommend(text, fetchImpl = fetch) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), env.timeoutMs);
  try {
    const res = await fetchImpl(`${env.baseUrl}/chat/completions`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${env.key}` },
      body: JSON.stringify({
        model: env.model,
        temperature: 0,
        response_format: { type: 'json_object' },
        messages: [
          { role: 'system', content: SYSTEM_PROMPT },
          { role: 'user', content: text },
        ],
      }),
      signal: ctrl.signal,
    });
    if (!res.ok) throw new Error(`LLM HTTP ${res.status}`);
    const data = await res.json();
    const content = data?.choices?.[0]?.message?.content ?? '';
    const parsed = JSON.parse(String(content).replace(/^```(?:json)?\s*|\s*```$/g, ''));
    // Server-side guard; the client validates again. Unknown services become unsupported requirements, never silently dropped.
    const recs = Array.isArray(parsed.recommendations) ? parsed.recommendations : [];
    parsed.unsupported = [
      ...(Array.isArray(parsed.unsupported) ? parsed.unsupported : []),
      ...recs.filter((r) => !serviceIds.has(r?.serviceId)).map((r) => ({ text: String(r?.issue ?? 'Described issue'), reason: 'We could not match this to a service in our catalogue.' })),
    ];
    parsed.recommendations = recs.filter((r) => serviceIds.has(r?.serviceId)).map((r) => {
      const q = Math.round(Number(r.quantity));
      return { ...r, quantity: perUnit.has(r.serviceId) && Number.isFinite(q) ? Math.min(10, Math.max(1, q)) : 1 };
    });
    return parsed;
  } finally {
    clearTimeout(timer);
  }
}

// shortcut: in-memory per-IP rate limit, resets on restart; use a shared store if run on several instances.
const hits = new Map();
function rateLimited(ip) {
  const now = Date.now();
  const recent = (hits.get(ip) ?? []).filter((t) => now - t < 60_000);
  recent.push(now);
  hits.set(ip, recent);
  return recent.length > 20;
}

const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.json': 'application/json', '.png': 'image/png', '.ico': 'image/x-icon' };

function json(res, status, body) {
  res.writeHead(status, { 'Content-Type': 'application/json' });
  res.end(JSON.stringify(body));
}

async function readBody(req, limit = 4096) {
  let body = '';
  for await (const chunk of req) {
    body += chunk;
    if (body.length > limit) throw new Error('too large');
  }
  return body;
}

export const server = createServer(async (req, res) => {
  const url = new URL(req.url ?? '/', 'http://localhost');
  if (url.pathname === '/api/health') return json(res, 200, { ok: true, ai: Boolean(env.key), model: env.key ? env.model : null });
  if (url.pathname === '/api/recommend') {
    if (req.method !== 'POST') return json(res, 405, { error: 'method_not_allowed' });
    if (!env.key) return json(res, 503, { error: 'ai_not_configured' });
    if (rateLimited(req.socket.remoteAddress ?? 'unknown')) return json(res, 429, { error: 'rate_limited' });
    let text;
    try {
      text = JSON.parse(await readBody(req)).text;
    } catch {
      return json(res, 400, { error: 'bad_request' });
    }
    if (typeof text !== 'string' || text.trim().length < 3 || text.length > 600) return json(res, 400, { error: 'invalid_text' });
    try {
      return json(res, 200, { result: await recommend(text.trim()), model: env.model });
    } catch (err) {
      console.error('LLM call failed:', err instanceof Error ? err.message : err);
      return json(res, 502, { error: 'ai_failed' });
    }
  }

  // Static files with SPA fallback.
  const safe = normalize(url.pathname).replace(/^(\.\.[/\\])+/, '');
  let file = join(dist, safe);
  if (!file.startsWith(dist) || !existsSync(file) || safe.endsWith('/')) file = join(dist, 'index.html');
  readFile(file, (err, data) => {
    if (err) {
      res.writeHead(404);
      return res.end('Not found. Run `npm run build` first.');
    }
    res.writeHead(200, { 'Content-Type': TYPES[extname(file)] ?? 'application/octet-stream' });
    res.end(data);
  });
});

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  server.listen(env.port, () => console.log(`My Home running on http://localhost:${env.port} (AI ${env.key ? `on: ${env.model}` : 'off: catalogue fallback'})`));
}
