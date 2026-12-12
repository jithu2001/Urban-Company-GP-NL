import csv
import io
from datetime import datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from engine.analysis import cache_key, process, results_for, validate_evidence
from engine.config import RAW_FIELDS
from engine.discovery import score_themes, source_theme_counts
from engine.evaluation import compare, evaluate, read_golden
from engine.ingestion import csv_bytes, deduplicate, parse_files, redact
from engine.schemas import Extraction
from engine.storage import Store
from providers.client import ProviderError


def rec(rid='1',text='The cleaner was punctual.',source='playstore'):
    return {**dict.fromkeys(RAW_FIELDS,''),'review_id':rid,'source':source,'review_text':text}

def raw_csv(rows,fields=RAW_FIELDS):
    f=io.StringIO(newline=''); w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows); return f.getvalue().encode()

def ai(rid='1',quote='The cleaner was punctual.',**kwargs):
    return {'review_id':rid,'relevance_groups':['uc_customer_experience'],'sentiment':'positive','evidence_quote':quote,**kwargs}

def with_english_screen(request):
    def wrapped(provider,model,prompt,payload,**kwargs):
        if 'language_reviews' in payload:
            assert 'REFERENCE SECRET' not in str(payload) and 'REFERENCE BARRIER' not in str(payload)
            return {'items':[{'review_id':r['review_id'],'decision':'english','reason':'English text'} for r in payload['language_reviews']]},{}
        if 'scope_reviews' in payload:
            assert 'REFERENCE SECRET' not in str(payload) and 'REFERENCE BARRIER' not in str(payload)
            return {'items':[{'review_id':r['review_id'],'decision':'in_scope','reason':'Not InstaHelp'} for r in payload['scope_reviews']]},{}
        return request(provider,model,prompt,payload,**kwargs)
    return wrapped

def test_valid_multiline_optional_columns_and_alias():
    rows,errors,n=parse_files([('a.csv',b'\xef\xbb\xbfreview_id,source,review_text\nabc,Google Play Store,"line one, yes\nline two"\n')])
    assert not errors and n==1
    assert rows[0]['source']=='playstore' and rows[0]['review_text']=='line one, yes\nline two'
    assert rows[0]['rating']==''

def test_multiple_files_invalid_and_duplicate_ids():
    files=[('one.csv',raw_csv([rec()])),('two.csv',raw_csv([rec('1','Other review','reddit'),rec('2','Something else','app_store')]))]
    rows,errors,n=parse_files(files); unique,excluded=deduplicate(rows)
    assert (n,len(unique),len(excluded))==(3,2,1)
    assert excluded[0]['exclusion_reason']=='Duplicate review_id'
    _,errors,_=parse_files([('bad.csv',b'review_id,source,review_text\n,reddit,test\n')])
    assert errors[0]['row']==2 and 'review_id' in errors[0]['reason']
    _,errors,_=parse_files([('bad.csv',b'no,columns\n1,2\n')]); assert 'Missing columns' in errors[0]['reason']

def test_cross_source_and_near_duplicate():
    a=rec('a','The service was very quick and the cleaner arrived exactly when we expected her to arrive.','playstore')
    b=rec('b',a['review_text'],'reddit')
    unique,excluded=deduplicate([a,b]); assert len(unique)==1 and 'cross-source' in excluded[0]['exclusion_reason']

def test_redaction_and_csv_formula_injection():
    value=redact('Contact 9876543210 or foo@example.com\nAddress: 123 Road\nHello u/name')
    assert '[phone]' in value and '[email]' in value and '[address]' in value and '[user]' in value
    exported=csv_bytes([rec(text='=HYPERLINK("bad")')],RAW_FIELDS).decode('utf-8-sig')
    parsed=list(csv.DictReader(io.StringIO(exported)))[0]
    assert parsed['review_text'].startswith("'=")

def test_invalid_structured_response():
    with pytest.raises(ValidationError): Extraction.model_validate({'review_id':'1','relevance_groups':['invalid'],'sentiment':'positive'})

