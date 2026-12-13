"""Observation-led theme discovery with quote-level and semantic review.

Model checks are fallible; every theme remains a proposal for human review.
"""
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import hashlib
import json
import re
import unicodedata
from .analysis import is_relevant, theme_eligible
from .config import ROOT, THEME_VERSION
from .evidence import review_claims
from .schemas import ThemeCandidateResponse
from providers.client import request_json, ProviderError

THEME_PROMPT=(ROOT/'prompts'/f'{THEME_VERSION}.txt').read_text(encoding='utf-8')
WEIGHTS={'frequency':.25,'specificity':.20,'cross_source':.15,'user_impact':.15,'addressability':.15,'metric_relevance':.10}


def snapshot_hash(rows,provider,model):
    data=[(r['review_id'],r.get('eligibility',''),r.get('respondent_type',''),r.get('reviewed_respondent_type',''),
           [(o.get('observation_id'),o.get('statement'),o.get('quote'),o.get('semantic_status')) for o in r.get('observations',[])]) for r in rows]
    return hashlib.sha256(json.dumps([data,provider,model,THEME_VERSION,THEME_PROMPT],ensure_ascii=False).encode()).hexdigest()


def observation_index(rows):
    found={}
    for row in rows:
        if not theme_eligible(row): continue
        for obs in row.get('observations',[]):
            if (obs.get('observation_id') and obs.get('semantic_status')=='supported' and obs.get('exact_quote')
                    and obs.get('quote') and obs['quote'] in row.get('review_text','')):
                found[obs['observation_id']]={'row':row,'observation':obs}
    return found


def _normal(text):
    return ' '.join(re.findall(r'\w+',unicodedata.normalize('NFKC',str(text or '')).casefold()))


def _theme_id(theme):
    value=json.dumps([_normal(theme.get('name','')),_normal(theme.get('description','')),
                      sorted(theme.get('supporting_observation_ids',[]))],ensure_ascii=False)
    return 'theme_'+hashlib.sha256(value.encode()).hexdigest()[:16]


def _merge_exact(themes):
    """Merge exact names/descriptions across all batches, without losing evidence."""
    merged=[]
    for item in themes:
        t=dict(item)
        name=_normal(t.get('name','')); description=_normal(t.get('description',''))
        match=next((x for x in merged if name and (name==_normal(x.get('name','')) or
                    description and description==_normal(x.get('description','')))),None)
        if match:
            for key in ('supporting_observation_ids','contradicting_observation_ids','research_questions'):
                match[key]=list(dict.fromkeys(match.get(key,[])+t.get(key,[])))
            if match.get('metric_stage')!=t.get('metric_stage'): match['metric_stage']='unknown'
            if match.get('customer_side_addressable')!=t.get('customer_side_addressable'): match['customer_side_addressable']='unknown'
        else: merged.append(t)
    return merged


def _similarity(a,b):
    names=SequenceMatcher(None,_normal(a.get('name')),_normal(b.get('name'))).ratio()
    descriptions=SequenceMatcher(None,_normal(a.get('description')),_normal(b.get('description'))).ratio()
    return max(names,descriptions)


def _groups(items,prompt,key,provider,max_items):
    group=[]
    for item in items:
        candidate=group+[item]
        size=len(prompt.encode('utf-8'))+len(json.dumps({key:candidate},ensure_ascii=False).encode('utf-8'))
        if group and (len(candidate)>max_items or (provider=='ollama' and size>6000)):
            yield group
            group=[item]
        else: group=candidate
    if group: yield group


