"""Human-reviewed themes and conservative, separately exported research opportunities."""
import re
from .discovery import observation_index, score_themes
from .config import RAW_FIELDS

THEME_FIELDS=['theme_id','parent_theme','name','description','review_status','recurrence','supporting_count','total_entries','supporting_platforms','evidence_strength','observations','supporting_evidence','contradicting_evidence','supporting_ids','contradicting_ids','conflicting_observation_ids']
OPPORTUNITY_FIELDS=['opportunity_id','opportunity','opportunity_type','linked_theme_id','linked_theme','observed_problem','observed_evidence','supporting_feedback_ids','unique_feedback_count','unique_customer_entries','supporting_sources','total_entries','evidence_strength','score_formula','score_dimensions','score_justification','priority_score','estimated_impact','scope_eligibility','scope_reason','hypothesis','hypothesis_status','research_questions','review_status']
EXCLUDED_FIELDS=RAW_FIELDS+['_file','_row','exclusion_scope','exclusion_reason','language_decision','language_reason','service_scope_decision','service_scope_reason','duplicate_of','theme','observation_id']


def apply_theme_reviews(themes, reviews, merges):
    """Apply explicit human merges; do not discard opposing observations."""
    by_id={t['theme_id']:{**t} for t in themes if t.get('theme_id')}
    def resolve(tid):
        seen=set()
        while tid in merges and tid not in seen:
            seen.add(tid); tid=merges[tid]
        return tid if tid not in seen else None
    merged_targets=set()
    for source in merges:
        target=resolve(source)
        if source not in by_id or target not in by_id or source==target: continue
        a,b=by_id[target],by_id[source]
        for key in ('supporting_observation_ids','contradicting_observation_ids','supporting_ids','contradicting_ids','research_questions'):
            a[key]=list(dict.fromkeys(a.get(key,[])+b.get(key,[])))
        a['merged_theme_names']=list(dict.fromkeys(a.get('merged_theme_names',[])+[b.get('name','')]))
        merged_targets.add(target)
    output=[]
    for tid,t in by_id.items():
        if tid in merges and resolve(tid) in by_id: continue
        t['conflicting_observation_ids']=sorted(set(t.get('supporting_observation_ids',[])) & set(t.get('contradicting_observation_ids',[])))
        # A merge resets approval; the combined evidence needs a new decision.
        review=reviews.get(tid,{})
        t['review_status']=review.get('decision','pending')
        t['review_note']=review.get('note','')
        output.append(t)
    return output


def theme_export(themes, rows):
    index=observation_index(rows)
    return [{**t,'total_entries':t.get('denominator',0),
             'observations':[{'review_id':index[i]['row']['review_id'],'statement':index[i]['observation']['statement'],
                              'quote':index[i]['observation']['quote']} for i in t.get('supporting_observation_ids',[]) if i in index]}
            for t in themes]

# Scope is about proposed actions, not merely a customer's description of cost.
OUT_OF_SCOPE=re.compile(r'(?i)\b(?:discounts?|coupons?|memberships?|(?:change|lower|reduce|raise|increase|adjust) (?:the )?(?:pric(?:e|es|ing)|fees?|costs?)|pricing changes?|professional (?:earnings|management|pay|wages)|manage professionals|worker (?:pay|wages|management))\b')


