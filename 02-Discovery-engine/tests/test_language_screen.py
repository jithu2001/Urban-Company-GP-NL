"""English-only screening happens before extraction and fails closed."""
from engine.analysis import process,results_for,previous_cache_key
from engine.config import RAW_FIELDS
from engine.evaluation import evaluate
from engine.language import non_latin_script,screen_language
from engine.opportunities import excluded_feedback
from engine.storage import Store


def row(rid,text):
    return {**dict.fromkeys(RAW_FIELDS,''),'review_id':rid,'source':'reddit','review_text':text}


def test_mixed_scripts_and_hinglish_are_not_sent_for_extraction(tmp_path):
    rows=[row('english','I booked a cleaner.'),row('hinglish','Maine booking ki but kaam nahi hua.'),
          row('hindi','सेवा अच्छी नहीं थी।'),row('unclear','👍')]
    calls=[]
    def request(provider,model,prompt,payload,**kw):
        calls.append(payload)
        if 'language_reviews' in payload:
            assert {r['review_id'] for r in payload['language_reviews']}=={'english','hinglish'}
            return {'items':[{'review_id':'english','decision':'english','reason':'English'},
                             {'review_id':'hinglish','decision':'other_or_mixed','reason':'Hindi in Latin letters'}]},{}
        if 'scope_reviews' in payload:
            return {'items':[{'review_id':r['review_id'],'decision':'in_scope','reason':'Not InstaHelp'} for r in payload['scope_reviews']]},{}
        assert [r['review_id'] for r in payload['reviews']]==['english']
        return {'items':[{'review_id':'english','relevance_groups':['uc_customer_experience'],
                          'sentiment':'neutral','evidence_quote':'I booked a cleaner.'}]},{}
    store=Store('f'*32,tmp_path)
    try:
        summary=process(store,rows,'gemini','m',4,10,requester=request)
        results=results_for(store,rows,'gemini','m')
        byid={r['review_id']:r for r in results}
        assert summary['success']==4 and summary['excluded_language']==3
        assert byid['english']['language_decision']=='english'
        for rid in ('hinglish','hindi','unclear'):
            assert byid[rid]['eligibility']=='excluded_language' and not byid[rid]['observations']
        assert len(calls)==3
        assert all(e['exclusion_scope']=='language screening' and e['exclusion_reason'] for e in excluded_feedback([],[],[byid['hinglish'],byid['hindi'],byid['unclear']]))
    finally: store.close()


def test_malformed_language_response_fails_closed_and_can_retry(tmp_path):
    store=Store('a'*32,tmp_path)
    def broken(*args,**kwargs): return {'items':[]},{}
    try:
        data=[row('1','I booked a cleaner.')]
        summary=process(store,data,'gemini','m',1,2,requester=broken)
        assert summary['failed']==1 and not results_for(store,data,'gemini','m')
    finally: store.close()


def test_extraction_language_disagreement_is_not_used(tmp_path):
    data=row('1','Some text that might be Hinglish.')
    def request(provider,model,prompt,payload,**kwargs):
        if 'language_reviews' in payload:
            return {'items':[{'review_id':'1','decision':'english','reason':'English'}]},{}
        if 'scope_reviews' in payload:
            return {'items':[{'review_id':'1','decision':'in_scope','reason':'Not InstaHelp'}]},{}
        return {'items':[{'review_id':'1','relevance_groups':['uc_customer_experience'],
                          'sentiment':'neutral','language':'Hinglish','evidence_quote':data['review_text']}]},{}
    store=Store('e'*32,tmp_path)
    try:
        summary=process(store,[data],'gemini','m',1,2,requester=request)
        result=results_for(store,[data],'gemini','m')[0]
        assert summary['excluded_language']==1
        assert result['language_decision']=='uncertain' and not result['observations']
        assert 'disagree' in result['eligibility_reason']
    finally: store.close()


def test_previous_cache_held_out_until_screened(tmp_path):
    store=Store('b'*32,tmp_path); data=row('1','Maine booking ki.')
    try:
        store.put_cache(previous_cache_key(data,'gemini','m'),{'eligibility':'eligible_customer','observations':[{'statement':'old'}]}, {})
        result=results_for(store,[data],'gemini','m')[0]
        assert result['eligibility']=='manual_review' and not result['observations']
        assert 'English and InstaHelp' in result['eligibility_reason']
    finally: store.close()


def test_golden_agreement_excludes_language_held_out():
    refs=[{'review_id':'1','sentiment':'positive'},{'review_id':'2','sentiment':'negative'}]
    preds=[{'review_id':'1','sentiment':'positive','language_decision':'english'},
           {'review_id':'2','sentiment':'unknown','language_decision':'other_or_mixed'}]
    details,_,_=evaluate(refs,preds)
    assert details and {x['review_id'] for x in details}=={'1'}


def test_non_latin_guard_preserves_english_accents_and_emoji():
    assert non_latin_script('service बहुत late')
    assert not non_latin_script('The café cleaner was punctual 👍')