def test_unsupported_evidence_and_negative_review_do_not_prove_churn():
    row=rec(text='A very bad experience.')
    data=validate_evidence(ai(quote='invented quote',repeat_booking_status='did not return',repeat_within_90_days='yes'),row)
    assert not data['evidence_valid'] and data['repeat_booking_status']=='unknown' and data['repeat_within_90_days']=='unknown'

def test_cancelled_and_warranty_not_qualifying():
    for text in ['The service was cancelled within 20 days.', 'Warranty revisit was done within 30 days.']:
        data=validate_evidence(ai(quote=text,repeat_booking_status='returned',repeat_within_90_days='yes'),rec(text=text))
        assert data['repeat_booking_status']=='unknown' and data['repeat_within_90_days']=='unknown'

def test_ninety_week_not_ninety_days():
    text='The service was completed after 90 weeks.'
    data=validate_evidence(ai(quote=text,repeat_within_90_days='yes'),rec(text=text))
    assert data['repeat_within_90_days']=='unknown'

def test_repeat_status_unknown_not_fabricated():
    item=Extraction.model_validate(ai()); assert item.repeat_booking_status=='unknown' and item.repeat_within_90_days=='unknown'

def test_matching_sets_and_free_text_human_review():
    assert compare('journey_stage','service; booking',['booking','service'])
    assert not compare('journey_stage','service',['booking'])
    pred={**ai(), 'service_category':[], 'journey_stage':[]}
    details,_,_=evaluate([{'review_id':'1','sentiment':'negative','repeat_barrier':'late'}],[pred])
    assert next(d for d in details if d['field']=='sentiment')['agreement'] is False
    assert next(d for d in details if d['field']=='repeat_barrier')['assessment']=='human review required'

def test_golden_set_no_label_leakage(tmp_path):
    fields=RAW_FIELDS+['uc_customer_status','service_category','sentiment','service_experience','journey_stage','need_type','subsequent_service_need','repeat_booking_status','repeat_within_90_days','alternative_provider','repeat_barrier','repeat_driver','opportunity_theme','evidence_quote','annotation_notes']
    labeled={**rec(),'sentiment':'REFERENCE SECRET','repeat_barrier':'REFERENCE BARRIER'}
    rows,refs,errors=read_golden('gold.csv',raw_csv([labeled],fields))
    assert not errors and refs[0]['sentiment']=='REFERENCE SECRET' and 'sentiment' not in rows[0]
    def request(provider,model,prompt,payload,**kw):
        assert 'REFERENCE SECRET' not in str(payload) and 'REFERENCE BARRIER' not in str(payload)
        return {'items':[ai()]},{'input_tokens':10,'output_tokens':20}
    store=Store('a'*32,tmp_path)
    try: assert process(store,rows,'gemini','m',requester=with_english_screen(request))['success']==1
    finally: store.close()

def test_session_isolation_cache_and_recovery(tmp_path):
    s1=Store('a'*32,tmp_path); s2=Store('b'*32,tmp_path); row=rec()
    try:
        s1.replace([row],[]); assert not s2.records()
        def fail(*a,**kw): raise ProviderError('temporary failure')
        assert process(s1,[row],'gemini','m',session_limit=3,requester=fail)['failed']==1
        def success(*a,**kw): return {'items':[ai()]},{'input_tokens':10,'output_tokens':5}
        assert process(s1,[row],'gemini','m',session_limit=3,requester=with_english_screen(success))['success']==1
        assert len(results_for(s1,[row],'gemini','m'))==1
        assert len(results_for(s2,[row],'gemini','m'))==0
        assert process(s1,[row],'gemini','m',session_limit=3,requester=fail)['cached']==1
        assert cache_key(row,'gemini','m')!=cache_key(row,'openai','m')
    finally: s1.close(); s2.close()

def test_malformed_output_retried(tmp_path):
    s=Store('c'*32,tmp_path); calls=[]
    def flaky(*a,**kw):
        calls.append(1)
        return ({'items':[{}]} if len(calls)==1 else {'items':[ai()]}),{'input_tokens':1,'output_tokens':1}
    try:
        result=process(s,[rec()],'openai','m',requester=with_english_screen(flaky))
        assert result['success']==1 and len(calls)==2 and result['input_tokens']==2
    finally: s.close()