def generate_themes(rows, provider, model, *, secrets=None, requester=request_json, chunk_size=25, callback=None):
    """Discover themes from eligible observations, then review each evidence link."""
    indexed=observation_index(rows)
    public=[{'observation_id':oid,'statement':v['observation']['statement'],'quote':v['observation']['quote'],
             'respondent_type':v['row'].get('respondent_type','unknown'),'source':v['row'].get('source','')}
            for oid,v in indexed.items()]
    usage={'input_tokens':0,'output_tokens':0,'theme_link_exclusions':[]}
    themes=[]
    kwargs={'secrets':secrets}
    if provider in ('ollama','gemini'): kwargs['schema']=ThemeCandidateResponse.model_json_schema()
    size=min(chunk_size,5) if provider=='ollama' else chunk_size
    done=0
    for batch in _groups(public,THEME_PROMPT,'observations',provider,size):
        result,tokens=requester(provider,model,THEME_PROMPT,{'observations':batch},**kwargs)
        parsed=ThemeCandidateResponse.model_validate(result)
        allowed={o['observation_id'] for o in batch}
        for candidate in parsed.themes:
            t=candidate.model_dump()
            t['supporting_observation_ids']=list(dict.fromkeys(i for i in t['supporting_observation_ids'] if i in allowed))
            t['contradicting_observation_ids']=list(dict.fromkeys(i for i in t['contradicting_observation_ids'] if i in allowed))
            if t['supporting_observation_ids']: themes.append(t)
        for k in ('input_tokens','output_tokens'): usage[k]+=tokens.get(k,0) or 0
        done+=len(batch)
        if callback: callback(done,len(public))
    themes=_merge_exact(themes)
    # Put lexically similar candidates together before an LLM semantic merge. The
    # model decides whether a merge is warranted; no theme taxonomy is hardcoded.
    consolidation=THEME_PROMPT+'\nReview the candidate themes. Merge only themes with equivalent meaning; preserve supporting and contradictory observation IDs. Return the same JSON schema.'
    remaining=list(themes); groups=[]
    while remaining:
        seed=remaining.pop(0); group=[seed]
        while remaining and len(group)<5:
            choice=max(range(len(remaining)),key=lambda i:max(_similarity(remaining[i],x) for x in group))
            similarity=max(_similarity(remaining[choice],x) for x in group)
            candidate=group+[remaining[choice]]
            total=len(consolidation.encode('utf-8'))+len(json.dumps({'candidate_themes':candidate},ensure_ascii=False).encode('utf-8'))
            if provider=='ollama' and total>6000: break
            group.append(remaining.pop(choice))
        groups.append(group)
    consolidated=[]
    for group in groups:
        if len(group)==1:
            consolidated.extend(group); continue
        try:
            payload,tokens=requester(provider,model,consolidation,{'candidate_themes':group},**kwargs)
            parsed=ThemeCandidateResponse.model_validate(payload)
            allowed_support={i for t in group for i in t['supporting_observation_ids']}
            allowed_contrary={i for t in group for i in t['contradicting_observation_ids']}
            candidates=[]
            for candidate in parsed.themes:
                t=candidate.model_dump()
                t['supporting_observation_ids']=list(dict.fromkeys(i for i in t['supporting_observation_ids'] if i in allowed_support and i in indexed))
                t['contradicting_observation_ids']=list(dict.fromkeys(i for i in t['contradicting_observation_ids'] if i in allowed_contrary and i in indexed))
                if t['supporting_observation_ids']: candidates.append(t)
            for k in ('input_tokens','output_tokens'): usage[k]+=tokens.get(k,0) or 0
            if not candidates: consolidated.extend(group); continue
            represented={i for t in candidates for i in t['supporting_observation_ids']}
            represented_contrary={i for t in candidates for i in t['contradicting_observation_ids']}
            # Preserve unrepresented observations rather than silently discarding them.
            for old in group:
                missing=[i for i in old['supporting_observation_ids'] if i not in represented]
                if missing:
                    candidates.append({**old,'supporting_observation_ids':missing})
                    represented.update(missing)
                missing_contrary=[i for i in old['contradicting_observation_ids'] if i not in represented_contrary]
                if missing_contrary:
                    # Keep the original theme and its contrary evidence together.
                    candidates.append(old); represented_contrary.update(missing_contrary)
            consolidated.extend(candidates)
        except (ValueError,TypeError,ProviderError):
            consolidated.extend(group)
    themes=_merge_exact(consolidated)
    for t in themes: t['theme_id']=_theme_id(t)
    # Check whether each specific quote supports (or contradicts) the theme;
    # exact substring matching alone is not semantic support.
    claims=defaultdict(list)
    for t in themes:
        for relation,key in [('support','supporting_observation_ids'),('contradict','contradicting_observation_ids')]:
            for oid in t[key]:
                v=indexed.get(oid)
                if not v: continue
                statement=f"{t['name']}: {t['description']}"
                if relation=='contradict': statement='This feedback contradicts the following claim: '+statement
                claims[v['row']['review_id']].append({'claim_id':t['theme_id']+':'+relation+':'+oid,
                                                      'statement':statement,'quote':v['observation']['quote']})
    judgments={}
    by_id={r['review_id']:r for r in rows}
    for rid,entries in claims.items():
        role,reviewed,tokens=review_claims(by_id[rid],entries,provider,model,secrets=secrets,requester=requester)
        for k in ('input_tokens','output_tokens'): usage[k]+=tokens.get(k,0) or 0
        for verdict in reviewed:
            if role['respondent_type'] in ('service_professional','unrelated'):
                verdict['semantic_status']='uncertain'
                verdict['semantic_reason']='Evidence reviewer flagged a non-customer role; manual review required.'
            judgments[verdict['claim_id']]=verdict
    final=[]
    for t in themes:
        for relation,key in [('support','supporting_observation_ids'),('contradict','contradicting_observation_ids')]:
            accepted=[]
            for oid in t[key]:
                cid=t['theme_id']+':'+relation+':'+oid
                check=judgments.get(cid,{})
                if check.get('semantic_status')=='supported' and check.get('exact_quote'):
                    accepted.append(oid)
                else:
                    usage['theme_link_exclusions'].append({'theme':t['name'],'observation_id':oid,
                        'review_id':indexed.get(oid,{}).get('row',{}).get('review_id',''),
                        'reason':check.get('semantic_reason') or 'Theme-to-quote support could not be established.',
                        'relation':relation})
            t[key]=accepted
        if not t['supporting_observation_ids']: continue
        t['supporting_ids']=list(dict.fromkeys(indexed[i]['row']['review_id'] for i in t['supporting_observation_ids']))
        t['contradicting_ids']=list(dict.fromkeys(indexed[i]['row']['review_id'] for i in t['contradicting_observation_ids']))
        t['recurrence']='recurring' if len(t['supporting_ids'])>=2 else 'isolated observation'
        t['root_cause_hypothesis']=''
        t['segment']='Customer or prospective customer, as classified by AI'
        t['potential_user_impact']='unknown'; t['potential_business_impact']='unknown'
        t['out_of_scope']=False
        final.append(t)
    return _merge_exact(final),usage


