"""Urban Company — AI Discovery Engine. Run: streamlit run app.py."""
import html
import re
import hashlib
import json
import os
from pathlib import Path
import uuid
from collections import Counter
from datetime import datetime, timezone

import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv
from pydantic import ValidationError

from engine.config import (ROOT, RAW_FIELDS, LABEL_FIELDS, CATEGORICAL_FIELDS, MULTI_FIELDS,
                           SCHEMA_DESCRIPTIONS, PROMPT_VERSION, THEME_VERSION, STAGES, integer_env)
from engine.ingestion import parse_files, deduplicate, csv_bytes, redact
from engine.storage import Store
from engine.analysis import process, results_for, is_relevant, retention_evidence, theme_eligible
from engine.discovery import generate_themes, score_themes, source_theme_counts, snapshot_hash, observation_index, WEIGHTS
from engine.opportunities import (apply_theme_reviews, theme_export, opportunities, excluded_feedback, THEME_FIELDS, OPPORTUNITY_FIELDS, EXCLUDED_FIELDS)
from engine.evaluation import read_golden, evaluate, evaluate_observation_quotes
from engine.language import LANGUAGE_VERSION
from engine.scope import SCOPE_VERSION
from engine.sampling import process_english_target
from engine.metrics import distribution, unknown_rates
from engine.report import evidence_log, as_html
from providers.client import ProviderError, provider_status
from ui.components import apply_theme, brand, page_heading, section, hero, step, note, sidebar_status

st.set_page_config(page_title='Urban Company — AI Discovery Engine', page_icon='🔎', layout='wide')
apply_theme()
load_dotenv(ROOT / '.env', override=False)
MODEL_DEFAULTS={'ollama':'llama3.1:8b','gemini':'gemini-2.5-flash','openai':'gpt-4o-mini','anthropic':'claude-3-5-haiku-latest'}
if 'owner' not in st.session_state: st.session_state.owner=uuid.uuid4().hex
if 'provider' not in st.session_state: st.session_state.provider=os.getenv('DEFAULT_PROVIDER','ollama')
if 'model' not in st.session_state: st.session_state.model=os.getenv('DEFAULT_MODEL') or MODEL_DEFAULTS.get(st.session_state.provider,MODEL_DEFAULTS['ollama'])
if st.session_state.get('analysis_summary') and 'target' not in st.session_state.analysis_summary:
    st.session_state.pop('analysis_summary',None)
store=Store(st.session_state.owner)
records=store.records()
excluded=store.excluded()
provider=st.session_state.provider
model=st.session_state.model
results=results_for(store,records,provider,model)
relevant=[r for r in results if is_relevant(r)]
raw_meta=store.get_metadata('upload_counts',{})
raw_count=raw_meta.get('raw',len(records)+len(excluded))
valid_count=raw_meta.get('valid',len(records)+len(excluded))
last_eval=store.get_metadata('last_eval',None)
if last_eval and (last_eval.get('language_policy')!=LANGUAGE_VERSION or last_eval.get('scope_policy')!=SCOPE_VERSION): last_eval=None
stored_theme=store.latest_themes()
snapshot=snapshot_hash(results,provider,model)
theme_fresh=bool(stored_theme and stored_theme.get('snapshot')==snapshot)
reviewed_themes=apply_theme_reviews(stored_theme.get('themes',[]),store.theme_reviews(snapshot),store.theme_merges(snapshot)) if theme_fresh else []
themes=score_themes(reviewed_themes,results) if theme_fresh else []
eligible=[r for r in results if theme_eligible(r)]
exclusions=excluded_feedback(excluded,store.get_metadata('all_upload_errors',store.get_metadata('upload_errors',[])),results,stored_theme.get('usage',{}).get('theme_link_exclusions',[]) if theme_fresh else [])
feedback_exclusions=[r for r in exclusions if r.get('exclusion_scope')!='theme evidence link']
opportunity_rows=opportunities(themes,results)
max_rows=integer_env('MAX_UPLOAD_ROWS',10000)
max_bytes=integer_env('MAX_UPLOAD_MB',10)*1024*1024
session_limit=integer_env('SESSION_ANALYSIS_LIMIT',30)

def safe_secrets():
    try: return st.secrets
    except Exception: return {}

def frame(rows): return pd.DataFrame(rows)

def table(rows, **kwargs):
    st.dataframe(frame(rows),use_container_width=True,hide_index=True,**kwargs)

def download(label,rows,filename,fields=None,key=None):
    st.download_button(label,csv_bytes(rows,fields),filename,'text/csv',key=key)

def load_files(items,mode):
    files=[(item.name,item.getvalue()) for item in items]
    old_raw=raw_count if mode=='Append' else 0
    old_valid=valid_count if mode=='Append' else 0
    old_errors=store.get_metadata('all_upload_errors',store.get_metadata('upload_errors',[])) if mode=='Append' else []
    parsed, errors, raw = parse_files(files,max_bytes,max_rows)
    if not parsed:
        st.error('No valid feedback was found. Check the file and try again; your current dataset has not been changed.')
        if errors: table(errors)
        return
    if mode=='Append' and len(parsed)+len(records)>max_rows:
        st.error(f'Append would exceed the {max_rows:,} unique-record session limit.'); return
    combined=(records if mode=='Append' else [])+parsed
    unique,dupes=deduplicate(combined)
    previous_excluded=excluded if mode=='Append' else []
    store.replace(unique,previous_excluded+dupes)
    store.set_metadata('upload_counts',{'raw':old_raw+raw,'valid':old_valid+len(parsed)})
    raw_sources=Counter(store.get_metadata('raw_sources',{}) if mode=='Append' else {})
    raw_sources.update(r['source'] for r in parsed)
    raw_sources.update(e['source'] for e in errors if e.get('source'))
    store.set_metadata('raw_sources',dict(raw_sources))
    store.set_metadata('upload_errors',errors)
    store.set_metadata('all_upload_errors',old_errors+errors)
    st.session_state.last_upload={'accepted':len(unique)-(len(records) if mode=='Append' else 0),'rejected':len(errors),'duplicate':len(dupes),'raw':raw}
    st.session_state.pop('analysis_summary',None)
    st.session_state.pop('theme_last_run',None)
    st.rerun()

def render_filters(rows, key_prefix):
    if not rows: return []
    with st.expander('Filters', expanded=False):
        c1,c2,c3=st.columns(3)
        sources=c1.multiselect('Source',sorted({r['source'] for r in rows}),key=key_prefix+'source')
        categories=c2.multiselect('Service category',sorted({x for r in rows for x in r.get('service_category',[])}),key=key_prefix+'category')
        statuses=c3.multiselect('Customer status',sorted({r.get('uc_customer_status','unknown') for r in rows}),key=key_prefix+'status')
        c4,c5,c6=st.columns(3)
        sentiments=c4.multiselect('Sentiment',sorted({r.get('sentiment','unknown') for r in rows}),key=key_prefix+'sentiment')
        confidences=c5.multiselect('Confidence',sorted({r.get('confidence','unknown') for r in rows}),key=key_prefix+'confidence')
        theme_names=c6.multiselect('Theme',sorted(t['name'] for t in themes),key=key_prefix+'theme')
        start=st.date_input('Published on or after',value=None,key=key_prefix+'start')
        end=st.date_input('Published on or before',value=None,key=key_prefix+'end')
    theme_ids={i for t in themes if t['name'] in theme_names for i in t['supporting_ids']}
    def include(r):
        if sources and r['source'] not in sources: return False
        if categories and not set(categories).intersection(r.get('service_category',[])): return False
        if statuses and r.get('uc_customer_status','unknown') not in statuses: return False
        if sentiments and r.get('sentiment','unknown') not in sentiments: return False
        if confidences and r.get('confidence','unknown') not in confidences: return False
        if theme_names and r['review_id'] not in theme_ids: return False
        if start or end:
            date=pd.to_datetime(r.get('published_date',''),errors='coerce',utc=True)
            if pd.isna(date) or (start and date.date()<start) or (end and date.date()>end): return False
        return True
    return [r for r in rows if include(r)]

