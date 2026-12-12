"""Regression cases for intent, categories, hypotheses and measurable metrics."""
from engine.analysis import process,results_for,validate_booking_labels
from engine.config import RAW_FIELDS
from engine.discovery import generate_themes,score_themes
from engine.evaluation import classification_metrics,evidence_validity
from engine.opportunities import opportunities
from engine.opportunity_generation import generate_opportunity_proposals
from engine.evidence import prepare_observations
from engine.storage import Store


def raw(rid,text):
    return {**dict.fromkeys(RAW_FIELDS,''),'review_id':rid,'source':'playstore','review_text':text}


def extracted_row(rid,text,intent='customer_experience'):
    r={**raw(rid,text),'eligibility':'eligible_customer','language_decision':'english','service_scope_decision':'in_scope',
       'respondent_type':'customer','feedback_intent':intent,'relevance_groups':['uc_customer_experience'],
       'confidence':'high','evidence_type':'direct statement','service_category':[],'evidence_valid':True,'evidence_quote':text}
    obs=prepare_observations(r,[{'statement':text,'quote':text}])[0]
    obs['semantic_status']='supported'; obs['semantic_reason']='checked'; r['observations']=[obs]
    return r


def test_question_is_enquiry_not_reported_payment_problem(tmp_path):
    text='Could you please explain to me the payment process?'
    def requester(provider,model,prompt,payload,**kwargs):
        if 'language_reviews' in payload: return {'items':[{'review_id':'q','decision':'english'}]},{}
        if 'scope_reviews' in payload: return {'items':[{'review_id':'q','decision':'in_scope'}]},{}
        if 'reviews' in payload:
            return {'items':[{'review_id':'q','relevance_groups':['uc_customer_experience'],'sentiment':'neutral',
                              'respondent_type':'customer','feedback_intent':'customer_experience','evidence_quote':text,
                              'observations':[{'statement':'Payment process is unclear','quote':text}]}]},{}
        return {'respondent_type':'customer','role_quote':text,'role_reason':'test',
                'judgments':[{'claim_id':c['claim_id'],'verdict':'supported','reason':'test'} for c in payload['claims']]},{}
    store=Store('a'*32,tmp_path)
    try:
        process(store,[raw('q',text)],'ollama','local',1,10,requester=requester)
        result=results_for(store,[raw('q',text)],'ollama','local')[0]
        assert result['feedback_intent']=='prospective_enquiry' and result['uc_customer_status']=='unknown'
        assert result['eligibility']=='manual_review'
        assert result['observations'][0]['semantic_status']=='uncertain'
    finally: store.close()


def test_booking_candidates_require_direct_evidence():
    text='I booked another cleaning service.'
    result={'service_category':['cleaning'],'anchor_booking_evidence':'possible_core_completion','anchor_booking_quote':text,
            'subsequent_booking_evidence':'booking_not_completed','subsequent_booking_quote':text,'repeat_booking_status':'unknown'}
    checked=validate_booking_labels(result,{'review_text':text})
    assert checked['anchor_booking_evidence']=='unknown' and checked['subsequent_booking_evidence']=='unknown'


def test_classification_precision_recall_f1_with_unknown_reference():
    refs=[{'review_id':'1','sentiment':'positive'},{'review_id':'2','sentiment':'positive'},{'review_id':'3','sentiment':'negative'}]
    preds=[{'review_id':'1','sentiment':'positive'},{'review_id':'2','sentiment':'negative'},{'review_id':'3','sentiment':'negative'}]
    out=classification_metrics(refs,preds,fields={'sentiment'})
    pos=next(x for x in out if x['class']=='positive')
    assert (pos['precision'],pos['recall'],pos['f1'],pos['reference_count'])==(1,0.5,0.667,2)
    missing=classification_metrics([{'review_id':'1','repeat_within_90_days':'unknown'}],[{'review_id':'1','repeat_within_90_days':'yes'}],fields={'repeat_within_90_days'})
    assert next(x for x in missing if x['class']=='yes')['recall'] is None


