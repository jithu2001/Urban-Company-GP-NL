import { useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { MessageCircleQuestion } from 'lucide-react';
import { useStore } from '../state/store';
import { answerClarification } from '../lib/matcher';
import { track } from '../lib/analytics';
import { Button, PageHeader, StickyFooter, cx } from '../components/ui';

export function ClarifyPage() {
  const { state, setAssistant } = useStore();
  const nav = useNavigate();
  const [choice, setChoice] = useState<string | null>(null);
  const session = state.assistant;
  const c = session?.result.clarifications[0];
  if (!session) return <Navigate to="/assistant" replace />;
  if (!c) return <Navigate to="/assistant/results" replace />;

  const total = session.result.clarifications.length + Object.keys(session.answered).length;
  const step = Object.keys(session.answered).length + 1;

  const answer = () => {
    if (!choice) return;
    const result = answerClarification(session.result, c.id, choice);
    track('clarification_answered', { flowId: session.flowId, props: { question: c.question, answer: choice, serviceId: c.options.find((o) => o.label === choice)?.serviceId ?? null } });
    const selected = { ...session.selected };
    for (const r of result.recommendations) if (!(r.serviceId in selected)) selected[r.serviceId] = true;
    setAssistant({ ...session, result, selected, answered: { ...session.answered, [c.id]: choice } });
    setChoice(null);
    if (!result.clarifications.length) nav('/assistant/results', { replace: true });
  };

  const skip = () => {
    track('clarification_skipped', { flowId: session.flowId, props: { question: c.question } });
    // A skipped question is still a requirement: keep it listed as not planned rather than dropping it.
    const unsupported = [...session.result.unsupported, { text: c.context, reason: 'You skipped the question, so nothing is planned for this. Add a service for it if you need one.' }];
    setAssistant({ ...session, result: { ...session.result, unsupported, clarifications: session.result.clarifications.slice(1) } });
    setChoice(null);
    if (session.result.clarifications.length <= 1) nav('/assistant/results', { replace: true });
  };

  return (
    <div className="animate-in flex flex-1 flex-col">
      <PageHeader title="A quick question" subtitle={total > 1 ? `Question ${step} of ${total}` : undefined} />
      <div className="flex-1 p-4">
        <div className="flex gap-3">
          <div className="self-start rounded-full bg-brand-50 p-2 text-brand-600"><MessageCircleQuestion aria-hidden className="h-5 w-5" /></div>
          <div>
            <p className="text-sm text-neutral-500">You said: “{c.context}”</p>
            <h2 className="mt-1 text-lg font-semibold" id="q">{c.question}</h2>
          </div>
        </div>
        <div role="radiogroup" aria-labelledby="q" className="mt-5 space-y-2">
          {c.options.map((o) => (
            <button key={o.label} type="button" role="radio" aria-checked={choice === o.label} onClick={() => setChoice(o.label)}
              className={cx('flex w-full items-center gap-3 rounded-xl border p-4 text-left font-medium', choice === o.label ? 'border-ink ring-1 ring-ink' : 'border-neutral-200')}>
              <span aria-hidden className={cx('h-4 w-4 rounded-full border-2', choice === o.label ? 'border-[5px] border-ink' : 'border-neutral-400')} />
              {o.label}
            </button>
          ))}
        </div>
        <p className="mt-4 text-xs text-neutral-500">This helps us pick the right visit. The professional confirms the actual cause on site.</p>
      </div>
      <StickyFooter>
        <div className="flex gap-2">
          <Button variant="secondary" className="flex-1" onClick={skip}>Skip</Button>
          <Button className="flex-[2]" disabled={!choice} onClick={answer}>Continue</Button>
        </div>
      </StickyFooter>
    </div>
  );
}
