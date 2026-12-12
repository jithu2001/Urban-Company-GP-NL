"""The requested sample size is the number of screened English entries."""
from engine.config import RAW_FIELDS
from engine.analysis import cache_key
from engine.sampling import process_english_target
from engine.storage import Store
from providers.client import ProviderError


def row(rid,text='I booked a cleaner.'):
    return {**dict.fromkeys(RAW_FIELDS,''),'review_id':rid,'source':'playstore','review_text':text}


def mock_model(provider,model,prompt,payload,**kwargs):
    if 'language_reviews' in payload:
        return {'items':[{'review_id':r['review_id'],'decision':'other_or_mixed' if r['review_id'].startswith('h') else 'english',
                          'reason':'language assessed'} for r in payload['language_reviews']]},{}
    if 'scope_reviews' in payload:
        return {'items':[{'review_id':r['review_id'],'decision':'in_scope','reason':'Not InstaHelp'} for r in payload['scope_reviews']]},{}
    if 'reviews' in payload:
        return {'items':[{'review_id':r['review_id'],'relevance_groups':['uc_customer_experience'],
                          'sentiment':'neutral','language':'English','evidence_quote':r['review_text']} for r in payload['reviews']]},{}
    raise AssertionError('Unexpected request')


def test_target_30_counts_english_and_screens_extra_without_overshoot(tmp_path):
    rows=[x for i in range(30) for x in (row('h'+str(i),'Maine book kiya'),row('e'+str(i)))]
    store=Store('a'*32,tmp_path)
    try:
        outcome=process_english_target(store,rows,30,'ollama','local',batch_size=5,session_limit=100,requester=mock_model)
        assert outcome['english_found']==30 and outcome['examined']==60
        assert outcome['held_out_language']==30 and outcome['stop_reason']=='target_reached'
        assert store.get_metadata('analysis_spent')==60
        assert sum(store.get_cache(cache_key(r,'ollama','local'))[0]['language_decision']=='english' for r in rows)==30
        # Repeating the same sample uses saved results and spends no attempts.
        again=process_english_target(store,rows,30,'ollama','local',batch_size=5,session_limit=100,requester=mock_model)
        assert again['english_found']==30 and again['cached_english']==30
        assert again['cached_language_exclusions']==30 and store.get_metadata('analysis_spent')==60
    finally: store.close()


def test_shortfall_reports_exhausted_allowance(tmp_path):
    rows=[row('h1','Maine book kiya'),row('e1'),row('h2','Maine book kiya'),row('e2')]
    store=Store('b'*32,tmp_path)
    try:
        outcome=process_english_target(store,rows,2,'gemini','m',batch_size=3,session_limit=3,requester=mock_model)
        assert outcome['english_found']==1 and outcome['pending']==1
        assert outcome['stop_reason']=='allowance_exhausted' and outcome['remaining_allowance']==0
    finally: store.close()


def test_shortfall_reports_dataset_exhaustion(tmp_path):
    store=Store('c'*32,tmp_path)
    try:
        outcome=process_english_target(store,[row('h1','Maine book kiya'),row('e1')],2,'gemini','m',batch_size=5,session_limit=10,requester=mock_model)
        assert outcome['english_found']==1 and outcome['stop_reason']=='source_exhausted'
    finally: store.close()


def test_cached_english_results_can_be_used_without_remaining_allowance(tmp_path):
    store=Store('d'*32,tmp_path); a=row('e1'); b=row('e2')
    try:
        for r in (a,b): store.put_cache(cache_key(r,'gemini','m'),{'language_decision':'english','service_scope_decision':'in_scope','eligibility':'eligible_customer'}, {})
        store.set_metadata('analysis_spent',2)
        outcome=process_english_target(store,[row('unprocessed'),a,b],2,'gemini','m',session_limit=2,requester=mock_model)
        assert outcome['english_found']==2 and outcome['cached_english']==2 and outcome['stop_reason']=='target_reached'
    finally: store.close()


def test_cached_and_new_english_results_do_not_overshoot_target(tmp_path):
    store=Store('f'*32,tmp_path)
    first,known,last=row('e1'),row('e2'),row('e3')
    try:
        store.put_cache(cache_key(known,'gemini','m'),{'language_decision':'english','service_scope_decision':'in_scope','eligibility':'eligible_customer'}, {})
        outcome=process_english_target(store,[first,known,last],2,'gemini','m',batch_size=5,session_limit=10,requester=mock_model)
        assert outcome['english_found']==2 and outcome['new_english']==1 and outcome['cached_english']==1
        assert store.get_cache(cache_key(last,'gemini','m')) is None
    finally: store.close()


def test_repeated_model_failures_stop_without_spending_all_attempts(tmp_path):
    store=Store('e'*32,tmp_path)
    def fail(*args,**kwargs): raise ProviderError('offline')
    try:
        outcome=process_english_target(store,[row(str(i)) for i in range(20)],2,'gemini','m',batch_size=1,session_limit=20,requester=fail)
        assert outcome['stop_reason']=='repeated_failures' and outcome['failed']==3
        assert outcome['remaining_allowance']==17
    finally: store.close()


def test_held_out_entries_do_not_hide_repeated_extraction_failures(tmp_path):
    store=Store('9'*32,tmp_path)
    def fail_extraction(provider,model,prompt,payload,**kwargs):
        if 'language_reviews' in payload or 'scope_reviews' in payload: return mock_model(provider,model,prompt,payload,**kwargs)
        raise ProviderError('extraction offline')
    rows=[x for i in range(10) for x in (row('h'+str(i),'Maine book kiya'),row('e'+str(i)))]
    try:
        outcome=process_english_target(store,rows,2,'gemini','m',batch_size=2,session_limit=20,requester=fail_extraction)
        assert outcome['stop_reason']=='repeated_failures' and outcome['failed']==3
        assert outcome['held_out_language']==3 and outcome['remaining_allowance']==14
    finally: store.close()