def schema_guide():
    table([{'Column':name,'Required':'Yes' if SCHEMA_DESCRIPTIONS[name][2] else 'No','Description':SCHEMA_DESCRIPTIONS[name][0],'Example':SCHEMA_DESCRIPTIONS[name][1]} for name in RAW_FIELDS])

DEMO_PATH=ROOT/'data'/'samples'/'mentor_demo.csv'

def synthetic():
    return [dict(zip(RAW_FIELDS,x)) for x in [
        ('synthetic-001','playstore','https://example.com/review/1','2025-01-04','','5','Synthetic example','The cleaner arrived on time. I booked the service again last month.','','','example_synthetic'),
        ('synthetic-002','reddit','https://example.com/review/2','2025-02-10','','','','I usually ask my neighbour for a local plumber.','Synthetic household discussion','synthetic example','example_synthetic'),
        ('synthetic-003','appstore','https://example.com/review/3','2025-03-08','','2','Synthetic example','The app made it hard to decide which service to choose.','','','example_synthetic')]]

def status_panel():
    counts=Counter(x['status'] for x in store.attempts())
    st.caption(f"Session allowance: {max(0,session_limit-store.get_metadata('analysis_spent',0))} / {session_limit} review attempts remaining. Failed attempts count; cached results do not.")
    if counts: st.caption(f"Attempts: {counts.get('success',0)} successful, {counts.get('failed',0)} failed. Started records are retried when analysis resumes.")

pages=['Overview','Data Upload','Analysis Workspace','Discovery Insights','Business Metric and Opportunities','Evidence Explorer','Golden Set Evaluation','AI Evidence Log','How It Works']
nav_labels={'Overview':'Overview','Data Upload':'01  Add feedback','Analysis Workspace':'02  Analyze feedback',
            'Discovery Insights':'03  Explore patterns','Business Metric and Opportunities':'04  Find opportunities',
            'Evidence Explorer':'Evidence library','Golden Set Evaluation':'AI quality check',
            'AI Evidence Log':'Evidence log','How It Works':'How it works'}
page_titles={
    'Overview':('YOUR WORKSPACE','Research overview','Turn customer feedback into questions worth exploring.'),
    'Data Upload':('01 · ADD YOUR DATA','Bring in your feedback','Upload reviews and comments, then check what is ready for analysis.'),
    'Analysis Workspace':('02 · ANALYZE','Find the signals','Choose a sample and let the AI identify experiences, needs and possible barriers.'),
    'Discovery Insights':('03 · EXPLORE','Explore the patterns','See what appears across the feedback you have analyzed.'),
    'Business Metric and Opportunities':('04 · PRIORITIZE','What should we look into?','Themes that keep coming up in customer feedback, and the questions worth researching next.'),
    'Evidence Explorer':('RESEARCH LIBRARY','Read the evidence','Explore individual comments and check what the AI found in each one.'),
    'Golden Set Evaluation':('QUALITY CHECK','Check the AI’s work','Compare the AI’s labels with a set of reference answers.'),
    'AI Evidence Log':('YOUR RESEARCH RECORD','Evidence log','Keep a clear record of the data, analysis and limitations behind your findings.'),
    'How It Works':('START HERE','A guide to your workspace','Follow the research journey from feedback to a better question.')}

def navigate(destination):
    st.session_state.navigation=destination

with st.sidebar:
    brand()
    st.markdown('<div class="nav-eyebrow">Workspace</div>',unsafe_allow_html=True)
    page=st.radio('Navigate',pages,key='navigation',format_func=lambda value:nav_labels[value],label_visibility='collapsed')
    if not records: sidebar_status('Ready when you are','Add a CSV or try the example data to get started.')
    elif not results: sidebar_status(f'{len(records):,} reviews ready','Run an analysis to begin finding patterns.')
    elif not themes: sidebar_status(f'{len(results):,} reviews analyzed','Discover themes to turn evidence into opportunities.')
    else: sidebar_status(f'{len(themes):,} themes discovered','Explore the evidence and refine your questions.')
    with st.expander('Session & privacy'):
        st.caption('This workspace belongs to your current browser session. Public feedback is not a representative customer sample.')
        st.caption('This is an independent research project, not affiliated with Urban Company.')
        confirm_delete=st.checkbox('I want to delete this session’s data',key='confirm_delete')
        if st.button('Delete session data',disabled=not confirm_delete):
            store.delete()
            for key in list(st.session_state.keys()): del st.session_state[key]
            st.rerun()

page_heading(*page_titles[page])

