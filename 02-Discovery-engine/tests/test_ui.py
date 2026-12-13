"""Exercise the first-time journey without contacting an AI provider."""
from streamlit.testing.v1 import AppTest
from pathlib import Path


def app_test(monkeypatch, tmp_path):
    import engine.storage
    import providers.client
    monkeypatch.setattr(engine.storage, 'ROOT', tmp_path)
    monkeypatch.setattr(providers.client, 'get_key', lambda *args, **kwargs: '')
    monkeypatch.setenv('DEFAULT_PROVIDER','gemini')
    monkeypatch.setenv('DEFAULT_MODEL','gemini-2.5-flash')
    return AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py', default_timeout=30).run()


def button(app, prefix):
    return next(x for x in app.button if x.label.startswith(prefix))



def test_mentor_demo_dataset_loads_all_40_reviews(monkeypatch, tmp_path):
    app=app_test(monkeypatch,tmp_path)
    button(app,'Get started with your data').click().run()
    button(app,'Load demo dataset').click().run()
    assert not app.exception
    assert any('Added 40 unique entries. 0 validation errors and 0 duplicates' in x.value for x in app.success)

def test_new_visitor_can_find_upload_and_load_examples(monkeypatch, tmp_path):
    app=app_test(monkeypatch,tmp_path)
    assert not app.exception
    assert app.sidebar.radio[0].value=='Overview'
    button(app,'Get started with your data').click().run()
    assert app.sidebar.radio[0].value=='Data Upload'
    button(app,'Load example reviews').click().run()
    assert not app.exception
    assert any('3 unique entries' in x.value for x in app.success)
    button(app,'Continue to analysis').click().run()
    assert app.sidebar.radio[0].value=='Analysis Workspace'
    assert button(app,'Analyze feedback').disabled
    assert any('no Gemini key' in x.value for x in app.warning)


def test_existing_dataset_is_not_replaced_by_examples_without_confirmation(monkeypatch,tmp_path):
    app=app_test(monkeypatch,tmp_path)
    button(app,'Get started with your data').click().run()
    button(app,'Load example reviews').click().run()
    assert button(app,'Load example reviews').disabled
    assert any(c.label=='Replace my current dataset with the examples' for c in app.checkbox)


def test_each_page_has_a_working_empty_or_ready_state(monkeypatch,tmp_path):
    app=app_test(monkeypatch,tmp_path)
    for page in ['Data Upload','Analysis Workspace','Discovery Insights','Business Metric and Opportunities',
                 'Evidence Explorer','Golden Set Evaluation','AI Evidence Log','How It Works','Overview']:
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception, f'{page}: {[e.message for e in app.exception]}'


def test_navigate_from_empty_insights_to_upload(monkeypatch,tmp_path):
    app=app_test(monkeypatch,tmp_path)
    app.sidebar.radio[0].set_value('Discovery Insights').run()
    button(app,'Add feedback').click().run()
    assert app.sidebar.radio[0].value=='Data Upload'


