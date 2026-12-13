import { answerClarification, detectSafety, matchText, mergeRecommendations } from '../src/lib/matcher';
import { isServiceId } from '../src/data/catalogue';

const ids = (text: string) => matchText(text).recommendations.map((r) => r.serviceId);

describe('multi-issue service matching', () => {
  it('splits the brief example into four catalogue services', () => {
    expect(ids('My AC is not cooling properly, the kitchen tap keeps leaking, the bedroom switch is not working and the sofa needs cleaning.'))
      .toEqual(['ac-repair', 'tap-leak-repair', 'electrical-inspection', 'sofa-cleaning']);
  });

  it('handles informal English and spelling mistakes', () => {
    expect(ids('a/c not cooleing and kichen tap leakng')).toEqual(['ac-repair', 'tap-leak-repair']);
    expect(ids('cockroachs in kitchen')).toEqual(['general-pest-control']);
  });

  it('lets a bare object borrow the action from the next clause', () => {
    expect(ids('kitchen and bathroom need deep cleaning')).toEqual(['kitchen-deep-clean', 'bathroom-deep-clean']);
  });

  it('distinguishes AC service from AC repair and appliance from drain issues', () => {
    expect(ids('AC servicing due before summer')).toEqual(['ac-service']);
    expect(ids('washing machine not draining')).toEqual(['washing-machine-repair']);
  });

  it('only ever returns valid catalogue IDs', () => {
    for (const t of ['fan slow, door lock broken, termites in cupboard', 'need facial and beard trim', 'flush not working and drain blocked'])
      expect(ids(t).every(isServiceId)).toBe(true);
  });
});

describe('duplicate recommendations', () => {
  it('merges issues that need the same service', () => {
    const r = matchText('bedroom switch broken, hall socket is loose').recommendations;
    expect(r).toHaveLength(1);
    expect(r[0]!.serviceId).toBe('switch-socket-repair');
    expect(r[0]!.issues).toHaveLength(2);
  });

  it('mergeRecommendations drops unknown IDs', () => {
    const merged = mergeRecommendations([
      { serviceId: 'sofa-cleaning', issues: ['a'], reason: '' },
      { serviceId: 'made-up', issues: ['b'], reason: '' },
      { serviceId: 'sofa-cleaning', issues: ['a', 'c'], reason: '' },
    ]);
    expect(merged).toEqual([{ serviceId: 'sofa-cleaning', issues: ['a', 'c'], reason: '', quantity: 1 }]);
  });
});

describe('quantities', () => {
  const recs = (text: string) => Object.fromEntries(matchText(text).recommendations.map((r) => [r.serviceId, r.quantity]));

  it('reads counts written before the unit, in digits or words', () => {
    expect(recs('2 ACs need servicing')).toEqual({ 'ac-service': 2 });
    expect(recs('both bathrooms need deep cleaning')).toEqual({ 'bathroom-deep-clean': 2 });
    expect(recs('three ceiling fans are very slow')).toEqual({ 'fan-repair': 3 });
  });

  it('never reads durations or home sizes as quantities, and keeps inspections at 1', () => {
    expect(recs('fan not working for 3 days')).toEqual({ 'fan-repair': 1 });
    expect(recs('2 ACs not cooling')).toEqual({ 'ac-repair': 1 });
    expect(recs('pest control for my 3 BHK')).toEqual({ 'general-pest-control': 1 });
  });

  it('counts distinct issues for the same per-unit service as separate units', () => {
    expect(recs('kitchen tap leaking and bathroom tap dripping')).toEqual({ 'tap-leak-repair': 2 });
  });

  it('reports leftover words instead of dropping them, wherever they appear', () => {
    expect(matchText('sofa needs cleaning and windows').unsupported.map((u) => u.text)).toEqual(['Windows']);
    expect(matchText('windows and sofa needs cleaning').unsupported.map((u) => u.text)).toEqual(['Windows']);
    expect(matchText('Painting, AC not cooling').unsupported.map((u) => u.text)).toEqual(['Painting']);
    expect(matchText('Painting, AC not cooling').recommendations.map((r) => r.serviceId)).toEqual(['ac-repair']);
  });
});

describe('unsupported and ambiguous requests', () => {
  it('reports unsupported needs instead of inventing services', () => {
    const r = matchText('need someone to paint the walls and fix my laptop');
    expect(r.recommendations).toEqual([]);
    expect(r.unsupported.map((u) => u.text)).toEqual(['Need someone to paint the walls', 'Fix my laptop']);
  });

  it('ignores filler and asks nothing for greetings', () => {
    const r = matchText('hello');
    expect(r.recommendations).toEqual([]);
    expect(r.unsupported).toEqual([]);
  });

  it('asks a clarifying question for a vague washing machine problem', () => {
    const r = matchText('My washing machine is not working properly.');
    expect(r.recommendations).toEqual([]);
    expect(r.clarifications[0]!.options.map((o) => o.label)).toEqual(['Not starting', 'Not draining', 'Making unusual noises', 'Other']);
    const answered = answerClarification(r, r.clarifications[0]!.id, 'Not draining');
    expect(answered.clarifications).toEqual([]);
    expect(answered.recommendations[0]).toMatchObject({ serviceId: 'washing-machine-repair', issues: ['Washing machine not draining'] });
  });

  it('never claims a diagnosis for inspection services', () => {
    const [rec] = matchText('AC not cooling').recommendations;
    expect(rec!.reason).toMatch(/inspect/);
    expect(rec!.reason).toMatch(/can’t diagnose/);
  });
});

describe('safety', () => {
  it('flags gas leaks with guidance and no ordinary booking', () => {
    const r = matchText('I smell gas in the kitchen');
    expect(r.safety[0]!.kind).toBe('gas');
    expect(r.recommendations).toEqual([]);
  });

  it('routes sparks to an electrical inspection with safety steps', () => {
    const r = matchText('switch is sparking in the hall');
    expect(r.safety.map((s) => s.kind)).toEqual(['electrical']);
    expect(r.recommendations.map((x) => x.serviceId)).toEqual(['electrical-inspection']);
  });

  it('does not treat AC gas refill as a gas leak', () => {
    expect(detectSafety('AC gas leak, not cooling')).toEqual([]);
  });
});
