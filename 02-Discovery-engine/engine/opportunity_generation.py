"""Generate tentative opportunities from specific, rechecked observations."""
import hashlib
import json
import re
from .analysis import question_only
from .config import ROOT
from .discovery import observation_index, _groups
from .evidence import review_claims
from .schemas import OpportunityProposalResponse
from providers.client import request_json,ProviderError

PROMPT=(ROOT/'prompts'/'opportunity_v1.txt').read_text(encoding='utf-8')


def proposal_context(snapshot,themes,provider,model):
    values=[(t.get('theme_id'),t.get('name'),sorted(t.get('supporting_observation_ids',[])),
             sorted(t.get('contradicting_observation_ids',[]))) for t in themes]
    return hashlib.sha256(json.dumps([snapshot,values,provider,model,PROMPT],ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def generate_opportunity_proposals(themes,rows,provider,model,*,secrets=None,requester=request_json,callback=None):
    """Never return a proposal whose observed claim lacks checked source quotes."""
    index=observation_index(rows); output=[]; errors=[]; used_questions=set()
    usage={'input_tokens':0,'output_tokens':0}
    kwargs={'secrets':secrets}
    if provider in ('ollama','gemini'): kwargs['schema']=OpportunityProposalResponse.model_json_schema()
    for number,t in enumerate(themes,1):
        if t.get('review_status')=='rejected': continue
        obs=[]
        for oid in t.get('supporting_observation_ids',[]):
            if oid not in index: continue
            v=index[oid]; intent=v['row'].get('feedback_intent','unknown')
            if intent not in ('customer_experience','prospective_enquiry'): continue
            obs.append({'observation_id':oid,'review_id':v['row']['review_id'],'intent':intent,
                        'statement':v['observation']['statement'],'quote':v['observation']['quote'],
                        'service_category':v['row'].get('service_category',[])})
        seen_problem=set()
        for batch in _groups(obs,PROMPT,'observations',provider,5):
            try:
                payload,tokens=requester(provider,model,PROMPT,{'theme':{'name':t['name'],'description':t.get('description','')},'observations':batch},**kwargs)
                proposals=OpportunityProposalResponse.model_validate(payload).proposals
                for k in usage: usage[k]+=tokens.get(k,0) or 0
                allowed={o['observation_id'] for o in batch}
                for proposal in proposals[:1]:
                    p=proposal.model_dump()
                    ids=list(dict.fromkeys(i for i in p['supporting_observation_ids'] if i in allowed))
                    qs=list(dict.fromkeys(q.strip() for q in p['research_questions'] if q.strip().endswith('?')))
                    qs=[q for q in qs if ' '.join(q.casefold().split()) not in used_questions][:4]
                    if not ids or len(qs)<2: continue
                    if not re.search(r'(?i)\b(?:may|might|could|possibly|hypothesis)\b',p['hypothesis']): continue
                    if re.search(r'(?i)\b(?:causes?|caused|leads? to|results? in|will (?:churn|return|rebook))\b',p['hypothesis']): continue
                    if p['opportunity_type']!='research_gap' and any(index[i]['row'].get('feedback_intent')!='customer_experience' or question_only(index[i]['observation']['quote']) for i in ids): continue
                    if any(question_only(index[i]['observation']['quote']) for i in ids) and not re.search(r'(?i)\b(?:ask\w*|question\w*|enquir\w*|quer\w*|request\w*)\b',p['observed_problem']): continue
                    key=' '.join(p['observed_problem'].casefold().split())
                    if key in seen_problem: continue
                    supported=[]
                    for oid in ids:
                        v=index[oid]
                        role,checked,tokens=review_claims(v['row'],[{'claim_id':oid,'statement':p['observed_problem'],'quote':v['observation']['quote']}],provider,model,secrets=secrets,requester=requester)
                        for k in usage: usage[k]+=tokens.get(k,0) or 0
                        if checked and checked[0].get('exact_quote') and checked[0].get('semantic_status')=='supported' and role.get('respondent_type') not in ('service_professional','unrelated'):
                            supported.append(oid)
                    if not supported: continue
                    p['supporting_observation_ids']=supported
                    p['research_questions']=qs
                    p['theme_id']=t['theme_id']
                    p['hypothesis_status']='unvalidated hypothesis; causal effect not established'
                    p['review_note']='AI-reviewed evidence requires human verification.'
                    output.append(p); seen_problem.add(key)
                    used_questions.update(' '.join(q.casefold().split()) for q in qs)
            except (ValueError,TypeError,ProviderError) as exc:
                errors.append({'theme_id':t.get('theme_id',''),'theme':t.get('name',''),'reason':f'Opportunity generation unavailable ({type(exc).__name__}).'})
        if callback: callback(number,len(themes))
    return output,{'errors':errors,**usage}