def test_guided_analysis_and_discovery_with_mock_ai(monkeypatch,tmp_path):
    import engine.storage
    import engine.analysis
    import engine.discovery
    import providers.client
    from engine.analysis import cache_key, validate_evidence
    from engine.schemas import Extraction
    monkeypatch.setattr(engine.storage,'ROOT',tmp_path)
    monkeypatch.setattr(providers.client,'get_key',lambda *args,**kwargs:'test-key')
    monkeypatch.setenv('DEFAULT_PROVIDER','gemini')
    monkeypatch.setenv('DEFAULT_MODEL','gemini-2.5-flash')

    def fake_process(store,rows,provider,model,batch_size,session_limit,secrets=None,callback=None,**kwargs):
        for row in rows:
            result=Extraction.model_validate({'review_id':row['review_id'],
                'relevance_groups':['uc_customer_experience'],'sentiment':'positive',
                'evidence_quote':row['review_text'],'confidence':'high','evidence_type':'direct statement'})
            item=validate_evidence(result.model_dump(),row)
            item.update({'eligibility':'eligible_customer','eligibility_reason':'test','respondent_type':'customer','language_decision':'english','service_scope_decision':'in_scope',
                'observations':[{'observation_id':'obs_'+row['review_id'],'statement':row['review_text'],
                    'quote':row['review_text'],'exact_quote':True,'semantic_status':'supported'}]})
            store.put_cache(cache_key(row,provider,model),item,{})
        return {'cached':0,'success':len(rows),'failed':0,'input_tokens':0,'output_tokens':0,
                'pending':0,'remaining_allowance':session_limit-len(rows)}

    def fake_discovery(rows,provider,model,**kwargs):
        return ([{'theme_id':'theme_1','supporting_observation_ids':['obs_'+rows[0]['review_id']],'contradicting_observation_ids':[], 'name':'Trust in service','description':'Customers mention reliable work.',
                  'root_cause_hypothesis':'Needs validation','segment':'Not specified','metric_stage':'UC selection',
                  'supporting_ids':[rows[0]['review_id']],'contradicting_ids':[],
                  'customer_side_addressable':'unknown','potential_user_impact':'unknown',
                  'potential_business_impact':'unknown','research_questions':['What builds trust?'],
                  'out_of_scope':False},
                 {'theme_id':'theme_2','name':'Reliable service','description':'Customers mention reliability.',
                  'supporting_observation_ids':['obs_'+rows[1]['review_id']],'contradicting_observation_ids':[],
                  'metric_stage':'unknown','customer_side_addressable':'unknown','research_questions':[]}],{})

    monkeypatch.setattr(engine.analysis,'process',fake_process)
    monkeypatch.setattr(engine.discovery,'generate_themes',fake_discovery)
    app=AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py',default_timeout=30).run()
    button(app,'Get started with your data').click().run()
    button(app,'Load example reviews').click().run()
    button(app,'Continue to analysis').click().run()
    button(app,'Analyze feedback').click().run()
    assert not app.exception
    assert any(x.label=='English entries in sample' and x.value=='3 / 3' for x in app.metric)
    button(app,'Explore insights').click().run()
    assert app.sidebar.radio[0].value=='Discovery Insights' and not app.exception
    app.sidebar.radio[0].set_value('Business Metric and Opportunities').run()
    button(app,'Discover themes').click().run()
    assert not app.exception
    assert any('Trust in service' in x.label for x in app.expander)
    next(x for x in app.selectbox if x.label=='Decision').set_value('approved').run()
    button(app,'Save theme decision').click().run()
    assert not app.exception and any('Approved' in x.label for x in app.expander)
    button(app,'Merge selected themes').click().run()
    assert not app.exception
    assert sum(' · Not reviewed yet' in x.label for x in app.expander)==1
    app.sidebar.radio[0].set_value('Evidence Explorer').run()
    assert not app.exception
    assert any('AI interpretation' in x.value for x in app.markdown)


def test_invalid_replacement_keeps_existing_dataset(monkeypatch,tmp_path):
    import engine.storage
    import providers.client
    import streamlit as st
    monkeypatch.setattr(engine.storage,'ROOT',tmp_path)
    monkeypatch.setattr(providers.client,'get_key',lambda *args,**kwargs:'')
    class BadUpload:
        name='invalid.csv'
        def getvalue(self): return b'review_id,source,review_text\n,reddit,missing id\n'
    original=st.file_uploader
    monkeypatch.setattr(st,'file_uploader',lambda label,*a,**kw: [BadUpload()] if label=='Choose feedback CSV files' else original(label,*a,**kw))
    app=AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py',default_timeout=30).run()
    button(app,'Get started with your data').click().run()
    button(app,'Load example reviews').click().run()
    next(r for r in app.radio if r.label=='How would you like to add these files?').set_value('Replace').run()
    next(c for c in app.checkbox if c.label.startswith('I understand that the current dataset')).check().run()
    button(app,'Check and add feedback').click().run()
    assert any('current dataset has not been changed' in e.value for e in app.error)
    assert any('3 unique entries' in s.value for s in app.success)