def test_score_denominator_and_source_percent():
    rows=[{**rec('1'),**ai(),'evidence_valid':True,'evidence_type':'direct statement','confidence':'high'},
          {**rec('2',source='reddit'),**ai('2'),'evidence_valid':True,'evidence_type':'direct statement','confidence':'high'}]
    theme={'name':'Trust','supporting_ids':['1'],'contradicting_ids':[],'metric_stage':'UC selection','customer_side_addressable':'yes','potential_user_impact':'high'}
    scored=score_themes([theme],rows)[0]
    assert scored['supporting_count']==1 and scored['denominator']==2 and scored['evidence_percent']==50
    assert scored['priority_score']==round(100*(.25*.5+.2+.15/3+.15+.15+.1),1)
    counts=source_theme_counts([scored],rows)
    assert next(c for c in counts if c['source']=='playstore')['percentage']==100
    assert next(c for c in counts if c['source']=='reddit')['percentage']==0

def test_real_golden_compatibility():
    path=Path(__file__).parents[1]/'golden_set_labeled.csv'
    if not path.exists(): pytest.skip('optional user-provided golden set absent')
    rows,refs,errors=read_golden(path.name,path.read_bytes())
    assert not errors and len(rows)==len(refs)==20

def test_provider_response_formats(monkeypatch):
    from providers.client import request_json
    cases={
        'gemini':({'candidates':[{'content':{'parts':[{'text':'{"ok":true}\n]}'}]}}], 'usageMetadata':{'promptTokenCount':3,'candidatesTokenCount':2}},'GEMINI_API_KEY'),
        'openai':({'choices':[{'message':{'content':'{"ok":true}'}}], 'usage':{'prompt_tokens':3,'completion_tokens':2}},'OPENAI_API_KEY'),
        'anthropic':({'content':[{'type':'text','text':'{"ok":true}'}], 'usage':{'input_tokens':3,'output_tokens':2}},'ANTHROPIC_API_KEY')}
    class Response:
        status_code=200
        def __init__(self,value): self.value=value
        def json(self): return self.value
    class Http:
        def __init__(self,value): self.value=value
        def post(self,url,**kwargs):
            assert 'dummy-key' not in url
            return Response(self.value)
    for provider,(data,key) in cases.items():
        monkeypatch.setenv(key,'dummy-key')
        parsed,usage=request_json(provider,'test-model','prompt',{'reviews':[]},transport=Http(data),max_attempts=1)
        assert parsed=={'ok':True} and usage=={'input_tokens':3,'output_tokens':2}

def test_untrusted_trailing_json_is_rejected():
    from providers.client import parse_json
    assert parse_json('{"ok":true}\n]}')=={'ok':True}
    with pytest.raises(ValueError): parse_json('{"ok":true}{"other":true}')

def test_retention_unknown_not_counted():
    from engine.analysis import retention_evidence
    assert not retention_evidence({'evidence_valid':True,'repeat_booking_status':'unknown','repeat_barrier':'unknown','repeat_driver':'unknown','subsequent_service_need':'unknown'})

def test_future_intent_not_a_completed_repeat():
    text='I will book this service again.'
    data=validate_evidence(ai(quote=text,repeat_booking_status='returned'),rec(text=text))
    assert data['repeat_booking_status']=='unknown'


def test_ollama_chat_uses_local_schema_and_no_key(monkeypatch):
    import json
    from providers.client import request_json
    monkeypatch.delenv('OLLAMA_BASE_URL',raising=False)
    seen={}
    class Response:
        status_code=200
        def json(self): return {'message':{'content':'{"answer":"ok"}'},'prompt_eval_count':11,'eval_count':3,'done_reason':'stop'}
    class Http:
        def post(self,url,**kwargs): seen.update(url=url,**kwargs); return Response()
    schema={'type':'object','properties':{'answer':{'type':'string','default':''}}}
    result,usage=request_json('ollama','llama3.1:8b','Return JSON',{'reviews':[]},transport=Http(),schema=schema,max_attempts=1)
    assert result=={'answer':'ok'} and usage=={'input_tokens':11,'output_tokens':3}
    assert seen['url']=='http://127.0.0.1:11434/api/chat'
    assert 'Authorization' not in seen['headers'] and seen['json']['format']['required']==['answer']
    assert seen['json']['stream'] is False and seen['timeout']==(5,600)
    assert 'required' not in schema  # The caller's schema is not mutated.


