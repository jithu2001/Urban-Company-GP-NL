"""InstaHelp is held out while ordinary housekeeping remains in scope."""
from engine.analysis import process,results_for,english_cache_key,is_relevant,theme_eligible
from engine.config import RAW_FIELDS
from engine.evaluation import evaluate
from engine.opportunities import excluded_feedback
from engine.sampling import process_english_target
from engine.scope import screen_scope
from engine.storage import Store


def row(rid,text,**kwargs):
    return {**dict.fromkeys(RAW_FIELDS,''),'review_id':rid,'source':'playstore','review_text':text,**kwargs}


def model(provider,model,prompt,payload,**kwargs):
    if 'language_reviews' in payload:
        return {'items':[{'review_id':r['review_id'],'decision':'english','reason':'English'} for r in payload['language_reviews']]},{}
    if 'scope_reviews' in payload:
        return {'items':[{'review_id':r['review_id'],'decision':'uncertain' if r['review_id']=='uncertain' else 'in_scope','reason':'scope checked'} for r in payload['scope_reviews']]},{}
    if 'reviews' in payload:
        return {'items':[{'review_id':r['review_id'],'language':'English','sentiment':'neutral','relevance_groups':['uc_customer_experience'],
                          'evidence_quote':r['review_text'],'service_category':['InstaHelp'] if r['review_id']=='extracted' else ['Housekeeping']} for r in payload['reviews']]},{}
    raise AssertionError('Unexpected request')


def test_named_product_context_and_query_are_held_out_without_extraction(tmp_path):
    data=[row('brand','My Insta Help booking was late.'),
          row('title','The service was late.',title='InstaHelp review'),
          row('context','The service was late.',context='About quick-service housekeeping'),
          row('query','The service was late.',collection_query='InstaHelp Urban Company'),
          row('ordinary','The regular house cleaner came quickly.')]
    seen=[]
    def capture(provider,name,prompt,payload,**kwargs):
        if 'reviews' in payload: seen.extend(r['review_id'] for r in payload['reviews'])
        return model(provider,name,prompt,payload,**kwargs)
    store=Store('a'*32,tmp_path)
    try:
        summary=process(store,data,'ollama','local',5,10,requester=capture)
        found={r['review_id']:r for r in results_for(store,data,'ollama','local')}
        assert summary['excluded_scope']==4 and seen==['ordinary']
        assert found['ordinary']['service_scope_decision']=='in_scope'
        assert found['query']['service_scope_decision']=='uncertain'
        for rid in ('brand','title','context','query'):
            assert found[rid]['eligibility']=='excluded_scope' and not found[rid]['observations']
            assert not is_relevant(found[rid]) and not theme_eligible(found[rid])
        excluded=excluded_feedback([],[],[found['brand']])
        assert excluded[0]['exclusion_scope']=='service scope' and 'InstaHelp' in excluded[0]['exclusion_reason']
    finally: store.close()


def test_target_skips_instahelp_and_ambiguous_scope(tmp_path):
    rows=[row('brand','I booked InstaHelp.'),row('uncertain','I tried a very short housekeeping service.'),
          row('a','I booked regular cleaning.'),row('b','I booked a plumber.')]
    store=Store('b'*32,tmp_path)
    try:
        result=process_english_target(store,rows,2,'ollama','local',2,10,requester=model)
        assert result['english_found']==2 and result['held_out_scope']==2
        assert result['examined']==4 and result['stop_reason']=='target_reached'
        again=process_english_target(store,rows,2,'ollama','local',2,10,requester=model)
        assert again['cached_english']==2 and again['held_out_scope']==2
    finally: store.close()


def test_extracted_instahelp_category_is_also_held_out(tmp_path):
    data=row('extracted','I used a home service.')
    store=Store('c'*32,tmp_path)
    try:
        summary=process(store,[data],'gemini','m',1,10,requester=model)
        result=results_for(store,[data],'gemini','m')[0]
        assert summary['excluded_scope']==1 and result['eligibility']=='excluded_scope'
        assert 'InstaHelp' in result['eligibility_reason'] and not result['observations']
    finally: store.close()


def test_before_scope_cache_is_preserved_but_requires_rescreen(tmp_path):
    data=row('a','I booked InstaHelp.'); store=Store('d'*32,tmp_path)
    try:
        store.put_cache(english_cache_key(data,'gemini','m'),{'language_decision':'english','eligibility':'eligible_customer','observations':[{'statement':'old'}]}, {})
        result=results_for(store,[data],'gemini','m')[0]
        assert result['eligibility']=='manual_review' and not result['observations'] and not is_relevant(result)
        assert 'InstaHelp' in result['eligibility_reason']
    finally: store.close()


def test_golden_evaluation_ignores_excluded_scope():
    refs=[{'review_id':'1','sentiment':'positive'},{'review_id':'2','sentiment':'negative'}]
    predictions=[{'review_id':'1','sentiment':'positive','language_decision':'english','service_scope_decision':'in_scope'},
                 {'review_id':'2','sentiment':'unknown','language_decision':'english','service_scope_decision':'instahelp'}]
    details,_,_=evaluate(refs,predictions)
    assert details and {d['review_id'] for d in details}=={'1'}
