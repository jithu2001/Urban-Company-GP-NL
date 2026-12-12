// @vitest-environment node
// Force "no key" even if a developer has a .env with a real key: the server never overrides set variables.
process.env.LLM_API_KEY = '';
const { recommend, server } = await import('../server/index.js');

describe('AI server', () => {
  it('returns 503 when no API key is configured, so the client falls back', async () => {
    await new Promise((r) => server.listen(0, r));
    const { port } = server.address();
    const res = await fetch(`http://127.0.0.1:${port}/api/recommend`, { method: 'POST', body: JSON.stringify({ text: 'tap leaking' }) });
    expect(res.status).toBe(503);
    const health = await (await fetch(`http://127.0.0.1:${port}/api/health`)).json();
    expect(health.ai).toBe(false);
    await new Promise((r) => server.close(r));
  });

  it('drops service IDs that are not in the catalogue', async () => {
    const fake = async () => new Response(JSON.stringify({ choices: [{ message: { content: '```json\n{"recommendations":[{"serviceId":"sofa-cleaning","issue":"sofa"},{"serviceId":"invented","issue":"x"}]}\n```' } }] }));
    const out = await recommend('sofa dirty', fake);
    expect(out.recommendations.map((r) => r.serviceId)).toEqual(['sofa-cleaning']);
  });
});