def test_ollama_status_checks_installed_models_and_unavailable_server(monkeypatch):
    import requests
    from providers.client import provider_status
    monkeypatch.delenv('OLLAMA_BASE_URL',raising=False)
    class Response:
        def raise_for_status(self): pass
        def json(self): return {'models':[{'name':'llama3.1:8b'}]}
    class Http:
        def get(self,url,**kwargs): return Response()
    assert provider_status('ollama','llama3.1:8b',transport=Http())==(True,'')
    assert 'not installed' in provider_status('ollama','missing:latest',transport=Http())[1]
    class Offline:
        def get(self,url,**kwargs): raise requests.ConnectionError()
    assert 'Cannot connect' in provider_status('ollama','llama3.1:8b',transport=Offline())[1]


def test_ollama_refuses_remote_endpoint_and_overlong_input(monkeypatch):
    from providers.client import request_json,ProviderError
    monkeypatch.setenv('OLLAMA_BASE_URL','http://example.com:11434')
    with pytest.raises(ProviderError,match='local HTTP address'):
        request_json('ollama','llama3.1:8b','prompt',{},max_attempts=1)
    monkeypatch.setenv('OLLAMA_BASE_URL','http://127.0.0.1:11434')
    with pytest.raises(ProviderError,match='too long'):
        request_json('ollama','llama3.1:8b','x'*6001,{},max_attempts=1)


def test_local_extraction_passes_schema_to_model(tmp_path):
    store=Store('d'*32,tmp_path)
    def request(provider,model,prompt,payload,**kwargs):
        assert kwargs['schema']['$defs']['Extraction']['properties']['evidence_quote']['type']=='string'
        return {'items':[ai()]},{'input_tokens':10,'output_tokens':3}
    try:
        assert process(store,[rec()],'ollama','llama3.1:8b',batch_size=1,requester=with_english_screen(request))['success']==1
    finally: store.close()


def test_local_theme_discovery_bounds_consolidation_and_keeps_evidence():
    from engine.discovery import generate_themes
    rows=[]
    for i in range(11):
        text=f'Feedback number {i}.'
        rows.append({**rec(str(i),text=text),'relevance_groups':['uc_customer_experience'],
                     'eligibility':'eligible_customer','respondent_type':'customer','evidence_quote':text,'language_decision':'english','service_scope_decision':'in_scope',
                     'evidence_valid':True,'observations':[{'observation_id':f'obs_{i}','statement':text,
                         'quote':text,'exact_quote':True,'semantic_status':'supported'}]})
    calls=[]
    def theme(name,ids):
        return {'name':name,'description':'A potential pattern','supporting_observation_ids':ids,
                'contradicting_observation_ids':[],'metric_stage':'unknown'}
    def request(provider,model,prompt,payload,**kwargs):
        assert provider=='ollama' and 'schema' in kwargs
        calls.append(payload)
        if 'observations' in payload:
            assert len(payload['observations'])<=5
            return {'themes':[theme('Pattern '+r['observation_id'],[r['observation_id']]) for r in payload['observations']]},{'input_tokens':1,'output_tokens':1}
        if 'claims' in payload:
            return {'respondent_type':'customer','role_quote':payload['review_text'],'role_reason':'test',
                    'judgments':[{'claim_id':c['claim_id'],'verdict':'supported','reason':'test'} for c in payload['claims']]},{'input_tokens':1,'output_tokens':1}
        assert len(payload['candidate_themes'])<=5
        ids=[i for item in payload['candidate_themes'] for i in item['supporting_observation_ids']]
        return {'themes':[theme('Combined',ids)]},{'input_tokens':1,'output_tokens':1}
    themes,usage=generate_themes(rows,'ollama','llama3.1:8b',requester=request)
    assert {i for t in themes for i in t['supporting_ids']}=={str(i) for i in range(11)}
    assert usage['input_tokens']==len(calls)