def score_themes(themes, rows, weights=WEIGHTS):
    by_id={r['review_id']:r for r in rows if is_relevant(r)}
    indexed=observation_index(rows)
    eligible_total=sum(theme_eligible(r) for r in rows)
    out=[]
    total=sum(max(0,float(weights.get(k,0))) for k in WEIGHTS)
    if not total: raise ValueError('At least one scoring weight must be positive')
    for i,t in enumerate(themes,1):
        obs=[x for x in t.get('supporting_observation_ids',[]) if x in indexed]
        opposite=[x for x in t.get('contradicting_observation_ids',[]) if x in indexed]
        if obs:
            ids=list(dict.fromkeys(indexed[x]['row']['review_id'] for x in obs))
            contradictions=list(dict.fromkeys(indexed[x]['row']['review_id'] for x in opposite))
            evidence=[f"{indexed[x]['row']['review_id']} | {indexed[x]['row'].get('source_url','')} | {indexed[x]['observation']['quote']}" for x in obs]
            contrary=[f"{indexed[x]['row']['review_id']} | {indexed[x]['row'].get('source_url','')} | {indexed[x]['observation']['quote']}" for x in opposite]
            denom=eligible_total
        else:
            # Legacy compatibility for historical analyses; no new theme is built this way.
            ids=list(dict.fromkeys(x for x in t.get('supporting_ids',[]) if x in by_id and by_id[x].get('evidence_valid')))
            contradictions=list(dict.fromkeys(x for x in t.get('contradicting_ids',[]) if x in by_id and by_id[x].get('evidence_valid')))
            evidence=[f"{x} | {by_id[x].get('source_url','')} | {by_id[x].get('evidence_quote','')}" for x in ids]
            contrary=[f"{x} | {by_id[x].get('source_url','')} | {by_id[x].get('evidence_quote','')}" for x in contradictions]
            denom=len(by_id)
        if not ids: continue
        platforms=sorted({by_id[x]['source'] for x in ids if x in by_id})
        direct=sum(by_id[x].get('evidence_type')=='direct statement' and by_id[x].get('confidence')=='high' for x in ids)
        impact={'low':.25,'medium':.5,'high':1,'unknown':0}.get(t.get('potential_user_impact'),0)
        dimensions={'frequency':len(ids)/denom if denom else 0,'specificity':direct/len(ids),
                    'cross_source':min(len(platforms)/3,1),'user_impact':impact,
                    'addressability':{'yes':1,'partial':.5,'no':0,'unknown':0}.get(t.get('customer_side_addressable'),0),
                    'metric_relevance':0 if t.get('metric_stage') in ('unknown',None,'') else 1}
        score=100*sum(dimensions[k]*max(0,float(weights.get(k,0)))/total for k in WEIGHTS)
        scope=bool(t.get('out_of_scope')) or bool(re.search(r'\b(discounts?|coupons?|memberships?|pricing changes?|professional earnings|professional management)\b',' '.join(str(t.get(k,'')) for k in ('name','description','root_cause_hypothesis')),re.I))
        out.append({**t,'theme_id':t.get('theme_id') or _theme_id(t),'supporting_ids':ids,'contradicting_ids':contradictions,
                    'supporting_count':len(ids),'denominator':denom,'evidence_percent':round(100*len(ids)/denom,2) if denom else 0,
                    'supporting_platforms':platforms,'service_categories':sorted({c for x in ids for c in by_id[x].get('service_category',[])}),
                    'supporting_evidence':evidence,'contradicting_evidence':contrary,
                    'evidence_strength':f'{len(ids)} distinct entries with AI-reviewed quotes' if obs else f'{direct}/{len(ids)} high-confidence direct',
                    'score_dimensions':dimensions,'priority_score':round(score,1),'out_of_scope':scope,
                    'recurrence':'recurring' if len(ids)>=2 else 'isolated observation'})
    return sorted(out,key=lambda x:(x['out_of_scope'],-x['priority_score']))


def source_theme_counts(themes,rows):
    by_id={r['review_id']:r for r in rows if is_relevant(r)}
    denominators=Counter(r['source'] for r in by_id.values())
    return [{'theme':t['name'],'source':source,'supporting_count':sum(by_id[i]['source']==source for i in t['supporting_ids'] if i in by_id),
             'total_entries':n,'percentage':100*sum(by_id[i]['source']==source for i in t['supporting_ids'] if i in by_id)/n}
            for t in themes for source,n in denominators.items()]
