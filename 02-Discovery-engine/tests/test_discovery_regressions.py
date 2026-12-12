"""Regressions around attribution, evidence provenance, themes and exports."""
import csv
import io
import pytest
from engine.analysis import validate_evidence
from engine.discovery import generate_themes,score_themes
from engine.evidence import classify_eligibility,prepare_observations,review_claims
from engine.ingestion import csv_bytes,parse_files
from engine.opportunities import apply_theme_reviews,opportunities,theme_export,excluded_feedback,THEME_FIELDS,OPPORTUNITY_FIELDS
from engine.storage import Store


def entry(rid,text,source='youtube'):
    return {'review_id':rid,'source':source,'source_url':'https://example.com/'+rid,'review_text':text,
            'eligibility':'eligible_customer','respondent_type':'customer','reviewed_respondent_type':'customer','language_decision':'english','service_scope_decision':'in_scope',
            'role_quote':text,'relevance_groups':['uc_customer_experience'],'service_category':[],
            'evidence_valid':True,'evidence_quote':text,'confidence':'high','evidence_type':'direct statement'}


def attach(row,statements):
    row['observations']=prepare_observations(row,[{'statement':s,'quote':q} for s,q in statements])
    for o in row['observations']: o['semantic_status']='supported'; o['semantic_reason']='AI review'
    return row


def test_multiple_observations_one_entry_does_not_inflate_recurrence():
    row=attach(entry('1','I booked cleaning. The cleaner was late and the work was incomplete.'),
               [('Late arrival','The cleaner was late'),('Incomplete work','the work was incomplete')])
    ids=[x['observation_id'] for x in row['observations']]
    scored=score_themes([{'name':'Experience','supporting_observation_ids':ids}], [row])[0]
    assert scored['supporting_count']==1 and scored['recurrence']=='isolated observation'
    assert len(theme_export([scored],[row])[0]['observations'])==2


def test_professional_and_ambiguous_feedback_are_not_customer_retention():
    worker=entry('1','Meri selrry kat gayi, Urban Company partner se kaam karta hoon.')
    worker['observations']=[{'semantic_status':'supported','exact_quote':True}]
    assert classify_eligibility(worker)[0]=='manual_review'
    worker['relevance_groups']=['service_professional_feedback']
    assert classify_eligibility(worker)[0]=='excluded_professional'
    unknown={**worker,'relevance_groups':['uncertain'],'review_text':'Maybe this service helps','respondent_type':'unknown'}
    assert classify_eligibility(unknown)[0]=='manual_review'


def test_hindi_hinglish_and_semantic_validation_preserve_original_quotes():
    row=entry('hi','Maine booking ki. सेवा समय पर नहीं आई।')
    observations=prepare_observations(row,[{'statement':'The service was late','quote':'सेवा समय पर नहीं आई।'},
                                           {'statement':'The service was cheap','quote':'Maine booking ki.'},
                                           {'statement':'Wrong quote','quote':'यह गायब है'}])
    claims=[{'claim_id':o['observation_id'],'statement':o['statement'],'quote':o['quote']} for o in observations]
    def reviewer(provider,model,prompt,payload,**kwargs):
        return {'respondent_type':'customer','role_quote':'Maine booking ki.','role_reason':'first person',
                'judgments':[{'claim_id':c['claim_id'],'verdict':'supported' if 'late' in c['statement'] else 'unsupported','reason':'meaning checked'} for c in payload['claims']]},{}
    _,checked,_=review_claims(row,claims,'ollama','local',requester=reviewer)
    assert [x['semantic_status'] for x in checked]==['supported','unsupported','uncertain']
    assert checked[0]['quote']=='सेवा समय पर नहीं आई।'


def test_semantic_reviewer_failure_does_not_pass():
    from providers.client import ProviderError
    def fail(*args,**kwargs): raise ProviderError('offline')
    row=entry('1','I booked cleaning.')
    _,claims,_=review_claims(row,[{'claim_id':'a','statement':'booked','quote':row['review_text']}],'ollama','local',requester=fail)
    assert claims[0]['semantic_status']=='uncertain' and 'manual review' in claims[0]['semantic_reason']


