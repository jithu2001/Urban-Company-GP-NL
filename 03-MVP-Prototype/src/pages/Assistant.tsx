import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { Search, Sparkles } from 'lucide-react';
import { useStore } from '../state/store';
import { useTrackOnce } from '../state/flows';
import { analyse, MAX_LEN, validateDescription } from '../lib/assistant';
import { mergeRecommendations } from '../lib/matcher';
import { track, uid } from '../lib/analytics';
import type { AssistantResult, AssistantSession } from '../types';
import { Button, Notice, PageHeader, Skeleton } from '../components/ui';

const EXAMPLES = [
  'My AC is not cooling properly, the kitchen tap keeps leaking, the bedroom switch is not working and the sofa needs cleaning.',
  'Service 2 ACs before summer, deep clean both bathrooms, and 3 ceiling fans are very slow.',
  'My washing machine is not working properly.',
  'Cockroaches in the kitchen and the bathroom drain is blocked',
];

function combine(a: AssistantResult, b: AssistantResult): AssistantResult {
  return {
    mode: a.mode === 'ai' && b.mode === 'ai' ? 'ai' : b.mode,
    recommendations: mergeRecommendations([...a.recommendations, ...b.recommendations]),
    clarifications: [...a.clarifications, ...b.clarifications.map((c) => ({ ...c, id: `${c.id}-${uid('x')}` }))],
    unsupported: [...a.unsupported, ...b.unsupported],
    safety: [...a.safety, ...b.safety.filter((s) => !a.safety.some((x) => x.kind === s.kind))],
    note: b.note ?? a.note,
  };
}

export function AssistantPage() {
  const { state, setAssistant } = useStore();
  const nav = useNavigate();
  const location = useLocation() as { state?: { text?: string; autoSubmit?: boolean } | null };
  const [params] = useSearchParams();
  const mode: 'new' | 'edit' | 'add' = params.get('mode') === 'add' && state.assistant ? 'add' : params.get('mode') === 'edit' && state.assistant ? 'edit' : 'new';
  const [text, setText] = useState(location.state?.text ?? (mode === 'edit' ? state.assistant!.text : ''));
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const autoDone = useRef(false);
  useTrackOnce('ai_assistant_opened', { props: { entry: mode === 'new' ? 'assistant_page' : mode } }, !location.state?.autoSubmit);

  const run = async (input: string) => {
    const err = validateDescription(input);
    if (err) return setError(err);
    setError(null);
    setLoading(true);
    const flowId = mode === 'new' ? uid('flow') : state.assistant!.flowId;
    track('household_issues_submitted', { flowId, props: { chars: input.trim().length, mode } });
    if (mode === 'edit') track('recommendation_edited', { flowId, props: { kind: 'description' } });
    const result = await analyse(input);
    const matchedRequirements = result.recommendations.reduce((n, r) => n + r.issues.length, 0);
    track('services_recommended', {
      flowId,
      props: { requirements: matchedRequirements + result.clarifications.length + result.unsupported.length, matchedRequirements,
        units: result.recommendations.reduce((n, r) => n + (r.quantity ?? 1), 0),
        count: result.recommendations.length, serviceIds: result.recommendations.map((r) => r.serviceId).join(','), mode: result.mode, clarifications: result.clarifications.length, unsupported: result.unsupported.length, safety: result.safety.map((s) => s.kind).join(',') },
    });
    for (const c of result.clarifications) track('clarification_requested', { flowId, props: { question: c.question } });

    const prev = state.assistant;
    const merged = mode === 'add' && prev ? combine(prev.result, result) : result;
    const selected: Record<string, boolean> = {};
    for (const r of merged.recommendations) selected[r.serviceId] = mode === 'add' && prev ? (prev.selected[r.serviceId] ?? true) : true;
    const session: AssistantSession = {
      flowId,
      text: mode === 'add' && prev ? `${prev.text}\n${input.trim()}` : input.trim(),
      result: merged,
      answered: mode === 'add' && prev ? prev.answered : {},
      selected,
      removed: mode === 'add' && prev ? prev.removed : [],
    };
    setAssistant(session);
    setLoading(false);
    nav(merged.clarifications.length ? '/assistant/clarify' : '/assistant/results', { replace: true });
  };

  useEffect(() => {
    if (location.state?.autoSubmit && location.state.text && !autoDone.current) {
      autoDone.current = true;
      void run(location.state.text);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void run(text);
  };

  const title = mode === 'add' ? 'Add another requirement' : mode === 'edit' ? 'Edit your description' : 'Home assistant';

  return (
    <div className="animate-in flex flex-1 flex-col">
      <PageHeader title={title} />
      {loading ? (
        <div className="space-y-4 p-4" aria-live="polite" aria-busy="true">
          <p className="flex items-center gap-2 text-sm text-neutral-600"><Sparkles aria-hidden className="h-4 w-4 text-brand-500" />Reading each requirement and matching it to our catalogue…</p>
          {[0, 1, 2].map((i) => (
            <div key={i} className="flex gap-3 rounded-2xl border border-neutral-100 p-3">
              <Skeleton className="h-16 w-16" />
              <div className="flex-1 space-y-2"><Skeleton className="h-4 w-2/3" /><Skeleton className="h-3 w-full" /><Skeleton className="h-3 w-1/2" /></div>
            </div>
          ))}
        </div>
      ) : (
        <form onSubmit={submit} className="flex flex-1 flex-col p-4" noValidate>
          <h2 className="text-xl font-semibold tracking-tight">{mode === 'add' ? 'What else needs attention?' : 'What can we help you with today?'}</h2>
          <p className="mt-1 text-sm text-neutral-600">List everything in one go — several jobs, quantities, in your own words. We’ll plan each one as its own visit.</p>
          <label htmlFor="issue" className="sr-only">Describe what needs attention at home</label>
          <textarea id="issue" rows={5} maxLength={MAX_LEN} value={text} autoFocus
            onChange={(e) => { setText(e.target.value); setError(null); }}
            placeholder="My AC isn't cooling, the kitchen tap is leaking and my sofa needs cleaning..."
            aria-invalid={!!error} aria-describedby="issue-help"
            className="mt-4 w-full resize-none rounded-xl border border-neutral-300 p-3 text-[15px] placeholder:text-neutral-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100" />
          <div id="issue-help" className="mt-1 flex justify-between text-xs">
            <span role="alert" className="text-red-700">{error}</span>
            <span className="text-neutral-400">{text.length}/{MAX_LEN}</span>
          </div>
          {mode === 'new' && (
            <div className="mt-4">
              <p className="mb-2 text-xs font-medium text-neutral-500">Try an example</p>
              <div className="flex flex-col gap-2">
                {EXAMPLES.map((ex) => (
                  <button key={ex} type="button" onClick={() => setText(ex)} className="rounded-xl border border-neutral-200 px-3 py-2 text-left text-sm text-neutral-700 hover:border-neutral-400">{ex}</button>
                ))}
              </div>
            </div>
          )}
          <div className="mt-4">
            <Notice>We suggest services from our catalogue — we can’t diagnose faults remotely, and nothing is booked until you confirm.</Notice>
          </div>
          <div className="mt-auto pt-6">
            <Button type="submit" variant="brand" size="lg"><Search aria-hidden className="h-4 w-4" />Find services</Button>
          </div>
        </form>
      )}
    </div>
  );
}
