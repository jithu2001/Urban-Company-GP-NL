/**
 * Deterministic catalogue matcher. Used when no LLM is configured or the LLM call fails, and for safety checks
 * which never depend on the model. It splits the description into clauses, matches each clause against
 * keyword rules that point at catalogue IDs, and merges duplicates.
 */
import type { AssistantResult, Clarification, Recommendation, SafetyNotice, Unsupported } from '../types';
import { clampQuantity, getService, isServiceId } from '../data/catalogue';

// ---- normalisation ----

const PHRASES: [RegExp, string][] = [
  [/\ba\s*[/.]\s*c\b/g, 'ac'],
  [/\bair[\s-]?condition(er|ers|ing)?\b/g, 'ac'],
  [/\baircon\b/g, 'ac'],
  [/\bacs\b/g, 'ac'],
  [/\bwashing[\s-]?machine\b|\bwasher\b/g, 'washingmachine'],
  [/\b(fridge|frige|freezer)\b/g, 'refrigerator'],
  [/\b(ro|water purifier|purifier|water filter)\b/g, 'purifier'],
  [/\bbed[\s-]?bugs?\b/g, 'bedbug'],
  [/\bwhite ants?\b/g, 'termite'],
  [/\bhair[\s-]?cut\b/g, 'haircut'],
  [/\bswitch[\s-]?board\b/g, 'switchboard'],
  [/\btube[\s-]?light\b/g, 'tubelight'],
  [/\bisn'?t\b|\bis not\b|\bdoesn'?t\b|\bdoes not\b|\bdont\b|\bdon'?t\b|\bnot\b|\bwont\b|\bwon'?t\b|\bcan'?t\b|\bnahi\b/g, ' not '],
];

// Words the rules look for; tokens within one edit of these (len >= 5) are corrected.
const VOCAB = [
  'cooling', 'leaking', 'leakage', 'dripping', 'draining', 'starting', 'working', 'cleaning', 'servicing', 'service',
  'bathroom', 'kitchen', 'washroom', 'toilet', 'switch', 'socket', 'cockroach', 'cockroaches', 'termite', 'termites',
  'refrigerator', 'washingmachine', 'purifier', 'carpet', 'cupboard', 'wardrobe', 'drawer', 'facial', 'waxing',
  'threading', 'haircut', 'beard', 'plumber', 'electrician', 'sparking', 'sparks', 'burning', 'blocked', 'clogged',
  'flush', 'faucet', 'noise', 'sound', 'dirty', 'greasy', 'stains', 'cleaned', 'shower', 'spiders', 'ceiling',
  'tripping', 'wiring', 'repair', 'broken', 'assemble', 'furniture', 'needs', 'clean', 'deep',
];

function editDistance(a: string, b: string): number {
  if (Math.abs(a.length - b.length) > 2) return 3;
  const dp = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array<number>(b.length).fill(0)]);
  for (let j = 1; j <= b.length; j++) dp[0]![j] = j;
  for (let i = 1; i <= a.length; i++)
    for (let j = 1; j <= b.length; j++)
      dp[i]![j] = Math.min(dp[i - 1]![j]! + 1, dp[i]![j - 1]! + 1, dp[i - 1]![j - 1]! + (a[i - 1] === b[j - 1] ? 0 : 1));
  return dp[a.length]![b.length]!;
}

function fixTypo(token: string): string {
  if (token.length < 5 || VOCAB.includes(token)) return token;
  const limit = token.length >= 8 ? 2 : 1;
  let best = token;
  let bestD = limit + 1;
  for (const w of VOCAB) {
    const d = editDistance(token, w);
    if (d < bestD) [best, bestD] = [w, d];
  }
  return best;
}