def test_semantic_merge_rechecks_links_and_preserves_contradiction():
    a=attach(entry('1','The cleaner arrived late.'), [('Arrival was late','The cleaner arrived late.')])
    b=attach(entry('2','The cleaner arrived on time.','reddit'), [('Arrival was punctual','The cleaner arrived on time.')])
    x,y=a['observations'][0]['observation_id'],b['observations'][0]['observation_id']
    def request(provider,model,prompt,payload,**kwargs):
        if 'observations' in payload:
            return {'themes':[{'name':'Arrival timing','description':'Cleaner arrival timing','supporting_observation_ids':[x],'contradicting_observation_ids':[y]},
                              {'name':'Arrival time','description':'Timing of cleaner arrival','supporting_observation_ids':[x]}]},{}
        if 'candidate_themes' in payload:
            return {'themes':[{'name':'Arrival timing','description':'Cleaner arrival timing','supporting_observation_ids':[x],'contradicting_observation_ids':[y]}]},{}
        return {'respondent_type':'customer','role_quote':payload['review_text'],'role_reason':'test',
                'judgments':[{'claim_id':c['claim_id'],'verdict':'supported','reason':'test'} for c in payload['claims']]},{}
    themes,_=generate_themes([a,b],'ollama','local',requester=request)
    assert len(themes)==1 and themes[0]['supporting_ids']==['1'] and themes[0]['contradicting_ids']==['2']


def test_unsupported_theme_link_is_held_out_with_reason():
    a=attach(entry('1','I booked a cleaning.'), [('Booked cleaning','I booked a cleaning.')])
    oid=a['observations'][0]['observation_id']
    def request(provider,model,prompt,payload,**kwargs):
        if 'observations' in payload: return {'themes':[{'name':'Expensive','description':'Price is high','supporting_observation_ids':[oid]}]},{}
        return {'respondent_type':'customer','role_quote':payload['review_text'],'role_reason':'test',
                'judgments':[{'claim_id':c['claim_id'],'verdict':'unsupported','reason':'No price stated'} for c in payload['claims']]},{}
    found,usage=generate_themes([a],'ollama','local',requester=request)
    assert not found and usage['theme_link_exclusions'][0]['reason']=='No price stated'


def test_manual_merges_keep_contradiction_and_approval_scoped_to_snapshot(tmp_path):
    t1={'theme_id':'a','name':'A','supporting_observation_ids':['1'],'contradicting_observation_ids':[]}
    t2={'theme_id':'b','name':'B','supporting_observation_ids':['2'],'contradicting_observation_ids':['1']}
    s=Store('a'*32,tmp_path)
    try:
        s.set_theme_review('v1','a','approved'); s.merge_theme('v1','b','a')
        merged=apply_theme_reviews([t1,t2],s.theme_reviews('v1'),s.theme_merges('v1'))
        assert len(merged)==1 and merged[0]['review_status']=='pending'
        assert merged[0]['conflicting_observation_ids']==['1']
        assert not s.theme_reviews('v2')
        with pytest.raises(ValueError): s.merge_theme('v1','a','b')
    finally: s.close()


def test_opportunities_separate_exports_scope_and_no_inferred_churn():
    rows=[attach(entry(str(i),f'I booked a service {i}.'),[(f'Booked service {i}',f'I booked a service {i}.')]) for i in range(2)]
    theme={'theme_id':'t','name':'Reduce prices','description':'Customers describe prices', 'review_status':'approved',
           'metric_stage':'UC selection','customer_side_addressable':'yes', 'supporting_observation_ids':[r['observations'][0]['observation_id'] for r in rows]}
    scored=score_themes([theme],rows)
    opp=opportunities(scored,rows)
    assert opp[0]['scope_eligibility']=='out_of_scope' and opp[0]['hypothesis_status']=='unvalidated'
    assert 'churn' not in str(opp).lower()
    assert csv_bytes(theme_export(scored,rows),THEME_FIELDS)!=csv_bytes(opp,OPPORTUNITY_FIELDS)
    assert len(opportunities(scored,[{**r,'eligibility':'eligible_prospective'} for r in rows]))==0


def test_booking_alone_is_not_a_completed_repeat():
    quote='I booked another service 10 days ago.'
    item=validate_evidence({'evidence_quote':quote,'repeat_booking_status':'returned','repeat_within_90_days':'yes'}, {'review_text':quote})
    assert item['repeat_booking_status']=='unknown' and item['repeat_within_90_days']=='unknown'


def test_invalid_row_preserves_masked_text_and_valid_uuid():
    content=('review_id,source,review_text\n,reddit,email me at test@example.com\n'
             '12345678-1234-1234-1234-123456789012,reddit,Valid feedback\n').encode()
    rows,errors,_=parse_files([('feedback.csv',content)])
    assert len(rows)==1 and len(errors)==1 and errors[0]['review_text']=='email me at [email]'
    exported=excluded_feedback([],errors,[])
    assert exported[0]['exclusion_reason'].startswith('Missing required')