def opportunities(themes, rows, proposals=None):
    """Build scored research candidates from previously checked model proposals."""
    indexed=observation_index(rows); by_id={r['review_id']:r for r in rows}
    theme_map={t['theme_id']:t for t in themes}
    output=[]
    for n,p in enumerate(proposals or [],1):
        t=theme_map.get(p.get('theme_id'))
        if not t or t.get('review_status')=='rejected': continue
        allowed=set(t.get('supporting_observation_ids',[]))
        obs=list(dict.fromkeys(i for i in p.get('supporting_observation_ids',[]) if i in allowed and i in indexed))
        if not obs: continue
        reviewed=score_themes([{**t,'supporting_observation_ids':obs}],rows)
        if not reviewed: continue
        score=reviewed[0]; ids=score['supporting_ids']
        customer_ids={i for i in ids if by_id.get(i,{}).get('eligibility')=='eligible_customer' and by_id.get(i,{}).get('feedback_intent')=='customer_experience'}
        if p.get('opportunity_type')!='research_gap' and len(customer_ids)!=len(ids): continue
        proposed=' '.join(str(p.get(k,'')) for k in ('opportunity','observed_problem','hypothesis','research_questions'))
        scope=bool(OUT_OF_SCOPE.search(proposed))
        if scope:
            status,reason='out_of_scope','The proposed topic may involve an excluded project intervention; check scope manually.'
        elif t.get('review_status')!='approved' or t.get('conflicting_observation_ids') or len(ids)<2:
            status,reason='needs_review','Human review is required; isolated observations are not recurring evidence.'
        elif t.get('metric_stage') in ('unknown','',None) or t.get('customer_side_addressable') not in ('yes','partial'):
            status,reason='needs_review','Its connection to the repeat-booking journey or an in-scope customer intervention is not established.'
        else:
            status,reason='eligible_for_research','Evidence supports further research; intervention and metric impact are not established.'
        dimensions={k:round(v,3) for k,v in score['score_dimensions'].items()}
        output.append({'opportunity_id':f"opp_{t['theme_id']}_{n}",'opportunity':p.get('opportunity',''),
            'opportunity_type':p.get('opportunity_type','research_gap'),'linked_theme_id':t['theme_id'],'linked_theme':t['name'],
            'observed_problem':p.get('observed_problem',''),'observed_evidence':score['supporting_evidence'],
            'supporting_feedback_ids':ids,'unique_feedback_count':len(ids),'unique_customer_entries':len(customer_ids),
            'supporting_sources':score['supporting_platforms'],'total_entries':score['denominator'],'evidence_strength':score['evidence_strength'],
            'score_formula':'100 × (0.25 frequency + 0.20 directness + 0.15 source diversity + 0.15 estimated user impact + 0.15 addressability + 0.10 metric relevance)',
            'score_dimensions':dimensions,'score_justification':f"{len(ids)} distinct feedback entries across {len(score['supporting_platforms'])} sources, out of {score['denominator']} eligible analyzed entries. Impact and metric relevance are estimates or unknown, not measured outcomes.",
            'priority_score':score['priority_score'],'estimated_impact':'Unknown; not measured',
            'scope_eligibility':status,'scope_reason':reason,'hypothesis':p.get('hypothesis',''),
            'hypothesis_status':'unvalidated hypothesis; causal effect not established',
            'research_questions':p.get('research_questions',[]),'review_status':t.get('review_status','pending')})
    order={'eligible_for_research':0,'needs_review':1,'out_of_scope':2}
    return sorted(output,key=lambda x:(order[x['scope_eligibility']],-x['priority_score']))


def excluded_feedback(excluded,errors,results,theme_link_exclusions=()):
    rows=[{**r,'exclusion_scope':'duplicate','exclusion_reason':r.get('exclusion_reason','Duplicate')} for r in excluded]
    rows += [{**e,'_file':e.get('file',''),'_row':e.get('row',''),'exclusion_scope':'upload validation',
              'exclusion_reason':e.get('reason','Invalid input')} for e in errors]
    by_id={r['review_id']:r for r in results}
    rows += [{**r,'exclusion_scope':{'excluded_language':'language screening','excluded_scope':'service scope'}.get(r.get('eligibility'),'theme discovery'), 'exclusion_reason':r.get('eligibility_reason','Manual review required')}
             for r in results if r.get('eligibility') not in ('eligible_customer','eligible_prospective')]
    rows += [{**by_id.get(e.get('review_id'),{}),**e,'exclusion_scope':'theme evidence link',
              'exclusion_reason':e.get('reason','Evidence not supported')} for e in theme_link_exclusions]
    return rows
