"""LLM-supported, evidence-linked theme discovery and deterministic scoring."""
from collections import Counter
import hashlib
import json
import re
from .analysis import is_relevant
from .config import ROOT, THEME_VERSION
from .schemas import ThemeResponse
from providers.client import request_json

THEME_PROMPT=(ROOT/'prompts'/f'{THEME_VERSION}.txt').read_text(encoding='utf-8')
WEIGHTS={'frequency':.25,'specificity':.20,'cross_source':.15,'user_impact':.15,'addressability':.15,'metric_relevance':.10}

def snapshot_hash(rows,provider,model):
    data=[(r['review_id'],r.get('evidence_quote',''),r.get('opportunity_theme','')) for r in rows]
    return hashlib.sha256(json.dumps([data,provider,model,THEME_VERSION,THEME_PROMPT],ensure_ascii=False).encode()).hexdigest()

def generate_themes(rows, provider, model, *, secrets=None, requester=request_json, chunk_size=25, callback=None):
    valid=[r for r in rows if is_relevant(r) and r.get('evidence_valid') and r.get('evidence_quote')]
    indexed={r['review_id']:r for r in valid}
    themes=[]; usage={'input_tokens':0,'output_tokens':0}
    for start in range(0,len(valid),chunk_size):
        batch=valid[start:start+chunk_size]
        payload=[{k:r.get(k,'') for k in ('review_id','evidence_quote','opportunity_theme','unmet_need','repeat_barrier','repeat_driver','metric_stage','service_experience','source')} for r in batch]
        result,tokens=requester(provider,model,THEME_PROMPT,{'observations':payload},secrets=secrets)
        parsed=ThemeResponse.model_validate(result)
        batch_ids={r['review_id'] for r in batch}
        for theme in parsed.themes:
            t=theme.model_dump()
            t['supporting_ids']=list(dict.fromkeys(i for i in t['supporting_ids'] if i in batch_ids))
            t['contradicting_ids']=list(dict.fromkeys(i for i in t['contradicting_ids'] if i in batch_ids and i not in t['supporting_ids']))
            if t['supporting_ids']: themes.append(t)
        for k in usage: usage[k]+=tokens.get(k,0) or 0
        if callback: callback(min(start+len(batch),len(valid)),len(valid))
    # Request semantic consolidation over theme descriptions, never over the full review dataset.
    if len(themes)>1:
        consolidated,tokens=requester(provider,model,THEME_PROMPT+'\nConsolidate semantically overlapping candidate themes. The observations are candidate themes, preserve their supplied supporting_ids and contradicting_ids, and use only those IDs.', {'candidate_themes':themes}, secrets=secrets)
        parsed=ThemeResponse.model_validate(consolidated)
        merged=[]
        for theme in parsed.themes:
            t=theme.model_dump()
            t['supporting_ids']=list(dict.fromkeys(i for i in t['supporting_ids'] if i in indexed))
            t['contradicting_ids']=list(dict.fromkeys(i for i in t['contradicting_ids'] if i in indexed and i not in t['supporting_ids']))
            if t['supporting_ids']: merged.append(t)
        if merged: themes=merged
        for k in usage: usage[k]+=tokens.get(k,0) or 0
    return themes,usage

def score_themes(themes, rows, weights=WEIGHTS):
    by_id={r['review_id']:r for r in rows if is_relevant(r)}
    denom=len(by_id)
    out=[]
    total=sum(max(0,float(weights.get(k,0))) for k in WEIGHTS)
    if not total: raise ValueError('At least one scoring weight must be positive')
    for i,t in enumerate(themes,1):
        ids=list(dict.fromkeys(x for x in t.get('supporting_ids',[]) if x in by_id and by_id[x].get('evidence_valid')))
        contradictions=list(dict.fromkeys(x for x in t.get('contradicting_ids',[]) if x in by_id and by_id[x].get('evidence_valid') and x not in ids))
        if not ids: continue
        platforms=sorted({by_id[x]['source'] for x in ids})
        direct=sum(by_id[x].get('evidence_type')=='direct statement' and by_id[x].get('confidence')=='high' for x in ids)
        impact={'low':.25,'medium':.5,'high':1,'unknown':0}.get(t.get('potential_user_impact'),0)
        dimensions={'frequency':len(ids)/denom if denom else 0,
                    'specificity':direct/len(ids), 'cross_source':min(len(platforms)/3,1),
                    'user_impact':impact, 'addressability':{'yes':1,'partial':.5,'no':0,'unknown':0}.get(t.get('customer_side_addressable'),0),
                    'metric_relevance':0 if t.get('metric_stage') in ('unknown',None,'') else 1}
        score=100*sum(dimensions[k]*max(0,float(weights.get(k,0)))/total for k in WEIGHTS)
        scope=bool(t.get('out_of_scope')) or bool(re.search(r'\b(discounts?|coupons?|memberships?|pricing|professional earnings|professional management)\b', ' '.join(str(t.get(k,'')) for k in ('name','description','root_cause_hypothesis')),re.I))
        out.append({**t,'opportunity_id':f'OPP-{i:03d}', 'supporting_ids':ids, 'contradicting_ids':contradictions,
                    'supporting_count':len(ids),'denominator':denom,'evidence_percent':round(100*len(ids)/denom,2) if denom else 0,
                    'supporting_platforms':platforms,'service_categories':sorted({c for x in ids for c in by_id[x].get('service_category',[])}),
                    'supporting_evidence': [f"{x} | {by_id[x].get('source_url','')} | {by_id[x].get('evidence_quote','')}" for x in ids],
                    'contradicting_evidence': [f"{x} | {by_id[x].get('source_url','')} | {by_id[x].get('evidence_quote','')}" for x in contradictions],
                    'evidence_strength':f'{direct}/{len(ids)} high-confidence direct', 'score_dimensions':dimensions,
                    'priority_score':round(score,1), 'out_of_scope':scope})
    return sorted(out,key=lambda x:(x['out_of_scope'],-x['priority_score']))

def source_theme_counts(themes,rows):
    by_id={r['review_id']:r for r in rows if is_relevant(r)}
    denominators=Counter(r['source'] for r in by_id.values())
    return [{'theme':t['name'],'source':source,'supporting_count':sum(by_id[i]['source']==source for i in t['supporting_ids'] if i in by_id),
             'denominator':n,'percentage':100*sum(by_id[i]['source']==source for i in t['supporting_ids'] if i in by_id)/n}
            for t in themes for source,n in denominators.items()]
