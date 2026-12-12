import { analyse, sanitizeAiPayload, validateDescription } from '../src/lib/assistant';

const jsonResponse = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

describe('LLM payload validation', () => {
  it('moves unknown service IDs to unsupported and merges duplicates', () => {
    const r = sanitizeAiPayload({
      recommendations: [
        { serviceId: 'tap-leak-repair', issue: 'kitchen tap', reason: 'x' },
        { serviceId: 'tap-leak-repair', issue: 'bathroom tap', reason: 'y' },
        { serviceId: 'gold-plating', issue: 'gold taps', reason: 'z' },
      ],
      clarifications: [{ question: 'Q?', options: [{ label: 'A', serviceId: 'nope' }, { label: 'B', serviceId: 'ac-repair' }] }],
    });
    expect(r.recommendations).toHaveLength(1);
    expect(r.recommendations[0]!.issues).toEqual(['kitchen tap', 'bathroom tap']);
    expect(r.unsupported[0]!.text).toBe('gold taps');
    expect(r.clarifications[0]!.options[0]!.serviceId).toBeNull();
  });

  it('survives garbage', () => {
    expect(sanitizeAiPayload('nonsense')).toEqual({ recommendations: [], clarifications: [], unsupported: [] });
  });
});

describe('analyse', () => {
  const text = 'AC not cooling and sofa needs cleaning';

  it('falls back to the catalogue matcher when AI is not configured', async () => {
    const r = await analyse(text, async () => jsonResponse({ error: 'ai_not_configured' }, 503));
    expect(r.mode).toBe('fallback');
    expect(r.note).toMatch(/not configured/);
    expect(r.recommendations.map((x) => x.serviceId)).toEqual(['ac-repair', 'sofa-cleaning']);
  });

  it('falls back on network errors and static hosting (HTML response)', async () => {
    expect((await analyse(text, async () => { throw new Error('offline'); })).mode).toBe('fallback');
    expect((await analyse(text, async () => new Response('<html>', { headers: { 'Content-Type': 'text/html' } }))).mode).toBe('fallback');
  });

  it('uses validated AI output and keeps local safety guidance', async () => {
    const r = await analyse('gas smell and tap leaking', async () => jsonResponse({ result: { recommendations: [{ serviceId: 'tap-leak-repair', issue: 'tap leaking' }] } }));
    expect(r.mode).toBe('ai');
    expect(r.recommendations.map((x) => x.serviceId)).toEqual(['tap-leak-repair']);
    expect(r.safety[0]!.kind).toBe('gas');
    expect(r.unsupported.some((u) => /gas/i.test(u.text))).toBe(true);
  });

  it('validates input', () => {
    expect(validateDescription('  ')).not.toBeNull();
    expect(validateDescription('123456')).not.toBeNull();
    expect(validateDescription('tap leaking')).toBeNull();
  });
});
