"""Conservative, auditable quote and semantic checks for observations and themes.

The second model pass is an independent *AI judgment*, not proof or human
verification. Unknown and failed checks are retained for manual review.
"""
import hashlib
import json
import re
from pydantic import ValidationError
from .config import ROOT, EVIDENCE_VERSION
from .schemas import EvidenceReviewResponse
from .ingestion import redact
from providers.client import ProviderError, request_json

PROMPT=(ROOT/'prompts'/f'{EVIDENCE_VERSION}.txt').read_text(encoding='utf-8')
# High-recall guard: worker-pay discussion is not automatically a customer
# complaint even if the role classifier mistakes Romanized Hindi for a review.
WORKER_PAY=re.compile(r'(?i)\b(?:salary|salaries|selrry|selary|salery|sallery|wages?|earnings?|commission|partner\s+(?:payment|pay|income))\b|वेतन|पगार|कमाई')


def observation_id(review_id, statement, quote):
    value=json.dumps([review_id,statement,quote],ensure_ascii=False,separators=(',',':'))
    return 'obs_'+hashlib.sha256(value.encode()).hexdigest()[:20]


def prepare_observations(row, observations):
    prepared=[]
    seen=set()
    for item in observations:
        item=item.model_dump() if hasattr(item,'model_dump') else dict(item)
        statement=redact(item.get('statement',''))
        quote=item.get('quote','') or ''
        if not statement: continue
        oid=observation_id(row['review_id'],statement,quote)
        if oid in seen: continue
        seen.add(oid)
        exact=bool(quote and quote in row.get('review_text',''))
        prepared.append({'observation_id':oid,'review_id':row['review_id'],'statement':statement,'quote':quote,
                         'kind':item.get('kind','other'),'exact_quote':exact,
                         'semantic_status':'pending' if exact else 'uncertain',
                         'semantic_reason':'' if exact else ('Quote was not provided.' if not quote else 'Quote is not an exact substring of the feedback.')})
    return prepared


def review_claims(row, claims, provider, model, *, secrets=None, requester=request_json):
    """Check exact quotes first, then ask a second model pass about meaning and role.

    Returns role, checked claims, and token use. A failed/partial semantic pass is
    uncertain, never silently accepted. Claims can be observation or theme links.
    """
    checked=[]
    for c in claims:
        item=dict(c)
        item['exact_quote']=bool(item.get('quote') and item['quote'] in row.get('review_text',''))
        item['semantic_status']='pending' if item['exact_quote'] else 'uncertain'
        item['semantic_reason']='' if item['exact_quote'] else 'Quote is missing or not an exact substring of the feedback.'
        checked.append(item)
    pending=[c for c in checked if c['exact_quote']]
    usage={'input_tokens':0,'output_tokens':0}
    role={'respondent_type':'unknown','role_quote':'','role_reason':'No evidence-based role assessment.'}
    if not pending:
        return role,checked,usage
    # Keep each request bounded for the configured local model; never truncate a
    # review or quote to manufacture a match. Oversized requests stay uncertain.
    groups=[]; group=[]
    for item in pending:
        public={k:item.get(k,'') for k in ('claim_id','statement','quote')}
        candidate=group+[public]
        payload={'review_text':row.get('review_text',''),'claims':candidate}
        size=len(PROMPT.encode('utf-8'))+len(json.dumps(payload,ensure_ascii=False).encode('utf-8'))
        if group and (len(candidate)>5 or (provider=='ollama' and size>6000)):
            groups.append(group); group=[public]
        else:
            group=candidate
    if group: groups.append(group)
    by_id={c['claim_id']:c for c in checked}
    roles=[]
    for group in groups:
        payload={'review_text':row.get('review_text',''),'claims':group}
        kwargs={'secrets':secrets}
        if provider in ('ollama','gemini'): kwargs['schema']=EvidenceReviewResponse.model_json_schema()
        try:
            result,tokens=requester(provider,model,PROMPT,payload,**kwargs)
            review=EvidenceReviewResponse.model_validate(result)
            ids=[j.claim_id for j in review.judgments]
            expected={c['claim_id'] for c in group}
            if len(ids)!=len(expected) or len(ids)!=len(set(ids)) or set(ids)!=expected:
                raise ValueError('Semantic review did not return one result for each claim.')
            for judgment in review.judgments:
                target=by_id[judgment.claim_id]
                target['semantic_status']=judgment.verdict
                target['semantic_reason']=redact(judgment.reason)
            if review.role_quote and review.role_quote in row.get('review_text',''):
                roles.append({'respondent_type':review.respondent_type,'role_quote':review.role_quote,'role_reason':redact(review.role_reason)})
            for k in usage: usage[k]+=tokens.get(k,0) or 0
        except (ProviderError,ValidationError,ValueError,TypeError) as exc:
            for c in group:
                by_id[c['claim_id']]['semantic_status']='uncertain'
                by_id[c['claim_id']]['semantic_reason']=f'AI evidence review unavailable ({type(exc).__name__}); manual review required.'
    role_types={r['respondent_type'] for r in roles}
    if len(role_types)==1 and roles:
        role=roles[0]
    elif len(role_types)>1:
        role={'respondent_type':'unknown','role_quote':'','role_reason':'AI role assessments disagreed; manual review required.'}
    return role,checked,usage


def classify_eligibility(item):
    """Return explicit analysis disposition; ambiguous work stays inspectable."""
    groups=set(item.get('relevance_groups') or [])
    extracted=item.get('respondent_type','unknown')
    reviewed=item.get('reviewed_respondent_type','unknown')
    role_quote=item.get('role_quote','')
    review_text=item.get('review_text','')
    if extracted=='service_professional' or reviewed=='service_professional' or 'service_professional_feedback' in groups:
        return 'excluded_professional','Professional-side feedback; not customer retention evidence.'
    if WORKER_PAY.search(review_text):
        return 'manual_review','Worker pay or employment may be discussed; verify the writer and context before using as customer evidence.'
    if extracted=='unrelated' or reviewed=='unrelated' or ('irrelevant' in groups and len(groups)==1):
        return 'excluded_unrelated','Comment appears unrelated to customer service behavior.'
    if not role_quote or extracted not in ('customer','prospective_customer') or reviewed!=extracted:
        return 'manual_review','Customer or prospective-customer identity is unclear or AI role assessments disagree.'
    if not any(o.get('semantic_status')=='supported' and o.get('exact_quote') for o in item.get('observations',[])):
        return 'manual_review','No observation has both an exact quote and an AI-supported semantic check.'
    if extracted=='prospective_customer':
        return 'eligible_prospective','Prospective-customer discussion; eligible for themes, not proof of an existing customer or repeat.'
    return 'eligible_customer','Customer feedback with at least one AI-supported quoted observation.'