def test_golden_set_explains_field_level_agreement(monkeypatch,tmp_path):
    import engine.storage
    import engine.analysis
    import providers.client
    import streamlit as st
    from engine.config import RAW_FIELDS,LABEL_FIELDS
    from engine.ingestion import csv_bytes
    from engine.analysis import cache_key,validate_evidence
    from engine.schemas import Extraction
    monkeypatch.setattr(engine.storage,'ROOT',tmp_path)
    monkeypatch.setattr(providers.client,'get_key',lambda *args,**kwargs:'test-key')
    monkeypatch.setenv('DEFAULT_PROVIDER','gemini')
    monkeypatch.setenv('DEFAULT_MODEL','gemini-2.5-flash')
    reference={**dict.fromkeys(RAW_FIELDS+LABEL_FIELDS,''),'review_id':'case1','source':'playstore',
               'review_text':'The cleaner arrived on time.','sentiment':'positive'}
    class GoldenUpload:
        name='golden.csv'
        def getvalue(self): return csv_bytes([reference],RAW_FIELDS+LABEL_FIELDS)
    original=st.file_uploader
    monkeypatch.setattr(st,'file_uploader',lambda label,*a,**kw: GoldenUpload() if label=='Choose a labeled Golden Set CSV' else original(label,*a,**kw))
    def fake_process(store,rows,provider,model,batch_size,session_limit,secrets=None,callback=None,**kwargs):
        for row in rows:
            result=Extraction.model_validate({'review_id':row['review_id'],
                 'relevance_groups':['uc_customer_experience'],'sentiment':'positive','evidence_quote':row['review_text']})
            item=validate_evidence(result.model_dump(),row)
            item.update({'eligibility':'eligible_customer','eligibility_reason':'test','respondent_type':'customer','language_decision':'english','service_scope_decision':'in_scope',
                'observations':[{'observation_id':'obs_'+row['review_id'],'statement':row['review_text'],
                    'quote':row['review_text'],'exact_quote':True,'semantic_status':'supported'}]})
            store.put_cache(cache_key(row,provider,model),item,{})
        return {'cached':0,'success':len(rows),'failed':0,'input_tokens':0,'output_tokens':0,'pending':0,'remaining_allowance':session_limit-len(rows)}
    monkeypatch.setattr(engine.analysis,'process',fake_process)
    app=AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py',default_timeout=30).run()
    app.sidebar.radio[0].set_value('Golden Set Evaluation').run()
    button(app,'Compare AI with reference answers').click().run()
    assert not app.exception
    assert any(x.label=='Fields that match' for x in app.metric)
    assert any('does not mean' in x.value for x in app.caption)


def golden_csv(review_id):
    from engine.config import RAW_FIELDS,LABEL_FIELDS
    from engine.ingestion import csv_bytes
    row={**dict.fromkeys(RAW_FIELDS+LABEL_FIELDS,''),'review_id':review_id,'source':'playstore',
         'review_text':'The cleaner arrived on time.','sentiment':'positive'}
    return csv_bytes([row],RAW_FIELDS+LABEL_FIELDS)


def test_project_golden_set_is_loaded_without_upload_and_survives_navigation(monkeypatch,tmp_path):
    import engine.config
    project=tmp_path/'project'
    project.mkdir()
    (project/'golden_set_labeled.csv').write_bytes(golden_csv('default1'))
    monkeypatch.setattr(engine.config,'ROOT',project)
    app=app_test(monkeypatch,tmp_path)
    app.sidebar.radio[0].set_value('Golden Set Evaluation').run()
    assert not app.exception
    assert any('golden_set_labeled.csv (project default)' in x.value for x in app.info)
    assert any('1 reference entries are ready' in x.value for x in app.success)
    app.sidebar.radio[0].set_value('Overview').run()
    app.sidebar.radio[0].set_value('Golden Set Evaluation').run()
    assert not app.exception
    assert any('golden_set_labeled.csv (project default)' in x.value for x in app.info)


def test_uploaded_golden_set_stays_selected_and_can_return_to_default(monkeypatch,tmp_path):
    import engine.config
    import streamlit as st
    project=tmp_path/'project'
    project.mkdir()
    (project/'golden_set_labeled.csv').write_bytes(golden_csv('default1'))
    monkeypatch.setattr(engine.config,'ROOT',project)
    class Custom:
        name='replacement.csv'
        def getvalue(self): return golden_csv('custom1')
    original=st.file_uploader
    show_upload={'value':True}
    monkeypatch.setattr(st,'file_uploader',lambda label,*a,**kw: (Custom() if show_upload['value'] else None) if label=='Choose a labeled Golden Set CSV' else original(label,*a,**kw))
    app=app_test(monkeypatch,tmp_path)
    app.sidebar.radio[0].set_value('Golden Set Evaluation').run()
    assert any('replacement.csv (uploaded for this session)' in x.value for x in app.info)
    assert app.session_state['selected_golden_set']['rows'][0]['review_id']=='custom1'
    show_upload['value']=False
    app.sidebar.radio[0].set_value('Overview').run()
    app.sidebar.radio[0].set_value('Golden Set Evaluation').run()
    assert any('replacement.csv (uploaded for this session)' in x.value for x in app.info)
    button(app,'Use project Golden Set instead').click().run()
    assert not app.exception
    assert any('golden_set_labeled.csv (project default)' in x.value for x in app.info)