export function normalize(text: string): string {
  let s = ` ${text.toLowerCase().replace(/[’`]/g, "'")} `;
  for (const [re, to] of PHRASES) s = s.replace(re, to);
  s = s.replace(/[^a-z0-9' ]+/g, ' ');
  return s.split(/\s+/).filter(Boolean).map(fixTypo).join(' ');
}

/** Short keywords match whole words (plural allowed: fans, taps); longer ones match word prefixes (leak → leaking, leaks). */
function has(text: string, ...words: string[]): boolean {
  return words.some((w) => new RegExp(w.length <= 3 ? `\\b${w}s?\\b` : `\\b${w}`).test(text));
}

// ---- safety ----

export function detectSafety(text: string): SafetyNotice[] {
  const t = normalize(text);
  const out: SafetyNotice[] = [];
  if (has(t, 'gas', 'lpg', 'cylinder', 'pipeline') && has(t, 'leak', 'smell', 'hiss') && !has(t, 'ac', 'refrigerator')) {
    out.push({
      kind: 'gas',
      title: 'Possible gas leak — act on this first',
      steps: [
        'Do not switch lights, appliances or the stove on or off.',
        'Close the cylinder regulator or the main gas valve if it is safe to reach.',
        'Open doors and windows and keep away from flames.',
        'From outside the home, call your gas distributor’s emergency line (1906 for LPG in India).',
      ],
    });
  }
  if (has(t, 'spark', 'smoke', 'burning', 'shock', 'melt', 'fire') && has(t, 'switch', 'socket', 'plug', 'wire', 'wiring', 'mcb', 'board', 'switchboard', 'meter', 'fan', 'light', 'electric', 'power', 'spark', 'shock')) {
    out.push({
      kind: 'electrical',
      title: 'Electrical safety first',
      steps: [
        'Switch off power at the main MCB if you can do so safely.',
        'Do not touch the switch, socket or wires, and keep children away.',
        'If there is smoke or fire, leave the area and call 112.',
        'Book an electrical inspection once the area is safe — do not use the fitting until it is checked.',
      ],
    });
  }
  if (has(t, 'flood', 'burst')) {
    out.push({
      kind: 'water',
      title: 'Stop the water first',
      steps: ['Close the main water valve.', 'If water is near sockets or appliances, switch off power at the MCB.', 'Keep people away from wet electrical points.'],
    });
  }
  return out;
}

// ---- clause matching ----

type Hit =
  | { kind: 'rec'; serviceId: string; issue: string }
  | { kind: 'clarify'; clarification: Omit<Clarification, 'id'> }
  | { kind: 'unsupported'; reason: string; label?: string };

const PROBLEM = ['not', 'leak', 'drip', 'noise', 'sound', 'smell', 'stop', 'broken', 'repair', 'fix', 'problem', 'issue', 'warm', 'hot', 'ice', 'trip', 'loose', 'stuck', 'damage', 'faulty', 'dead', 'slow'];
const CLEAN = ['clean', 'dirty', 'stain', 'grease', 'greasy', 'oily', 'dust', 'grime', 'scrub', 'mould', 'mold', 'deep'];

function matchClause(t: string, issue: string): Hit[] {
  // Appliances claim the whole clause (so "washing machine not draining" is not a drain blockage).
  if (has(t, 'ac')) {
    const wantsService = has(t, 'service', 'servicing', 'clean', 'maintenance', 'jet', 'dust', 'filter') && !has(t, ...PROBLEM.filter((p) => p !== 'fix'), 'cool');
    if (wantsService) return [{ kind: 'rec', serviceId: 'ac-service', issue }];
    if (has(t, ...PROBLEM, 'cool', 'water', 'gas', 'start', 'turn')) return [{ kind: 'rec', serviceId: 'ac-repair', issue }];
    return [{ kind: 'clarify', clarification: {
      question: 'What do you need for your AC?', context: issue,
      options: [
        { label: 'Routine service or cleaning', serviceId: 'ac-service', issue: 'AC routine service' },
        { label: 'Not cooling properly', serviceId: 'ac-repair', issue: 'AC not cooling properly' },
        { label: 'Leaking water or making noise', serviceId: 'ac-repair', issue: 'AC leaking water or noisy' },
        { label: 'Other', serviceId: 'ac-repair', issue: 'Other AC problem — technician to inspect' },
      ] } }];
  }
  if (has(t, 'washingmachine')) {
    const specific: [string[], string][] = [
      [['start', 'turn', 'power'], 'Not starting'], [['drain', 'water stuck', 'standing'], 'Not draining'],
      [['noise', 'sound', 'vibrat', 'rattl', 'bang', 'shak'], 'Making unusual noises'], [['leak'], 'Leaking water'], [['spin'], 'Not spinning'],
    ];
    const found = specific.find(([ws]) => has(t, ...ws));
    if (found) return [{ kind: 'rec', serviceId: 'washing-machine-repair', issue: `Washing machine: ${found[1].toLowerCase()}` }];
    return [{ kind: 'clarify', clarification: {
      question: 'What problem are you experiencing with the washing machine?', context: issue,
      options: [
        { label: 'Not starting', serviceId: 'washing-machine-repair', issue: 'Washing machine not starting' },
        { label: 'Not draining', serviceId: 'washing-machine-repair', issue: 'Washing machine not draining' },
        { label: 'Making unusual noises', serviceId: 'washing-machine-repair', issue: 'Washing machine making unusual noises' },
        { label: 'Other', serviceId: 'washing-machine-repair', issue: 'Other washing machine problem — technician to inspect' },
      ] } }];
  }
  if (has(t, 'refrigerator')) return [{ kind: 'rec', serviceId: 'refrigerator-repair', issue }];
  if (has(t, 'purifier')) return [{ kind: 'rec', serviceId: 'water-purifier-service', issue }];

  const hits: Hit[] = [];
  const rec = (serviceId: string) => hits.push({ kind: 'rec', serviceId, issue });
  const cleaning = has(t, ...CLEAN);

  // Cleaning
  if (has(t, 'sofa', 'couch', 'settee')) rec(has(t, 'broken', 'torn', 'leg', 'repair') ? 'furniture-repair' : 'sofa-cleaning');
  if (has(t, 'carpet', 'rug')) rec('carpet-cleaning');
  const bathroom = has(t, 'bathroom', 'washroom', 'toilet', 'tiles', 'restroom');
  const kitchen = has(t, 'kitchen', 'chimney', 'cabinet', 'slab');
  const specific = bathroom || kitchen || hits.length > 0;
  if (cleaning && (has(t, 'whole', 'entire', 'full home', 'full house', 'move in', 'move out', 'moving', 'shifting', 'diwali', 'festival') || (!specific && has(t, 'house', 'home', 'flat', 'apartment'))))
    rec('full-home-deep-clean');
  else {
    if (cleaning && bathroom) rec('bathroom-deep-clean');
    if (cleaning && kitchen) rec('kitchen-deep-clean');
  }

  // Electrical (sparks route to inspection, never to a simple part swap)
  const electricalObject = has(t, 'switch', 'socket', 'plug', 'switchboard');
  if (has(t, 'spark', 'smoke', 'burning', 'shock', 'melt', 'mcb', 'trip', 'wiring', 'wire', 'short circuit', 'fuse', 'voltage', 'fluctuat', 'earthing', 'power cut'))
    rec('electrical-inspection');
  // A specific fault (loose, broken, replace) is a part repair; a vague "not working" needs an inspection first.
  else if (electricalObject) rec(has(t, 'loose', 'broken', 'crack', 'replace', 'change', 'repair', 'fix', 'install') ? 'switch-socket-repair' : 'electrical-inspection');
  if (has(t, 'fan')) rec('fan-repair');
  if (has(t, 'light', 'bulb', 'tubelight', 'lamp', 'chandelier') && !cleaning) rec('light-fitting');

  // Plumbing (skip when this clause is about cleaning the same room)
  if (!cleaning) {
    const drain = has(t, 'drain', 'clog', 'block', 'choke', 'overflow');
    if (drain) rec('drain-blockage');
    if (has(t, 'flush', 'cistern', 'commode') || (has(t, 'toilet') && has(t, ...PROBLEM))) rec('toilet-repair');
    if (has(t, 'tap', 'taps', 'faucet', 'pipe', 'mixer', 'shower', 'plumb') || (!drain && has(t, 'leak', 'drip') && has(t, 'sink', 'kitchen', 'bathroom', 'basin', 'burst')))
      rec('tap-leak-repair');
  }

  // Pest control
  if (has(t, 'bedbug')) rec('bed-bug-control');
  else if (has(t, 'termite')) rec('termite-control');
  else if (has(t, 'cockroach', 'roach', 'ant', 'ants', 'spider', 'silverfish', 'pest', 'insect', 'keeda')) rec('general-pest-control');

  // Carpentry
  if (has(t, 'assembl', 'flat pack', 'ikea', 'mount', 'install shel', 'put together')) rec('furniture-assembly');
  else {
    if (has(t, 'door', 'lock', 'latch')) rec('door-lock-repair');
    if (!cleaning && has(t, 'drawer', 'cupboard', 'wardrobe', 'hinge', 'cot', 'bed', 'table', 'chair', 'cabinet', 'shelf', 'furniture')) rec('furniture-repair');
  }

  // Salon
  if (has(t, 'wax', 'facial', 'thread', 'manicure', 'pedicure', 'cleanup', 'bleach', 'eyebrow')) rec('salon-women-classic');
  if (has(t, 'hair spa', 'blow dry', 'blowdry', 'hair colour', 'hair color')) rec('salon-women-haircare');
  if (has(t, 'beard', 'shave')) rec('men-grooming');
  else if (has(t, 'haircut', 'hair trim', 'trim my hair')) {
    if (has(t, 'husband', 'son', 'father', 'dad', 'boy', 'brother', 'him', 'men', 'man')) rec('men-haircut');
    else if (has(t, 'wife', 'daughter', 'mother', 'mom', 'mum', 'her', 'women', 'woman', 'ladies', 'girl')) rec('salon-women-haircare');
    else hits.push({ kind: 'clarify', clarification: {
      question: 'Who is the haircut for?', context: issue,
      options: [
        { label: 'For a woman', serviceId: 'salon-women-haircare', issue: 'Haircut for a woman' },
        { label: 'For a man', serviceId: 'men-haircut', issue: 'Haircut for a man' },
      ] } });
  }
  if (hits.length) return hits;

  // Known out-of-catalogue requests
  const unsupported: [string[], string][] = [
    [['gas', 'lpg', 'cylinder'], 'Gas supply issues are handled by your gas distributor, not a home-service booking.'],
    [['paint', 'whitewash', 'wall colour', 'wall color'], 'Painting is not in this demo catalogue.'],
    [['car', 'bike', 'scooter', 'vehicle'], 'Vehicle services are not offered.'],
    [['laptop', 'computer', 'phone', 'mobile', 'tv', 'television', 'microwave', 'oven', 'geyser', 'heater', 'dishwasher', 'chimney'], 'This appliance is not in the demo catalogue yet.'],
    [['cook', 'maid', 'nanny', 'babysit', 'driver', 'caretaker'], 'Domestic staff hiring is not offered.'],
    [['internet', 'wifi', 'broadband'], 'Internet and Wi-Fi issues are handled by your internet provider.'],
    [['garden', 'lawn', 'plant'], 'Gardening is not offered.'],
    [['packers', 'movers', 'packing'], 'Packing and moving is not offered.'],
    [['ceiling', 'seepage', 'damp', 'waterproof'], 'Waterproofing and seepage repair are not in this demo catalogue.'],
  ];
  const known = unsupported.find(([ws]) => has(t, ...ws));
  if (known) return [{ kind: 'unsupported', reason: known[1] }];

  const STOP = new Set(['my', 'the', 'a', 'an', 'is', 'are', 'and', 'also', 'please', 'need', 'needs', 'want', 'help', 'with', 'in', 'of', 'to', 'it', 'i', 'we', 'our', 'hi', 'hello', 'thanks', 'thank', 'you', 'some', 'get', 'done', 'can', 'someone', 'come', 'home', 'house', 'at', 'for', 'this', 'that', 'there', 'be', 'have', 'has', 'very', 'really', 'urgent', 'urgently', 'today', 'tomorrow', 'asap', 'so', 'too', 'morning', 'evening', 'afternoon', 'night', 'weekend', 'soon', 'now', 'properly', 'again', 'quickly', 'ok', 'okay', 'pls', 'plz', 'kindly', 'all', 'done', 'by', 'on', 'or', 'just', 'thing', 'things', 'stuff', 'etc', 'bit', 'lot', 'little', 'much']);
  const meaningful = t.split(' ').filter((w) => !STOP.has(w));
  // Anything left unmatched is still reported, so no requirement disappears silently.
  if (meaningful.length >= 1) return [{ kind: 'unsupported', reason: 'We could not match this to a service. Try naming the item and the problem, e.g. “bathroom tap leaking”.' }];
  return [];
}

/** Does the text ask for work (fix, clean, unblock...) rather than just mention an object ("focus on the shower")? */
export function asksForWork(text: string): boolean {
  return has(normalize(text), ...PROBLEM, ...CLEAN, 'fix', 'repair', 'replac', 'install', 'block', 'service', 'treat', 'spray', 'assembl', 'mount', 'paint', 'polish', 'cut', 'trim', 'wax', 'cockroach', 'roach', 'termite', 'bedbug', 'pest', 'insect', 'spider');
}

// ---- quantities ----

const NUMBER_WORDS: Record<string, number> = { one: 1, two: 2, both: 2, pair: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10 };
const TIME_WORDS = ['day', 'days', 'week', 'weeks', 'hour', 'hours', 'month', 'months', 'year', 'years', 'time', 'times', 'bhk', 'seater', 'seats'];
const FURNITURE = ['chair', 'table', 'drawer', 'cupboard', 'wardrobe', 'cabinet', 'shel', 'bed', 'cot', 'item', 'piece'];
const PEOPLE = ['person', 'people', 'men', 'boy', 'son', 'kid', 'guy'];
/** Nouns that count units of each per-unit service ("2 ACs", "both bathrooms"). */
const UNIT_NOUNS: Record<string, string[]> = {
  'ac-service': ['ac'], 'water-purifier-service': ['purifier'], 'bathroom-deep-clean': ['bathroom', 'washroom', 'toilet'],
  'kitchen-deep-clean': ['kitchen'], 'carpet-cleaning': ['carpet', 'rug'], 'tap-leak-repair': ['tap', 'faucet', 'mixer'],
  'drain-blockage': ['drain'], 'toilet-repair': ['toilet', 'flush', 'commode'], 'switch-socket-repair': ['switch', 'socket', 'plug'],
  'fan-repair': ['fan'], 'light-fitting': ['light', 'fitting', 'tubelight', 'bulb', 'lamp'], 'furniture-repair': FURNITURE,
  'door-lock-repair': ['door', 'lock'], 'furniture-assembly': FURNITURE, 'men-haircut': PEOPLE, 'men-grooming': PEOPLE,
};

const isNoun = (token: string, noun: string) => (noun.length <= 2 ? token === noun : token.startsWith(noun) && token.length <= noun.length + 3);

/** A count written right before the unit noun (one adjective allowed). Durations like "3 days" never count. */
export function quantityIn(normalized: string, serviceId: string): number {
  const nouns = UNIT_NOUNS[serviceId];
  if (!nouns) return 1;
  const tokens = normalized.split(' ');
  for (let i = 0; i < tokens.length; i++) {
    const n = /^\d{1,2}$/.test(tokens[i]!) ? Number(tokens[i]) : NUMBER_WORDS[tokens[i]!];
    if (!n) continue;
    for (const next of tokens.slice(i + 1, i + 3)) {
      if (TIME_WORDS.includes(next)) break;
      if (nouns.some((noun) => isNoun(next, noun))) return clampQuantity(serviceId, n);
    }
  }
  return 1;
}

// ---- assembling a result ----

const SPLIT = /[.;,!?\n]+|\s+(?:and|also|plus|but|then|&)\s+/i;

const tidy = (s: string) => {
  const t = s.trim().replace(/\s+/g, ' ');
  return t.charAt(0).toUpperCase() + t.slice(1);
};

export function reasonFor(serviceId: string, issue: string): string {
  const s = getService(serviceId);
  return s.inspection
    ? `You mentioned “${issue}”. A technician will inspect it, explain the likely cause and quote before any repair — we can’t diagnose the exact fault from a description.`
    : `You mentioned “${issue}”. ${s.description}`;
}

/** Merge recommendations for the same catalogue service and drop anything not in the catalogue. */
export function mergeRecommendations(recs: Recommendation[]): Recommendation[] {
  const out = new Map<string, Recommendation>();
  for (const r of recs) {
    if (!isServiceId(r.serviceId)) continue;
    const prev = out.get(r.serviceId);
    if (!prev) {
      out.set(r.serviceId, { ...r, issues: [...new Set(r.issues)], quantity: clampQuantity(r.serviceId, r.quantity ?? 1) });
      continue;
    }
    // Distinct issues for a per-unit service are separate units (kitchen tap + bathroom tap = 2 taps).
    const fresh = r.issues.filter((i) => !prev.issues.includes(i));
    if (fresh.length) prev.quantity = clampQuantity(r.serviceId, (prev.quantity ?? 1) + (r.quantity ?? 1));
    prev.issues = [...prev.issues, ...fresh];
    prev.added = prev.added && r.added;
  }
  return [...out.values()];
}

export function matchText(text: string): AssistantResult {
  const parts = text.split(SPLIT).map((p) => p?.trim() ?? '').filter(Boolean);
  const recs: Recommendation[] = [];
  const clarifications: Clarification[] = [];
  const unsupported: Unsupported[] = [];

  parts.forEach((part, i) => {
    let t = normalize(part);
    let hits = matchClause(t, tidy(part));
    // "Kitchen and bathroom need cleaning": a bare object borrows the action from the next clause.
    const next = parts[i + 1];
    if (next && t.split(' ').length <= 2 && (hits.length === 0 || hits.every((h) => h.kind === 'unsupported'))) {
      const joined = `${t} ${normalize(next)}`;
      // keep only the hits that concern this clause's object, not the borrowed one
      const own = matchClause(normalize(next), tidy(next)).map((h) => (h.kind === 'rec' ? h.serviceId : ''));
      const borrowed = matchClause(joined, tidy(part)).filter((h) => h.kind === 'rec' && !own.includes(h.serviceId));
      // Borrowing found nothing: keep the original (unsupported) result so the requirement is still reported.
      if (borrowed.length) [t, hits] = [joined, borrowed];
    }
    for (const h of hits) {
      if (h.kind === 'rec') recs.push({ serviceId: h.serviceId, issues: [h.issue], reason: reasonFor(h.serviceId, h.issue), quantity: quantityIn(t, h.serviceId) });
      else if (h.kind === 'clarify') clarifications.push({ ...h.clarification, id: `clarify-${clarifications.length + 1}` });
      else unsupported.push({ text: tidy(part), reason: h.reason });
    }
  });

  const safety = detectSafety(text);
  if (safety.some((s) => s.kind === 'gas') && !unsupported.some((u) => /gas/i.test(u.text)))
    unsupported.unshift({ text: 'Gas leak', reason: 'Gas leaks need your gas distributor’s emergency service, not a home-service booking.' });

  const merged = mergeRecommendations(recs);
  // Reasons for merged items cover every issue.
  for (const r of merged) r.reason = reasonFor(r.serviceId, r.issues.join('; '));
  return { mode: 'fallback', recommendations: merged, clarifications, unsupported, safety };
}

/** Resolve a clarification with the chosen option; the result never auto-books anything. */
export function answerClarification(result: AssistantResult, clarificationId: string, optionLabel: string): AssistantResult {
  const c = result.clarifications.find((x) => x.id === clarificationId);
  const opt = c?.options.find((o) => o.label === optionLabel);
  if (!c || !opt) return result;
  const rest = result.clarifications.filter((x) => x.id !== clarificationId);
  if (!opt.serviceId || !isServiceId(opt.serviceId)) {
    return { ...result, clarifications: rest, unsupported: [...result.unsupported, { text: c.context, reason: 'No matching service for this answer.' }] };
  }
  const recommendations = mergeRecommendations([
    ...result.recommendations,
    { serviceId: opt.serviceId, issues: [opt.issue], reason: reasonFor(opt.serviceId, opt.issue) },
  ]);
  return { ...result, clarifications: rest, recommendations };
}