if page=='Overview':
    if not records:
        hero('WELCOME TO YOUR RESEARCH WORKSPACE', 'Understand what brings customers back.',
             'Explore customer feedback, uncover patterns and turn what you learn into questions for further research.',
             'BUILT FOR CURIOUS PRODUCT TEAMS')
        st.write('')
        left, right = st.columns([1, 2])
        with left:
            st.button('Get started with your data  →', type='primary', on_click=navigate, args=('Data Upload',), use_container_width=True)
        with right:
            st.caption('New here? You can try a small set of clearly labeled example reviews on the next page.')
        section('A clear path from feedback to insight', 'You can begin with a small sample and explore at your own pace.', 'HOW IT WORKS')
        a,b,c=st.columns(3)
        with a: step('01', 'Add feedback', 'Upload one or more CSV files. We will check the format and flag duplicate entries.')
        with b: step('02', 'Analyze a sample', 'Choose how many reviews to examine. The AI identifies experiences, needs and possible barriers.')
        with c: step('03', 'Explore the evidence', 'Discover themes, read original comments and decide what needs more research.')
        st.write('')
        note('A useful starting point, not a customer census.', 'Public feedback reflects people who chose to post. Findings are hypotheses to validate, not an actual repeat-booking rate.')
    else:
        if not results:
            next_title, next_copy, next_page, next_button = 'Your feedback is ready to explore.', 'Choose a sample to find the first signals in your dataset.', 'Analysis Workspace', 'Set up your analysis  →'
        elif not themes:
            next_title, next_copy, next_page, next_button = 'You have analyzed your first feedback.', 'Bring the evidence together to discover recurring themes.', 'Business Metric and Opportunities', 'Discover opportunities  →'
        else:
            next_title, next_copy, next_page, next_button = 'Your research is taking shape.', 'Review the themes and trace each one back to the original feedback.', 'Business Metric and Opportunities', 'Explore opportunities  →'
        hero('YOUR NEXT STEP', next_title, next_copy, 'EVIDENCE BEFORE ASSUMPTIONS')
        st.write('')
        cta, context = st.columns([1,2])
        with cta: st.button(next_button,type='primary',on_click=navigate,args=(next_page,),use_container_width=True)
        with context: st.caption('This is an independent research tool and is not affiliated with Urban Company.')
        section('Your research at a glance', 'A snapshot of the work completed in this session.', 'WORKSPACE SUMMARY')
        a,b,c,d=st.columns(4)
        a.metric('Feedback uploaded',f'{raw_count:,}',help='Rows read from the uploaded files, before cleaning.')
        b.metric('Unique feedback',f'{len(records):,}',help='Valid feedback remaining after duplicate checks.')
        c.metric('Entries screened',f"{sum(r.get('analysis_version')==PROMPT_VERSION for r in results):,}",help='Entries screened under the current language and service-scope rules, including exclusions.')
        d.metric('Relevant feedback',f'{len(relevant):,}',help='Potentially relevant analyzed feedback, including entries needing review.')
        a,b,c=st.columns(3)
        a.metric('Eligible for themes',len(eligible),help='Customer or prospective feedback with an exact quote and an AI-supported observation.')
        b.metric('Excluded or needs review',len(feedback_exclusions),help='Duplicate and invalid rows plus analyzed entries not eligible for themes.')
        c.metric('Not yet screened',len(records)-sum(r.get('analysis_version')==PROMPT_VERSION for r in results))
        st.caption('Eligibility is determined by fallible AI checks. Ambiguous entries remain available in the evidence library.')
        a,b,c=st.columns(3)
        a.metric('Repeat-related evidence',f"{sum(retention_evidence(r) for r in relevant):,}",help='Relevant feedback with a matching quote and a possible repeat-related need, behavior, driver or barrier. This is not a count of repeat bookings.')
        b.metric('Themes discovered',f'{len(themes):,}',help='Patterns generated from the current analysis and its supporting quotes.')
        agreement=f"{last_eval['agreement']:.1f}%" if last_eval and last_eval.get('agreement') is not None else 'Not yet checked'
        c.metric('Reference-label agreement',agreement,help='Percentage of automatically compared fields matching the Golden Set. It is not the percentage of completely correct reviews.')
        if last_eval:
            st.caption(f"Reference-label agreement compares individual fields in the last evaluation of {last_eval.get('golden_set','a Golden Set')} ({last_eval.get('provider','')} / {last_eval.get('model','')}); it is not overall accuracy. Open AI quality check to inspect differences.")
        section('Understand your dataset', 'See where the feedback came from and how much has moved through each step.', 'DATA QUALITY')
        sources_tab, funnel_tab = st.tabs(['Sources', 'Processing stages'])
        with sources_tab:
            processed=distribution(records,'source')
            raw_sources=store.get_metadata('raw_sources',{})
            counts=[{'Source':source,'Uploaded rows':raw_sources.get(source,0),'Unique valid entries':processed.get(source,0)} for source in sorted(set(raw_sources)|set(processed))]
            left,right=st.columns([3,2])
            with left:
                fig=px.bar(x=list(processed),y=list(processed.values()),labels={'x':'Source','y':'Unique entries'},color_discrete_sequence=['#2B2539'])
                fig.update_layout(paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',margin=dict(l=5,r=10,t=15,b=0),height=270,bargap=.55,font_color='#7B6767')
                fig.update_yaxes(gridcolor='#E4E0DA'); fig.update_xaxes(showgrid=False)
                st.plotly_chart(fig,use_container_width=True)
            with right:
                st.write('**By platform**')
                table(counts)
                st.caption('Rows without a readable source cannot be attributed to a platform.')
        with funnel_tab:
            funnel=[{'Stage':'Uploaded','Entries':raw_count},{'Stage':'Valid','Entries':valid_count},{'Stage':'Unique','Entries':len(records)},{'Stage':'Analyzed','Entries':len(results)},{'Stage':'Relevant','Entries':len(relevant)},{'Stage':'Repeat-related evidence','Entries':sum(retention_evidence(r) for r in relevant)}]
            table(funnel)
            st.caption('Relevance is determined after analysis. Not every uploaded entry has necessarily been analyzed.')
        section('Opportunities to explore', 'Themes are prompts for research, supported by the feedback you have analyzed.', 'DISCOVERY')
        if themes:
            table([{'Theme':t['name'],'Supporting entries':t['supporting_count'],'Total Entries':t['denominator'],'Evidence in sample':f"{t['evidence_percent']}%",'Review':t.get('review_status','pending')} for t in themes[:5]])
            st.button('View all opportunities  →',on_click=navigate,args=('Business Metric and Opportunities',))
        else:
            note('No themes yet.', 'After analyzing feedback, use Discover opportunities to group the evidence into possible patterns.')
        st.write('')
        note('Keep the sample in mind.', 'Public feedback is self-selected and may overrepresent some sources. These counts do not represent all customers or an actual 90-day repeat rate.')

elif page=='Data Upload':
    note('What you need:', 'A CSV with a review ID, source and review text on every row. Ratings, dates and links are optional.')
    section('Upload your files', 'You can add more than one file at a time.', 'STEP 01')
    uploads=st.file_uploader('Choose feedback CSV files',type=['csv'],accept_multiple_files=True,
                             help='Supports UTF-8 CSV files, including reviews with commas or line breaks.')
    st.caption(f'Up to {max_bytes//1024//1024} MB per file and {max_rows:,} records per session. Duplicate IDs and repeated feedback are flagged.')
    mode='Append'
    replace_confirmed=True
    if records:
        mode=st.radio('How would you like to add these files?', ['Append','Replace'], horizontal=True,
                      format_func=lambda x: 'Add to my existing feedback' if x=='Append' else 'Replace my current dataset')
        if mode=='Replace':
            st.warning('Replacing removes the current dataset and its discovered themes from this session.')
            replace_confirmed=st.checkbox('I understand that the current dataset will be replaced',key='replace_data_confirm')
    if st.button('Check and add feedback  →',disabled=not uploads or not replace_confirmed,type='primary'):
        load_files(uploads,mode)
    if st.session_state.get('last_upload'):
        x=st.session_state.last_upload
        st.success(f"Added {x['accepted']:,} unique entries. {x['rejected']:,} validation errors and {x['duplicate']:,} duplicates were flagged in the last upload.")
    errors=store.get_metadata('upload_errors',[])
    if errors:
        with st.expander(f'View validation issues ({len(errors)})',expanded=True):
            st.caption('Row numbers refer to file lines; a multi-line review can span several lines.')
            table(errors)
    if records:
        section('Your feedback is ready', f'{len(records):,} unique entries are available in this session.', 'CURRENT DATASET')
        a,b=st.columns([1,2])
        with a: st.button('Continue to analysis  →',type='primary',on_click=navigate,args=('Analysis Workspace',),use_container_width=True)
        with b: download('Download cleaned feedback',records,'cleaned_feedback.csv',RAW_FIELDS)
        with st.expander('Preview your cleaned feedback'):
            st.caption('Showing up to 30 entries. Common contact details are masked, but masking is not complete de-identification.')
            table([{k:r.get(k,'') for k in RAW_FIELDS} for r in records[:30]])
        if excluded:
            with st.expander(f'Review excluded duplicates ({len(excluded):,})'):
                st.caption('Exact and possible near-duplicates are excluded so repeated text does not dominate the analysis. Review the reasons before drawing conclusions.')
                table(excluded[:100])
        if exclusions:
            with st.expander('All exclusions and reasons'):
                table(exclusions)
                download('Download all excluded feedback',exclusions,'excluded_feedback.csv',EXCLUDED_FIELDS,key='upload_exclusions')
    section('Need a little help getting started?', 'Use a template, check the required columns or explore a small practice dataset.', 'HELP & EXAMPLES')
    with st.expander('See the CSV format and download a template'):
        st.write('Every row needs **review_id**, **source** and **review_text**. Other columns are optional.')
        schema_guide()
        st.caption('Supported sources include playstore, appstore, consumercomplaints, youtube, reddit and other. Common source-name variations are recognized.')
        a,b=st.columns(2)
        with a: download('Download blank CSV template',[],'feedback_template.csv',RAW_FIELDS)
        with b: download('Download example CSV',synthetic(),'synthetic_feedback.csv',RAW_FIELDS)
    with st.expander('Try the example dataset',expanded=not records):
        def load_example(name,blob):
            parsed,errors,n=parse_files([(name,blob)],max_bytes,max_rows)
            unique,dupes=deduplicate(parsed); store.replace(unique,dupes)
            store.set_metadata('upload_counts',{'raw':n,'valid':len(parsed)})
            store.set_metadata('raw_sources',dict(Counter(r['source'] for r in parsed)))
            store.set_metadata('upload_errors',errors); store.set_metadata('all_upload_errors',errors); st.session_state.last_upload={'accepted':len(unique),'rejected':len(errors),'duplicate':len(dupes),'raw':n}
            st.session_state.pop('analysis_summary',None); st.session_state.pop('theme_last_run',None); st.rerun()
        can_load=True
        if records:
            st.caption('Loading an example replaces your current dataset and removes its discovered themes from this session.')
            can_load=st.checkbox('Replace my current dataset with the examples',key='confirm_synthetic')
        st.markdown('**Demo dataset: 40 real public reviews** (recommended)')
        st.caption('Hand-picked from the Play Store, App Store, YouTube, Reddit and ConsumerComplaints.in collection. '
                   'Several topics come up more than once (cancellations, cleaning quality, AC upselling, pest control, '
                   'hidden charges, support), so themes have something to find. Three entries are deliberately set aside by the screens: '
                   'one Hinglish comment, one InstaHelp review and one from a service professional. Names of professionals are masked.')
        demo=DEMO_PATH.read_bytes() if DEMO_PATH.exists() else b''
        if st.button('Load demo dataset  →',type='primary',disabled=not can_load or not demo): load_example('mentor_demo.csv',demo)
        st.markdown('**Or three made-up reviews** to click through the flow quickly')
        st.write('These three reviews are **made-up examples** for learning the flow. They have not been analyzed yet.')
        table(synthetic())
        if st.button('Load example reviews',disabled=not can_load): load_example('synthetic.csv',csv_bytes(synthetic(),RAW_FIELDS))

elif page=='Analysis Workspace':
    if not records:
        hero('FIRST, ADD YOUR DATA', 'Your analysis starts with feedback.',
             'Upload customer reviews or use the practice dataset. Then return here to choose what the AI should examine.')
        st.write('')
        st.button('Go to data upload  →',type='primary',on_click=navigate,args=('Data Upload',))
    else:
        section('Choose your sample', f'You have {len(records):,} unique feedback entries ready to explore.', 'STEP 02')
        note('English-only analysis', 'Feedback is screened first. Non-English, Hinglish and mixed-language entries are held out; unclear language is held out for review. Language detection can make mistakes.')
        note('Service scope', 'InstaHelp, the quick-service housekeeping product, is held out of analysis. Feedback with unclear service scope is held for review. Other housekeeping services remain eligible.')
        note('A good place to start:', 'Analyze a small random sample first, then read the evidence before drawing conclusions.')
        st.write('')
        left,right=st.columns([1,1])
        with left:
            count=st.number_input('How many in-scope English entries would you like to analyze?',min_value=1,max_value=max(1,len(records)),
                                  value=min(len(records),session_limit,30),step=1,
                                  help='The engine checks more feedback as needed until it finds this many English entries outside InstaHelp. Previously saved in-scope English results count toward the target.')
        with right:
            legacy_ids={r['review_id'] for r in results if r.get('analysis_version')!=PROMPT_VERSION}
            selection_options=['Random sample','First N']+(['Previously analyzed entries'] if legacy_ids else [])
            selection=st.radio('How should entries be selected?',selection_options,horizontal=True,
                               help='A random sample can reduce ordering bias. Previously analyzed entries upgrades saved results to the current checks.')
        with st.expander('Model and advanced settings'):
            col1,col2=st.columns(2)
            providers=['ollama','gemini','openai','anthropic']
            p=col1.selectbox('AI provider',providers,index=providers.index(provider) if provider in providers else 0,
                             format_func=lambda name: 'Ollama (free, local)' if name=='ollama' else name.title())
            if p!=provider: st.session_state.provider=p; st.session_state.model=MODEL_DEFAULTS[p]; st.rerun()
            m=col2.text_input('Model',value=model)
            if m!=model: st.session_state.model=m; st.rerun()
            batch=st.slider('Reviews per AI request',1,10,1 if provider=='ollama' else 5,help='Local models are more reliable with one review per request. This controls batch size, not the total number analyzed.')
            seed=st.number_input('Random sample seed',value=42,step=1,disabled=selection!='Random sample',
                                 help='The same seed and dataset select the same sample again.')
            retry_uncertain=st.checkbox('Retry entries awaiting manual review',help='Re-run selected saved entries that need review, including uncertain language. Each retry uses an attempt; existing results are kept if it fails.')
            st.caption(f'Provider: {p} · Model: {m} · Prompt: {PROMPT_VERSION}')
        configured,provider_message=provider_status(provider,model,safe_secrets())
        remaining=max(0,session_limit-store.get_metadata('analysis_spent',0))
        st.caption(f'{remaining:,} of {session_limit:,} review attempts remain in this session. Failed attempts count; previously saved results do not.')
        st.caption('Finding your requested number may require screening more entries. Each new screening uses an attempt, including feedback held out for language or service scope.')
        legacy=sum(r.get('analysis_version')!=PROMPT_VERSION for r in results)
        if legacy: st.warning(f'{legacy} previous results need re-analysis for the English and InstaHelp screens. Select those entries again; saved feedback is preserved.')
        if not configured:
            st.warning(provider_message)
        else:
            if provider=='ollama': st.caption('Ollama runs this model locally without an API key or per-review API charges. The first run may take longer while the model loads.')
            else: st.caption('The selected provider receives privacy-masked review text for analysis. Masking may not remove all personal information.')
        if st.button('Analyze feedback  →',type='primary',disabled=not configured):
            if selection=='First N': chosen=records
            elif selection=='Previously analyzed entries': chosen=[r for r in records if r['review_id'] in legacy_ids]
            else: chosen=frame(records).sample(frac=1,random_state=int(seed)).to_dict('records')
            progress=st.progress(0,text='Preparing your analysis')
            def update(summary,done,total): progress.progress(done/max(total,1),text=f"In-scope English entries: {done} of {total} · {summary['examined']} checked · {summary['held_out_language']} held out for language · {summary['held_out_scope']} held out for scope")
            summary=process_english_target(store,chosen,int(count),provider,model,int(batch),session_limit,safe_secrets(),callback=update,retry_uncertain=retry_uncertain)
            progress.progress(min(1.0,summary['english_found']/max(summary['target'],1)),text=f"Found {summary['english_found']} of {summary['target']} requested English entries")
            st.session_state.analysis_summary=summary
            st.session_state.analysis_summary_context=(provider,model)
            st.rerun()
        if st.session_state.get('analysis_summary') and st.session_state.get('analysis_summary_context')==(provider,model):
            s=st.session_state.analysis_summary
            section('Latest run', 'Saved results can be reused when you resume with the same model.', 'ANALYSIS STATUS')
            a,b,c,d,e=st.columns(5)
            a.metric('English entries in sample',f"{s['english_found']} / {s['target']}")
            b.metric('Already saved in sample',s['cached_english'])
            c.metric('Failed',s['failed'])
            d.metric('Held out by language',s['held_out_language'])
            e.metric('Held out by service scope',s.get('held_out_scope',0))
            st.caption(f"Checked {s['examined']} feedback entries; {s['new_english']} English entries were newly analyzed. English entries can still be irrelevant or require evidence review.")
            st.caption('Previously analyzed feedback outside this sample remains in the workspace and can also appear in insights and themes.')
            if s['pending']:
                why={'source_exhausted':'No more entries were available in this selection.',
                     'allowance_exhausted':'The session attempt allowance ran out.',
                     'repeated_failures':'Several AI requests failed; check the processing log before trying again.'}.get(s['stop_reason'],'Analysis stopped before reaching the target.')
                st.warning(f"Found {s['english_found']} of {s['target']} requested English entries. {why}")
            if provider=='ollama':
                st.caption('Local Ollama inference has no per-review API charge.')
            else:
                try:
                    inp=float(os.environ['INPUT_PRICE_PER_MILLION']); out=float(os.environ['OUTPUT_PRICE_PER_MILLION'])
                    st.caption(f"Estimated last-run cost: ${(s['input_tokens']*inp+s['output_tokens']*out)/1_000_000:.6f} USD using the server’s configured prices.")
                except (KeyError,ValueError):
                    st.caption('An estimated cost appears when the server operator configures model prices.')
            with st.expander('Technical details and token use'):
                st.json(s)
        attempts=store.attempts()
        if attempts:
            with st.expander('View processing log and failed entries'):
                table(attempts[-200:])
                st.caption('Run the same selection again to retry failed or interrupted entries, subject to the remaining session allowance.')
        if results:
            section('Ready to explore?', 'Start with the original feedback, then bring the evidence together into themes.', 'NEXT STEP')
            a,b,c=st.columns([1,1,1])
            with a: st.button('Explore insights  →',on_click=navigate,args=('Discovery Insights',),use_container_width=True)
            with b: st.button('Read the evidence',on_click=navigate,args=('Evidence Explorer',),use_container_width=True)
            with c: download('Download analyzed feedback',results,'analyzed_feedback.csv')

elif page=='Discovery Insights':
    if not results:
        hero('NOT ANALYZED YET', 'The patterns will appear here.',
             'Once you analyze some feedback, this page will help you compare experiences, service categories and possible barriers.')
        st.write('')
        target='Analysis Workspace' if records else 'Data Upload'
        st.button('Continue to analysis  →' if records else 'Add feedback  →',type='primary',on_click=navigate,args=(target,))
    else:
        subset=render_filters(results,'insights_')
        rel=[r for r in subset if is_relevant(r)]
        if not rel:
            st.info('No relevant analyzed entries match these filters. Try changing the filters or analyze more feedback.')
        else:
            a,b,c=st.columns(3)
            a.metric('Relevant entries',f'{len(rel):,}',help='Relevant analyzed feedback matching the current filters; this can include non-customer discussion.')
            b.metric('Sources represented',len({r['source'] for r in rel}))
            c.metric('With matching quotes',sum(bool(r.get('evidence_valid')) for r in rel))
            section('What are people talking about?', 'One entry can mention more than one service or journey stage, so chart totals may exceed the number of entries.', 'THE BIG PICTURE')
            def bar(field,label):
                counts=distribution(rel,field)
                if not counts:
                    st.caption(f'No {label.lower()} identified in this selection.'); return
                fig=px.bar(x=list(counts.values()),y=list(counts),orientation='h',labels={'x':'Entries','y':''},title=label,color_discrete_sequence=['#7B6767'])
                fig.update_layout(paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',margin=dict(l=10,r=10,t=45,b=10),height=300,bargap=.45,font_color='#7B6767',title_font_color='#2B2539')
                fig.update_xaxes(gridcolor='#E4E0DA'); fig.update_yaxes(showgrid=False,autorange='reversed')
                st.plotly_chart(fig,use_container_width=True)
            a,b=st.columns(2)
            with a: bar('service_category','Services mentioned'); bar('service_experience','Service experience')
            with b: bar('journey_stage','Journey stages'); bar('source','Feedback by source')
            section('What might influence a return?', 'Drivers encourage reuse; barriers may make it harder. Neither proves a completed repeat booking.', 'BEHAVIOR')
            behavior=[{k:r.get(k,'') for k in ('review_id','source','repeat_driver','repeat_barrier','alternative_provider','evidence_quote')} for r in rel if r.get('repeat_driver') or r.get('repeat_barrier') or r.get('alternative_provider')]
            if behavior: table(behavior)
            else: st.caption('No drivers, barriers or alternatives have been identified in this selection.')
            with st.expander('Satisfactory experiences with a reported barrier'):
                st.caption('A positive service experience can coexist with a reason someone might not return. Read the supporting text before interpreting a row.')
                satisfying=[{k:r.get(k,'') for k in ('review_id','source','repeat_barrier','evidence_quote')} for r in rel if r.get('service_experience')=='satisfactory' and r.get('repeat_barrier')]
                if satisfying: table(satisfying)
                else: st.caption('No matching entries were identified.')
            with st.expander('See what the feedback does not tell us'):
                st.caption('Unknown means the feedback did not provide enough information; it is not the same as “no”.')
                table(unknown_rates(rel))
            if themes:
                selected_ids={r['review_id'] for r in rel}
                subset_themes=[{**t,'supporting_ids':[i for i in t['supporting_ids'] if i in selected_ids]} for t in themes]
                cross=source_theme_counts(subset_themes,rel)
                section('Compare themes by source', 'Each percentage uses relevant analyzed entries in that source after applying your filters.', 'SOURCE COMPARISON')
                table(cross)
                if cross:
                    df=frame(cross)
                    st.caption('Equal-source average gives each represented source the same weight, regardless of how many entries it contributed.')
                    table(df.groupby('theme',as_index=False)['percentage'].mean().rename(columns={'percentage':'equal_source_mean_percent'}).round(2))
            st.write('')
            note('How to read these numbers:', 'They describe this selected feedback sample, not the percentage of all Urban Company customers.')
            st.button('Read individual evidence  →',on_click=navigate,args=('Evidence Explorer',))

elif page=='Business Metric and Opportunities':
    STATUS={'pending':'Not reviewed yet','approved':'Approved','rejected':'Rejected'}
    def clean_name(t):
        # The theme model sometimes prefixes "Parent Theme:" or "A > B"; show only the theme itself.
        return re.sub(r'(?i)^\s*parent theme:\s*','',t['name']).split('>')[-1].strip() or t['name']
    def reviews_label(n): return f"{n} review{'s' if n!=1 else ''}"
    a,b,c,d=st.columns(4)
    a.metric('Reviews collected',f'{raw_count:,}',help='Every row you uploaded, before duplicates and invalid rows were removed.')
    b.metric('Read by the AI',f'{len(results):,}',help=f'{len(records)-len(results):,} unique reviews have not been analysed yet.')
    c.metric('About Urban Company',f'{len(relevant):,}',help='Reviews that talk about using, or thinking about using, Urban Company.')
    d.metric('Used to find themes',f'{len(eligible):,}',help='English, in-scope reviews from customers or people considering Urban Company.')
    if exclusions:
        with st.expander(f'Why {len(feedback_exclusions):,} reviews were set aside'):
            st.caption('Duplicates, invalid rows, other languages, InstaHelp and reviews the AI could not place are kept out of themes.')
            table(exclusions)
            download('Download exclusions',exclusions,'excluded_feedback.csv',EXCLUDED_FIELDS,key='opportunity_exclusions')
    if not results:
        st.info('Analyze feedback first to discover themes.')
        st.button('Go to analysis',on_click=navigate,args=('Analysis Workspace',))
    else:
        count=len(observation_index(results))
        section('Find themes',f'The AI groups {count} points from {len(eligible)} usable reviews into themes: things people keep bringing up.','STEP 04')
        configured,provider_message=provider_status(provider,model,safe_secrets())
        if not configured: st.warning(provider_message)
        if st.button('Discover themes' if not themes else 'Refresh themes',type='primary',disabled=not configured or not count):
            progress=st.progress(0,text='Grouping observations and checking evidence')
            try:
                found,usage=generate_themes(results,provider,model,secrets=safe_secrets(),callback=lambda done,total:progress.progress(done/max(total,1),text=f'Grouped {done} of {total} observations; evidence checks follow'))
                store.save_themes(f'{provider}/{model}',THEME_VERSION,{'snapshot':snapshot,'themes':found,'usage':usage})
                st.session_state.theme_last_run=len(found)
                st.rerun()
            except (ProviderError,ValidationError,ValueError) as exc: st.error(f'Theme discovery could not finish: {exc}. Previously saved themes were not replaced.')
        if stored_theme and not theme_fresh: st.warning('Analysis or model changed. Discover themes again to use the current evidence.')
        if theme_fresh and not themes: st.info('No supported themes were found. Inspect held-out evidence or analyze more entries.')
        if themes:
            idx=observation_index(results)
            ordered=sorted(themes,key=lambda t:-t['supporting_count'])
            recurring=[t for t in ordered if t['supporting_count']>=2]; single=[t for t in ordered if t['supporting_count']<2]
            def show_theme(t):
                with st.expander(f"{clean_name(t)} · {reviews_label(t['supporting_count'])} · {STATUS.get(t.get('review_status','pending'),'Not reviewed yet')}"):
                    st.write(t['description'])
                    st.caption(f"Mentioned in {t['supporting_count']} of {t['denominator']} usable reviews · From: {', '.join(t['supporting_platforms']) or 'unknown'}")
                    if t.get('merged_theme_names'): st.caption('Combined with: '+', '.join(t['merged_theme_names']))
                    if t.get('conflicting_observation_ids'): st.warning('Some points are counted both for and against this theme. Check it before approving.')
                    for label,key in [('What people said','supporting_observation_ids'),('What points the other way','contradicting_observation_ids')]:
                        evidence=[{'Source':idx[i]['row'].get('source',''),'In their words':idx[i]['observation']['quote'],'What the AI noted':idx[i]['observation']['statement'],'Link':idx[i]['row'].get('source_url','')} for i in t.get(key,[]) if i in idx]
                        if evidence:
                            st.markdown('**'+label+'**'); table(evidence,column_config={'Link':st.column_config.LinkColumn('Link',display_text='Open')})
            t1,t2,t3,t4=st.tabs([f'Recurring themes ({len(recurring)})',f'Mentioned once ({len(single)})',f'Research ideas ({len(opportunity_rows)})','Review & tidy up'])
            with t1:
                st.caption('Themes that come up in two or more different reviews. Most mentioned first.')
                if not recurring: st.info('Nothing comes up in more than one review yet. Analyse more feedback, or combine similar themes under Review & tidy up.')
                for t in recurring: show_theme(t)
            with t2:
                st.caption('Raised by a single review. Treat these as leads to watch, not patterns.')
                for t in single: show_theme(t)
            with t3:
                st.caption('Questions worth researching, drawn from recurring themes. The score compares ideas within this sample only; it is not business impact.')
                if opportunity_rows:
                    table(opportunity_rows,column_order=['opportunity','observed_problem','unique_customer_entries','priority_score','research_questions','hypothesis_status'],
                          column_config={'opportunity':'Idea','observed_problem':'What customers ran into','unique_customer_entries':st.column_config.NumberColumn('Customers'),
                                         'priority_score':st.column_config.ProgressColumn('Priority',min_value=0,max_value=100,format='%.0f'),'research_questions':'Questions to ask','hypothesis_status':'Status'})
                else: st.info('No idea yet: a theme needs support from at least two different customers, and it must be approved.')
                download('Download research ideas (all columns)',opportunity_rows,'opportunity_analysis.csv',OPPORTUNITY_FIELDS)
            with t4:
                labels={t['theme_id']:clean_name(t) for t in ordered}
                dupes={n for n,k in Counter(labels.values()).items() if k>1}
                names={tid:(n+' · '+tid[-5:] if n in dupes else n)+f" ({reviews_label(next(t for t in ordered if t['theme_id']==tid)['supporting_count'])})" for tid,n in labels.items()}
                st.markdown('#### Approve or reject a theme')
                st.caption('Only approved themes with two or more customers become research ideas.')
                chosen=st.selectbox('Theme to review',list(names),format_func=lambda x:names[x])
                decision=st.selectbox('Decision',['pending','approved','rejected'],format_func=lambda x:STATUS[x],index=['pending','approved','rejected'].index(next(t for t in themes if t['theme_id']==chosen).get('review_status','pending')),key=f"decision_{chosen}_{st.session_state.get('theme_review_generation',0)}")
                review_note=st.text_input('Review note (optional)',key='review_note_'+chosen)
                if st.button('Save theme decision'):
                    store.set_theme_review(snapshot,chosen,decision,redact(review_note)); st.rerun()
                if len(names)>1:
                    st.markdown('#### Combine two themes that mean the same thing')
                    source=st.selectbox('Move evidence from',list(names),format_func=lambda x:names[x])
                    target=st.selectbox('Into', [x for x in names if x!=source],format_func=lambda x:names[x])
                    st.caption('The combined theme goes back to "Not reviewed yet" so you can check it again.')
                    if st.button('Merge selected themes'):
                        try:
                            store.merge_theme(snapshot,source,target)
                            st.session_state.theme_review_generation=st.session_state.get('theme_review_generation',0)+1
                            st.rerun()
                        except ValueError as exc: st.error(str(exc))
                download('Download theme summary',theme_export(themes,results),'theme_summary.csv',THEME_FIELDS)
        with st.expander('How to read this page'):
            st.markdown('- **Goal:** spot experiences that might affect whether people book Urban Company again within 90 days.\n'
                        '- **Not a repeat rate.** Public reviews come from people who chose to post. They can\'t tell us how many customers came back, or why someone left.\n'
                        '- **The AI can be wrong.** Quotes are checked against the original review and a second AI pass checks their meaning. Always read the quotes.\n'
                        '- **Out of scope:** ideas about discounts, coupons, memberships, pricing or professionals\' pay are flagged for review.')
            links=stored_theme.get('usage',{}).get('theme_link_exclusions',[]) if stored_theme else []
            if links:
                st.caption(f'{len(links)} quote-to-theme links were dropped by the AI checks:')
                table(links)

elif page=='Evidence Explorer':
    if not results:
        hero('NO ANALYZED FEEDBACK YET', 'Every finding should lead back to a real comment.',
             'After analysis, this is where you can read each review and check the AI’s interpretation against its source.')
        st.write('')
        target='Analysis Workspace' if records else 'Data Upload'
        st.button('Go to analysis  →' if records else 'Add feedback  →',type='primary',on_click=navigate,args=(target,))
    else:
        note('Why review the evidence?', 'A matching quote shows the words appear in the review; it does not guarantee every AI interpretation is correct.')
        st.write('')
        selected=render_filters(results,'evidence_')
        query=st.text_input('Search reviews',placeholder='Try a service, topic or review ID').casefold()
        if query: selected=[r for r in selected if query in (r.get('review_text','')+' '+r.get('review_id','')).casefold()]
        section('Feedback to review', f'{len(selected):,} analyzed entries match your search and filters.', 'EVIDENCE LIBRARY')
        if not selected: st.info('No entries match. Try a broader search or clear some filters.')
        for r in selected[:100]:
            preview=' '.join(r.get('review_text','').split())[:90]
            with st.expander(f"{r['source'].title()}  ·  {preview}{'…' if len(r.get('review_text',''))>90 else ''}"):
                st.caption(f"Review ID: {r['review_id']} · AI confidence: {r.get('confidence','unknown')}")
                st.markdown('**Customer feedback**')
                st.write(r['review_text'])
                st.caption('Original wording is shown after privacy masking. Some personal information may still remain.')
                st.markdown('**Eligibility and respondent**')
                st.write(f"Status: {r.get('eligibility','manual_review')} — {r.get('eligibility_reason','Not assessed')}")
                st.caption(f"Language screen: {r.get('language_decision','not screened')} · {r.get('language_reason','')}")
                st.caption(f"Service scope: {r.get('service_scope_decision','not screened')} · {r.get('service_scope_reason','')}")
                st.caption(f"Extracted role: {r.get('respondent_type','unknown')} · Checked role: {r.get('reviewed_respondent_type','unknown')} · Role quote: {r.get('role_quote','')}")
                st.markdown('**Extracted observations and checks**')
                if r.get('observations'): table([{k:o.get(k,'') for k in ('statement','quote','kind','exact_quote','semantic_status','semantic_reason')} for o in r['observations']])
                else: st.caption('No observations available; older analyses require re-analysis.')
                st.markdown('**AI-selected evidence**')
                if r.get('evidence_valid'): st.info(r['evidence_quote'])
                else: st.warning(r.get('evidence_issue','No matching supporting quote was found.'))
                if r.get('source_url'): st.link_button('Open original source ↗',r['source_url'])
                st.markdown('**AI interpretation**')
                overview=[('Customer status',r.get('uc_customer_status','unknown')),
                          ('Service category',', '.join(r.get('service_category',[])) or 'Unknown'),
                          ('Service experience',r.get('service_experience','unknown')),
                          ('Repeat booking status',r.get('repeat_booking_status','unknown')),
                          ('Repeat within 90 days',r.get('repeat_within_90_days','unknown')),
                          ('Possible repeat barrier',r.get('repeat_barrier') or 'Not stated'),
                          ('Possible repeat driver',r.get('repeat_driver') or 'Not stated'),
                          ('Why the AI is confident',r.get('confidence_reason') or 'Not provided')]
                table([{'Field':k,'AI assessment':v} for k,v in overview])
                if st.checkbox('Show all extracted fields',key='details_'+r['review_id']):
                    st.json({k:v for k,v in r.items() if k not in RAW_FIELDS and not k.startswith('_')})
        if len(selected)>100: st.caption('Showing the first 100 entries. Narrow the filters or download the full selection.')
        if selected: download('Download filtered evidence',selected,'filtered_evidence.csv')

elif page=='Golden Set Evaluation':
    note('What is a Golden Set?', 'It is a small collection of reviews with reference answers, such as sentiment or repeat-booking status. Comparing those answers with the AI helps you find mistakes and uncertainty.')
    st.write('')
    section('Your reference set', 'The project Golden Set is selected by default. Only review inputs are sent to the AI; reference labels stay here for comparison.', 'QUALITY CHECK')
    default_path=ROOT / 'golden_set_labeled.csv'
    current=st.session_state.get('selected_golden_set')
    status=st.empty()
    with st.expander('Upload a different Golden Set'):
        st.caption('A valid upload replaces the selected set for this browser session only; the project file is not changed.')
        generation=st.session_state.get('golden_upload_generation',0)
        file=st.file_uploader('Choose a labeled Golden Set CSV',type=['csv'],key=f'golden_file_{generation}')
        if file:
            content=file.getvalue()
            digest=hashlib.sha256(content).hexdigest()
            if not current or current.get('digest')!=digest:
                rows,reference,upload_errors=read_golden(file.name,content,max_bytes,max_rows)
                if not rows and not upload_errors:
                    upload_errors=[{'reason':'The uploaded Golden Set does not contain any review entries.'}]
                if upload_errors:
                    st.error('The uploaded Golden Set could not be used. The current selection has not changed.')
                    table(upload_errors)
                else:
                    current={'name':file.name,'digest':digest,'rows':rows,'references':reference}
                    st.session_state.selected_golden_set=current
        if current and st.button('Use project Golden Set instead'):
            st.session_state.pop('selected_golden_set',None)
            st.session_state.golden_upload_generation=generation+1
            st.rerun()
    with st.expander('Need a template or help with the format?'):
        st.write('Use the 11 raw columns shown under Data Upload, followed by the label columns below. Semicolon-separated values are supported for service_category and journey_stage.')
        st.code(','.join(RAW_FIELDS+LABEL_FIELDS+['human_validation_status','annotation_method','human_correction','human_reviewer_notes']))
        st.caption('Verification metadata is optional. A “verified” label in the file does not by itself establish independent authorship.')
        download('Download Golden Set template',[],'golden_set_template.csv',RAW_FIELDS+LABEL_FIELDS+['human_validation_status','annotation_method','human_correction','human_reviewer_notes'])
    errors=[]
    golden_rows=[]
    refs=[]
    if current:
        golden_rows,refs=current['rows'],current['references']
        golden_name=current['name']
        status.info(f"Selected: {current['name']} (uploaded for this session). Your selection remains available when you switch pages.")
    else:
        golden_name=default_path.name
        try:
            if default_path.stat().st_size>max_bytes:
                errors=[{'reason':'The project Golden Set exceeds the configured upload size limit.'}]
            else:
                golden_rows,refs,errors=read_golden(default_path.name,default_path.read_bytes(),max_bytes,max_rows)
                if not golden_rows and not errors:
                    errors=[{'reason':'The project Golden Set does not contain any review entries.'}]
        except OSError:
            errors=[{'reason':'The project Golden Set is unavailable. Upload a Golden Set above to continue.'}]
        if not errors:
            status.info(f'Selected: {default_path.name} (project default).')
    if errors:
        status.warning('The project Golden Set could not be loaded. You can upload another set above.')
        table(errors)
    if golden_rows:
        states=Counter((r.get('human_validation_status') or 'pending').strip().lower() for r in refs)
        st.success(f'{len(refs)} reference entries are ready. Verification status recorded in the file: {dict(states)}.')
        st.caption('These labels may be AI-assisted. Check their annotation history before describing them as independently verified.')
        role=st.selectbox('How are you using this set?',['Development set','Independent holdout'],
                          help='A development set helps improve prompts. An independent holdout is kept separate until you are ready to assess the final approach.')
        st.caption(f'The evaluation uses the current selection: {provider} / {model}. Change it in Analysis Workspace if needed.')
        status_panel()
        configured,provider_message=provider_status(provider,model,safe_secrets())
        if not configured: st.warning(provider_message)
        if st.button('Compare AI with reference answers  →',type='primary',disabled=not configured):
            progress=st.progress(0,text='Evaluating raw input only')
            summary=process(store,golden_rows,provider,model,1 if provider=='ollama' else 5,session_limit,safe_secrets(),callback=lambda s,d,t:progress.progress(d/max(t,1),text=f'Evaluated {d}/{t}'))
            st.session_state.golden_run=summary
            st.rerun()
        all_predictions=results_for(store,golden_rows,provider,model)
        current_predictions=[r for r in all_predictions if r.get('analysis_version')==PROMPT_VERSION]
        predictions=[r for r in current_predictions if r.get('language_decision')=='english' and r.get('service_scope_decision')=='in_scope']
        held_out=[r for r in current_predictions if r not in predictions]
        if held_out:
            st.info(f'{len(held_out)} reference entries were held out by the language or InstaHelp scope screen and are not included in agreement.')
            table([{'review_id':r['review_id'],'language_decision':r.get('language_decision','uncertain'),'service_scope_decision':r.get('service_scope_decision','not screened'),'reason':r.get('eligibility_reason','')} for r in held_out])
        if len(all_predictions)>len(current_predictions): st.info('Previous-version results are preserved. Run the comparison again to evaluate the current English and service-scope rules.')
        if predictions:
            section('How closely did the answers match?', 'Agreement is a comparison with these reference labels, not a guarantee that either answer is correct.', 'EVALUATION RESULTS')
            st.caption(f'{len(predictions)} of {len(golden_rows)} entries in {golden_name} have predictions for the selected model. Unevaluated entries are not included in agreement.')
            details,dist,matrices=evaluate(refs,predictions)
            auto=[d for d in details if d['assessment']=='automatic']
            agreement=100*sum(x['agreement'] is True for x in auto)/len(auto) if auto else None
            store.set_metadata('last_eval',{'agreement':agreement,'count':len(predictions),'role':role,'provider':provider,'model':model,'prompt':PROMPT_VERSION,'language_policy':LANGUAGE_VERSION,'scope_policy':SCOPE_VERSION,'golden_set':golden_name,'timestamp':datetime.now(timezone.utc).isoformat()})
            a,b,c=st.columns(3)
            a.metric('Reviews compared',len(predictions),help='Reviews for which a model result is available.')
            b.metric('Fields that match',f'{agreement:.1f}%' if agreement is not None else '—',help='Percentage of automatically comparable fields that match the reference labels.')
            c.metric('Quotes found in review',f"{sum(bool(r.get('evidence_valid')) for r in predictions)}/{len(predictions)}",help='Exact matching checks the quote appears in the review, but does not prove the interpretation is correct.')
            st.caption('Example: 55.6% means about 56 of every 100 automatically compared fields matched. It does not mean 55.6% of entire reviews were correct. Free-text answers need human review.')
            by_field=[]
            for field in sorted(CATEGORICAL_FIELDS|MULTI_FIELDS):
                rows=[d for d in auto if d['field']==field]
                if rows:
                    count=sum(r['agreement'] is True for r in rows)
                    by_field.append({'field':field,'correct':count,'incorrect':len(rows)-count,'Total Entries':len(rows),'agreement_percent':round(100*count/len(rows),1),'reference_distribution':json.dumps(dist[field],ensure_ascii=False)})
                    if set(dist[field]).issubset({'unknown','','not stated'}): st.warning(f"All reference values for {field} are unknown; agreement does not measure the ability to identify positive or negative cases.")
            quote_checks=evaluate_observation_quotes(refs,predictions)
            with st.expander('Evidence extraction compared with reference quotes'):
                st.caption('Exact reference-quote overlap is not semantic accuracy: a different quote can also be valid. This Golden Set does not label respondent roles or each observation, so role accuracy and semantic accuracy need additional human labels.')
                table(quote_checks)
            st.markdown('**Agreement by field**')
            table(by_field)
            field=st.selectbox('Compare reference and AI counts for a field',sorted(CATEGORICAL_FIELDS))
            pairs=[{'reference':a,'prediction':b,'count':n} for (a,b),n in matrices[field].items()]
            if pairs: table(pairs)
            unknown=[]
            for fld in sorted(CATEGORICAL_FIELDS):
                cells=[d for d in auto if d['field']==fld]
                ref_unknown=sum(str(d['reference']).strip().lower() in ('unknown','') for d in cells)
                pred_unknown=sum(str(d['prediction']).strip().lower() in ('unknown','') for d in cells)
                matched=sum(str(d['reference']).strip().lower() in ('unknown','') and str(d['prediction']).strip().lower() in ('unknown','') for d in cells)
                unknown.append({'field':fld,'reference_unknown':ref_unknown,'predicted_unknown':pred_unknown,'both_unknown':matched,'reference_unknown_recall':round(100*matched/ref_unknown,1) if ref_unknown else None})
            with st.expander('Unknown classification performance'):
                table(unknown)
            st.markdown('#### Answers that differ or are uncertain')
            table([d for d in auto if not d['agreement'] or str(d['prediction']).lower()=='unknown'])
            selected_review=st.selectbox('Compare human reference and AI prediction', [r['review_id'] for r in predictions])
            table([d for d in details if d['review_id']==selected_review])
            st.markdown('#### Quotes and interpretations to check')
            table([{k:r.get(k,'') for k in ('review_id','evidence_quote','evidence_valid','evidence_issue','confidence','repeat_within_90_days')} for r in predictions if not r.get('evidence_valid') or r.get('evidence_issue')])
            st.caption(f'Model {provider}/{model}; prompt {PROMPT_VERSION}; timestamp {store.get_metadata("last_eval")["timestamp"]}; role: {role}. Quote substring validation is necessary but does not prove a claim is supported.')
            download('Download Golden Set predictions',predictions,'golden_set_predictions.csv')
            download('Download validation results',details,'validation_results.csv')
            st.markdown('#### Record a human review')
            st.caption('If an answer needs correction, record the revised label and why. You can edit and download the log later.')
            with st.form('correction_form',clear_on_submit=True):
                rid=st.selectbox('Review ID',[r['review_id'] for r in predictions])
                fld=st.selectbox('Field',LABEL_FIELDS)
                old=st.text_input('AI prediction')
                correction=st.text_input('Human assessment / corrected label')
                reason=st.text_area('Reason')
                if st.form_submit_button('Save human correction'):
                    if correction and reason:
                        store.save_correction(rid,fld,redact(old),redact(correction),redact(reason)); st.success('Correction saved.')
                    else: st.error('Enter a correction and reason.')
        corrections=store.corrections()
        if corrections:
            edited=st.data_editor(frame(corrections).drop(columns=['created']),num_rows='dynamic',use_container_width=True,key='correction_editor')
            if st.button('Save edits to correction log'):
                entries=edited.fillna('').to_dict('records')
                if any(not all(str(r.get(k,'')).strip() for k in ('review_id','field','correction','reason')) for r in entries):
                    st.error('Every correction needs a review ID, field, corrected label and reason.')
                else:
                    store.replace_corrections(entries); st.success('Correction log updated.'); st.rerun()
            download('Download human correction log',corrections,'human_correction_log.csv')

elif page=='AI Evidence Log':
    hero('YOUR RESEARCH RECORD', 'Show how you reached your findings.',
         'Keep a readable record of your data, AI analysis, evidence and limitations to share with your team or mentor.')
    summary=None
    if last_eval:
        summary=f"{last_eval['role']} ({last_eval.get('golden_set','Golden Set')}): {last_eval['count']} evaluated; categorical/set agreement {last_eval['agreement']:.1f}%" if last_eval['agreement'] is not None else 'Evaluation recorded; agreement unavailable.'
    report=evidence_log(records,excluded,results,themes,store.attempts(),store.corrections(),provider,model,summary)
    section('Take your research with you', 'The log reflects this session and clearly marks sections without results.', 'EXPORT')
    a,b,c=st.columns(3)
    a.download_button('Download readable HTML',as_html(report),'ai_evidence_log.html','text/html',use_container_width=True)
    b.download_button('Download Markdown',report,'ai_evidence_log.md','text/markdown',use_container_width=True)
    with c:
        download('Download summary CSV',[{'uploaded':raw_count,'valid':valid_count,'unique':len(records),'analyzed':len(results),'relevant':len(relevant),'retention_evidence':sum(retention_evidence(r) for r in relevant),'themes':len(themes),'provider':provider,'model':model,'prompt_version':PROMPT_VERSION}],'analysis_summary.csv')
    st.write('')
    with st.expander('Preview the evidence log',expanded=True): st.markdown(report)
    st.caption('Review the report for sensitive details and verify AI interpretations before sharing.')

elif page=='How It Works':
    hero('YOUR GUIDE', 'From feedback to a better question.',
         'Use this workspace to find signals in public comments, trace them to their source and decide what to investigate next.')
    section('Follow the research journey', 'You do not need to be an AI expert. Start small and check the evidence as you go.', 'A SIMPLE WORKFLOW')
    a,b=st.columns(2)
    with a:
        step('01','Add feedback','Upload CSV files or load the clearly marked practice examples. Check rejected and duplicate entries.')
        st.write('')
        step('03','Read the original comments','Use Evidence Explorer to see what people said and whether the AI’s quote matches the review.')
    with b:
        step('02','Analyze a small sample','Choose a sample and an AI model. The AI identifies customer experiences, possible needs and barriers.')
        st.write('')
        step('04','Discover and validate','Group the evidence into themes, compare opportunities and check the AI against a Golden Set.')
    st.write('')
    st.button('Start with your data  →',type='primary',on_click=navigate,args=('Data Upload',))
    section('A few helpful definitions', 'These terms appear throughout the workspace.', 'QUICK REFERENCE')
    with st.expander('What is a theme?'):
        st.write('A theme is a possible recurring pattern in the analyzed feedback. For example, several people may describe relying on a local provider. The AI’s grouping still needs human review.')
    with st.expander('What is repeat-related evidence?'):
        st.write('An entry with a matching quote and an identified later need, repeat behavior, driver or barrier. It is not automatically a completed repeat booking.')
    with st.expander('What is Golden Set agreement?'):
        st.write('The percentage of automatically compared fields where the AI’s answer matches a reference answer. It is not the percentage of entire reviews that are correct.')
    with st.expander('Can this tell us the actual 90-day repeat rate?'):
        st.write('No. Public reviews do not provide the customer-level booking histories needed to calculate that rate. Findings here are research hypotheses, not population estimates.')
    with st.expander('What happens to uploaded feedback?'):
        st.write('Feedback is stored in a separate database for your browser session. Common contact details are masked, but masking is incomplete; do not upload confidential or sensitive personal data. The session can be deleted from the sidebar.')
    st.write('')
    note('Before sharing findings:', 'Check the original comments, disclose sampling limitations, and validate important hypotheses with interviews, surveys or appropriate transaction data.')

store.close()