def test_invalid_uploaded_golden_set_does_not_replace_default(monkeypatch,tmp_path):
    import engine.config
    import streamlit as st
    project=tmp_path/'project'
    project.mkdir()
    (project/'golden_set_labeled.csv').write_bytes(golden_csv('default1'))
    monkeypatch.setattr(engine.config,'ROOT',project)
    class BadGolden:
        name='bad.csv'
        def getvalue(self): return b'review_id,source,review_text\n1,reddit,hello\n'
    original=st.file_uploader
    monkeypatch.setattr(st,'file_uploader',lambda label,*a,**kw: BadGolden() if label=='Choose a labeled Golden Set CSV' else original(label,*a,**kw))
    app=app_test(monkeypatch,tmp_path)
    app.sidebar.radio[0].set_value('Golden Set Evaluation').run()
    assert not app.exception
    assert any('current selection has not changed' in x.value for x in app.error)
    assert any('golden_set_labeled.csv (project default)' in x.value for x in app.info)


def test_missing_project_golden_set_allows_upload(monkeypatch,tmp_path):
    import engine.config
    project=tmp_path/'project'
    project.mkdir()
    monkeypatch.setattr(engine.config,'ROOT',project)
    app=app_test(monkeypatch,tmp_path)
    app.sidebar.radio[0].set_value('Golden Set Evaluation').run()
    assert not app.exception
    assert any('could not be loaded' in x.value for x in app.warning)


def test_custom_golden_set_is_isolated_between_sessions(monkeypatch,tmp_path):
    import engine.config
    import streamlit as st
    project=tmp_path/'project'
    project.mkdir()
    (project/'golden_set_labeled.csv').write_bytes(golden_csv('default1'))
    monkeypatch.setattr(engine.config,'ROOT',project)
    class Custom:
        name='private.csv'
        def getvalue(self): return golden_csv('custom1')
    original=st.file_uploader
    show_upload={'value':True}
    monkeypatch.setattr(st,'file_uploader',lambda label,*a,**kw: (Custom() if show_upload['value'] else None) if label=='Choose a labeled Golden Set CSV' else original(label,*a,**kw))
    first=app_test(monkeypatch,tmp_path)
    first.sidebar.radio[0].set_value('Golden Set Evaluation').run()
    assert any('private.csv (uploaded for this session)' in x.value for x in first.info)
    show_upload['value']=False
    second=app_test(monkeypatch,tmp_path)
    second.sidebar.radio[0].set_value('Golden Set Evaluation').run()
    assert any('golden_set_labeled.csv (project default)' in x.value for x in second.info)


def test_invalid_golden_upload_preserves_previous_custom_selection(monkeypatch,tmp_path):
    import engine.config
    import streamlit as st
    project=tmp_path/'project'
    project.mkdir()
    (project/'golden_set_labeled.csv').write_bytes(golden_csv('default1'))
    monkeypatch.setattr(engine.config,'ROOT',project)
    upload={'name':'valid.csv','content':golden_csv('custom1')}
    class CurrentUpload:
        @property
        def name(self): return upload['name']
        def getvalue(self): return upload['content']
    original=st.file_uploader
    monkeypatch.setattr(st,'file_uploader',lambda label,*a,**kw: CurrentUpload() if label=='Choose a labeled Golden Set CSV' else original(label,*a,**kw))
    app=app_test(monkeypatch,tmp_path)
    app.sidebar.radio[0].set_value('Golden Set Evaluation').run()
    assert app.session_state['selected_golden_set']['rows'][0]['review_id']=='custom1'
    upload.update(name='bad.csv',content=b'review_id,source,review_text\n1,reddit,missing labels\n')
    app.run()
    assert any('current selection has not changed' in x.value for x in app.error)
    assert app.session_state['selected_golden_set']['rows'][0]['review_id']=='custom1'
    assert any('valid.csv (uploaded for this session)' in x.value for x in app.info)


def test_local_model_is_usable_without_a_key(monkeypatch,tmp_path):
    import engine.config
    import engine.storage
    import providers.client
    project=tmp_path/'project'
    project.mkdir()
    (project/'.env').write_text('DEFAULT_PROVIDER=ollama\nDEFAULT_MODEL=llama3.1:8b\n')
    monkeypatch.setattr(engine.config,'ROOT',project)
    monkeypatch.setattr(engine.storage,'ROOT',tmp_path)
    monkeypatch.setattr(providers.client,'provider_status',lambda provider,model,secrets=None: (True,''))
    monkeypatch.delenv('DEFAULT_PROVIDER',raising=False)
    monkeypatch.delenv('DEFAULT_MODEL',raising=False)
    app=AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py',default_timeout=30).run()
    button(app,'Get started with your data').click().run()
    button(app,'Load example reviews').click().run()
    button(app,'Continue to analysis').click().run()
    assert not app.exception and not button(app,'Analyze feedback').disabled
    assert app.session_state['provider']=='ollama' and app.session_state['model']=='llama3.1:8b'
    assert any('without an API key' in x.value for x in app.caption)
    assert next(x for x in app.slider if x.label=='Reviews per AI request').value==1