def test_specific_opportunity_has_evidence_trace_and_unique_questions():
    rows=[extracted_row('1','The technician did not arrive.'),extracted_row('2','The technician did not arrive.')]
    ids=[r['observations'][0]['observation_id'] for r in rows]
    t={'theme_id':'t','name':'Missed appointments','description':'Technicians did not arrive',
       'supporting_observation_ids':ids,'contradicting_observation_ids':[],'review_status':'pending',
       'metric_stage':'UC selection','customer_side_addressable':'yes'}
    def requester(provider,model,prompt,payload,**kwargs):
        if 'observations' in payload:
            return {'proposals':[{'opportunity':'Technician did not arrive','observed_problem':'The technician did not arrive.',
                'hypothesis':'A missed appointment may affect whether someone considers another booking.',
                'opportunity_type':'retention_barrier','supporting_observation_ids':ids,
                'research_questions':['What updates did customers receive when the technician did not arrive?',
                                      'What would customers expect after a missed appointment?',
                                      'WHAT WOULD CUSTOMERS EXPECT AFTER A MISSED APPOINTMENT?']}]},{}
        return {'respondent_type':'customer','role_quote':payload['review_text'],'role_reason':'test',
                'judgments':[{'claim_id':c['claim_id'],'verdict':'supported','reason':'test'} for c in payload['claims']]},{}
    proposals,info=generate_opportunity_proposals([t],rows,'ollama','local',requester=requester)
    assert len(proposals)==1 and len(proposals[0]['research_questions'])==2
    output=opportunities(score_themes([t],rows),rows,proposals)
    assert output[0]['unique_feedback_count']==2 and output[0]['supporting_feedback_ids']==['1','2']
    assert output[0]['score_dimensions'] and '0.25 frequency' in output[0]['score_formula']
    assert output[0]['estimated_impact']=='Unknown; not measured' and 'unvalidated' in output[0]['hypothesis_status']


def test_unsupported_observed_claim_never_becomes_opportunity():
    r=extracted_row('1','The cleaner arrived on time.')
    oid=r['observations'][0]['observation_id']
    t={'theme_id':'t','name':'Arrival','supporting_observation_ids':[oid],'review_status':'pending'}
    def requester(provider,model,prompt,payload,**kwargs):
        if 'observations' in payload:
            return {'proposals':[{'opportunity':'Late arrival','observed_problem':'The cleaner arrived late.',
                'hypothesis':'Late arrival may affect a later decision.','opportunity_type':'retention_barrier',
                'supporting_observation_ids':[oid],'research_questions':['When was the cleaner late?','What was the delay?']}]},{}
        return {'respondent_type':'customer','role_quote':payload['review_text'],'role_reason':'test',
                'judgments':[{'claim_id':c['claim_id'],'verdict':'unsupported','reason':'contradicted'} for c in payload['claims']]},{}
    assert not generate_opportunity_proposals([t],[r],'ollama','local',requester=requester)[0]


def test_broad_sentiment_theme_is_held_out_with_traceable_reason():
    r=extracted_row('1','The service was bad.')
    oid=r['observations'][0]['observation_id']
    def requester(provider,model,prompt,payload,**kwargs):
        return {'themes':[{'name':'Poor Service Experience','description':'Poor service','supporting_observation_ids':[oid]}]},{}
    found,usage=generate_themes([r],'ollama','local',requester=requester)
    assert not found and usage['theme_link_exclusions'][0]['review_id']=='1'
    assert 'sentiment-only' in usage['theme_link_exclusions'][0]['reason']


def test_evidence_validity_uses_original_text_not_model_flag():
    rows=[{'review_text':'A real quote','observations':[{'quote':'not there','exact_quote':True,'semantic_status':'supported'},
                                                         {'quote':'real quote','exact_quote':True,'semantic_status':'supported'}]}]
    v=evidence_validity(rows)
    assert v['observation_count']==2 and v['exact_quote_count']==1 and v['ai_supported_count']==1
