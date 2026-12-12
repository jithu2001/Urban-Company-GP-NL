"""Urban Company — AI Discovery Engine. Run: streamlit run app.py."""
import html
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
from pydantic import ValidationError

from engine.config import (ROOT, RAW_FIELDS, LABEL_FIELDS, CATEGORICAL_FIELDS, MULTI_FIELDS,
                           SCHEMA_DESCRIPTIONS, PROMPT_VERSION, THEME_VERSION, STAGES, integer_env)
from engine.ingestion import parse_files, deduplicate, csv_bytes, redact
from engine.storage import Store
from engine.analysis import process, results_for, is_relevant, retention_evidence
from engine.discovery import generate_themes, score_themes, source_theme_counts, snapshot_hash, WEIGHTS
from engine.evaluation import read_golden, evaluate
from engine.metrics import distribution, unknown_rates
from engine.report import evidence_log, as_html
from providers.client import ProviderError, get_key
from ui.components import apply_theme, brand, page_heading, section, hero, step, note, sidebar_status

st.set_page_config(page_title='Urban Company — AI Discovery Engine', page_icon='🔎', layout='wide')
apply_theme()
if 'owner' not in st.session_state: st.session_state.owner=uuid.uuid4().hex
if 'provider' not in st.session_state: st.session_state.provider=os.getenv('DEFAULT_PROVIDER','gemini')
if 'model' not in st.session_state: st.session_state.model=os.getenv('DEFAULT_MODEL','gemini-2.5-flash')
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
stored_theme=store.latest_themes()
theme_fresh=bool(stored_theme and stored_theme.get('snapshot')==snapshot_hash(results,provider,model))
themes=score_themes(stored_theme.get('themes',[]),results) if theme_fresh else []
max_rows=integer_env('MAX_UPLOAD_ROWS',10000)
max_bytes=integer_env('MAX_UPLOAD_MB',10)*1024*1024
session_limit=integer_env('SESSION_ANALYSIS_LIMIT',50)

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

def synthetic():
    return [dict(zip(RAW_FIELDS,x)) for x in [
        ('synthetic-001','playstore','https://example.com/review/1','2025-01-04','','5','Synthetic example','The cleaner arrived on time. I booked the service again last month.','','','example_synthetic'),
        ('synthetic-002','reddit','https://example.com/review/2','2025-02-10','','','','I usually ask my neighbour for a local plumber.','Synthetic household discussion','synthetic example','example_synthetic'),
        ('synthetic-003','appstore','https://example.com/review/3','2025-03-08','','2','Synthetic example','The app made it hard to decide which service to choose.','','','example_synthetic')]]

def status_panel():
    counts=Counter(x['status'] for x in store.attempts())
    st.caption(f"Session allowance: {max(0,session_limit-store.get_metadata('analysis_spent',0))} / {session_limit} review attempts remaining. Failed attempts count; cached results do not. Provider request limit is server-wide.")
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
    'Business Metric and Opportunities':('04 · PRIORITIZE','From patterns to opportunities','Connect customer evidence to the journey toward a repeat booking.'),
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
        c.metric('Reviews analyzed',f'{len(results):,}',help='Entries processed by the currently selected provider and model.')
        d.metric('Relevant feedback',f'{len(relevant):,}',help='Analyzed entries identified as relevant; this includes some non-customer discussions.')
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
                fig=px.bar(x=list(processed),y=list(processed.values()),labels={'x':'Source','y':'Unique entries'},color_discrete_sequence=['#6478c9'])
                fig.update_layout(paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',margin=dict(l=5,r=10,t=15,b=0),height=270,font_color='#6e7b8f')
                fig.update_yaxes(gridcolor='#edf0f5'); fig.update_xaxes(showgrid=False)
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
            table([{'Opportunity':t['name'],'Supporting entries':t['supporting_count'],'Relevant analyzed entries':t['denominator'],'Evidence in sample':f"{t['evidence_percent']}%",'Priority':f"{t['priority_score']}/100",'Out of scope':'Yes' if t['out_of_scope'] else 'No'} for t in themes[:5]])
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
                table(excluded[:100]); download('Download excluded feedback',excluded,'excluded_feedback.csv')
    section('Need a little help getting started?', 'Use a template, check the required columns or explore a small practice dataset.', 'HELP & EXAMPLES')
    with st.expander('See the CSV format and download a template'):
        st.write('Every row needs **review_id**, **source** and **review_text**. Other columns are optional.')
        schema_guide()
        st.caption('Supported sources include playstore, appstore, consumercomplaints, youtube, reddit and other. Common source-name variations are recognized.')
        a,b=st.columns(2)
        with a: download('Download blank CSV template',[],'feedback_template.csv',RAW_FIELDS)
        with b: download('Download example CSV',synthetic(),'synthetic_feedback.csv',RAW_FIELDS)
    with st.expander('Try the example dataset'):
        st.write('These three reviews are **made-up examples** for learning the flow. They have not been analyzed yet.')
        table(synthetic())
        can_load=True
        if records:
            st.caption('Loading examples replaces your current dataset and removes its discovered themes from this session.')
            can_load=st.checkbox('Replace my current dataset with the examples',key='confirm_synthetic')
        if st.button('Load example reviews',disabled=not can_load):
            blob=csv_bytes(synthetic(),RAW_FIELDS)
            parsed,errors,n=parse_files([('synthetic.csv',blob)],max_bytes,max_rows)
            unique,dupes=deduplicate(parsed); store.replace(unique,dupes)
            store.set_metadata('upload_counts',{'raw':n,'valid':len(parsed)})
            store.set_metadata('raw_sources',dict(Counter(r['source'] for r in parsed)))
            store.set_metadata('upload_errors',errors); st.session_state.last_upload={'accepted':len(unique),'rejected':len(errors),'duplicate':len(dupes),'raw':n}
            st.session_state.pop('analysis_summary',None); st.session_state.pop('theme_last_run',None); st.rerun()

elif page=='Analysis Workspace':
    if not records:
        hero('FIRST, ADD YOUR DATA', 'Your analysis starts with feedback.',
             'Upload customer reviews or use the practice dataset. Then return here to choose what the AI should examine.')
        st.write('')
        st.button('Go to data upload  →',type='primary',on_click=navigate,args=('Data Upload',))
    else:
        section('Choose your sample', f'You have {len(records):,} unique feedback entries ready to explore.', 'STEP 02')
        note('A good place to start:', 'Analyze a small random sample first, then read the evidence before drawing conclusions.')
        st.write('')
        left,right=st.columns([1,1])
        with left:
            count=st.number_input('How many entries should we consider?',min_value=1,max_value=max(1,len(records)),
                                  value=min(len(records),session_limit,30),step=1,
                                  help='The actual number processed depends on cached results and your remaining session allowance.')
        with right:
            selection=st.radio('How should entries be selected?',['Random sample','First N'],horizontal=True,
                               help='A random sample can reduce ordering bias. First N follows the order of the uploaded dataset.')
        with st.expander('Model and advanced settings'):
            col1,col2=st.columns(2)
            p=col1.selectbox('AI provider',['gemini','openai','anthropic'],index=['gemini','openai','anthropic'].index(provider) if provider in ['gemini','openai','anthropic'] else 0)
            defaults={'gemini':'gemini-2.5-flash','openai':'gpt-4o-mini','anthropic':'claude-3-5-haiku-latest'}
            if p!=provider: st.session_state.provider=p; st.session_state.model=defaults[p]; st.rerun()
            m=col2.text_input('Model',value=model)
            if m!=model: st.session_state.model=m; st.rerun()
            batch=st.slider('Reviews per AI request',1,10,5,help='This controls batch size, not the total number of reviews analyzed.')
            seed=st.number_input('Random sample seed',value=42,step=1,disabled=selection!='Random sample',
                                 help='The same seed and dataset select the same sample again.')
            st.caption(f'Provider: {p} · Model: {m} · Prompt: {PROMPT_VERSION}')
        configured=bool(get_key(provider,safe_secrets()))
        remaining=max(0,session_limit-store.get_metadata('analysis_spent',0))
        st.caption(f'{remaining:,} of {session_limit:,} review attempts remain in this session. Failed attempts count; previously saved results do not.')
        if not configured:
            st.warning(f'The server has no {provider.title()} key configured. Ask the workspace operator to configure it before starting analysis.')
        else:
            st.caption('The selected provider receives privacy-masked review text for analysis. Masking may not remove all personal information.')
        if st.button('Analyze feedback  →',type='primary',disabled=not configured):
            chosen=records[:int(count)] if selection=='First N' else frame(records).sample(n=min(int(count),len(records)),random_state=int(seed)).to_dict('records')
            progress=st.progress(0,text='Preparing your analysis')
            def update(summary,done,total): progress.progress(done/max(total,1),text=f"Reviewed {done} of {total} entries · {summary['success']} saved · {summary['failed']} failed")
            summary=process(store,chosen,provider,model,int(batch),session_limit,safe_secrets(),callback=update)
            progress.progress(1.0,text='Analysis run finished')
            st.session_state.analysis_summary=summary
            st.session_state.analysis_summary_context=(provider,model)
            st.rerun()
        if st.session_state.get('analysis_summary') and st.session_state.get('analysis_summary_context')==(provider,model):
            s=st.session_state.analysis_summary
            section('Latest run', 'Saved results can be reused when you resume with the same model.', 'ANALYSIS STATUS')
            a,b,c=st.columns(3)
            a.metric('Newly analyzed',s['success'])
            b.metric('Already saved',s['cached'])
            c.metric('Failed',s['failed'])
            if s['pending']: st.warning(f"{s['pending']} selected entries still have no saved result. Check the log or remaining allowance before trying again.")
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
                fig=px.bar(x=list(counts.values()),y=list(counts),orientation='h',labels={'x':'Entries','y':''},title=label,color_discrete_sequence=['#7a89d1'])
                fig.update_layout(paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',margin=dict(l=10,r=10,t=45,b=10),height=300,font_color='#6e7b8f',title_font_color='#253248')
                fig.update_xaxes(gridcolor='#edf0f5'); fig.update_yaxes(showgrid=False,autorange='reversed')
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
    with st.expander('What are we trying to improve?',expanded=False):
        st.markdown('**The goal:** increase the share of eligible customers who complete a qualifying second booking within 90 days of an eligible first booking.')
        st.latex(r'\text{90-day repeat rate} = \frac{\text{eligible customers with a qualifying repeat within 90 days}}{\text{eligible anchor customers}}')
        st.write('The anchor is the first completed eligible core-category booking in the selected month. InstaHelp is excluded as an anchor; redos, warranty claims and refunded bookings are excluded as subsequent bookings.')
        st.info('Public reviews cannot calculate the actual rate. Customer-level transaction and cohort data are required.')
        st.caption('An initial journey: Need arises → Recognizes need → Decides to act → Considers Urban Company → Selects Urban Company → Completes a qualifying booking.')
    if not relevant:
        hero('YOUR NEXT STEP', 'Start with the customer evidence.',
             'Analyze some feedback first. Then this page can group the evidence into themes and help you compare opportunities.')
        st.write('')
        target='Analysis Workspace' if records else 'Data Upload'
        st.button('Go to analysis  →' if records else 'Add feedback  →',type='primary',on_click=navigate,args=(target,))
    else:
        quoted=sum(bool(r.get('evidence_valid')) for r in relevant)
        section('Discover themes in your feedback', f'{quoted:,} of {len(relevant):,} relevant entries have a matching quote available for theme discovery.', 'STEP 04')
        note('What happens next?', 'The AI groups related observations into possible themes. You can open each theme to inspect its evidence and decide what needs further research.')
        st.write('')
        configured=bool(get_key(provider,safe_secrets()))
        if not configured: st.warning('A server-side key for the selected AI provider is needed to discover themes.')
        if not quoted: st.warning('There are no relevant entries with a matching quote to use for theme discovery yet.')
        if st.button('Discover themes  →' if not themes else 'Refresh themes',type='primary',disabled=not configured or not quoted):
            progress=st.progress(0,text='Looking for patterns in the evidence')
            try:
                found,usage=generate_themes(results,provider,model,secrets=safe_secrets(),callback=lambda done,total:progress.progress(done/max(total,1),text=f'Reviewed evidence from {done} of {total} entries'))
                store.save_themes(f'{provider}/{model}',THEME_VERSION,{'snapshot':snapshot_hash(results,provider,model),'themes':found,'usage':usage})
                st.session_state.theme_last_run=len(found)
                st.rerun()
            except (ProviderError,ValidationError,ValueError) as exc: st.error(f'Theme discovery could not finish: {exc}. Previously saved themes were not replaced.')
        if stored_theme and not theme_fresh: st.warning('Your feedback analysis or model has changed. Refresh themes to use the current results.')
        if st.session_state.get('theme_last_run') == 0 and stored_theme and theme_fresh and not themes: st.info('No supported themes were returned for this sample. Try reviewing or expanding the analyzed evidence.')
        if themes:
            section('Explore your opportunities', 'Open a theme to see the evidence, assumptions and suggested research questions.', 'THEMES & PRIORITY')
            with st.expander('How is the priority score calculated?'):
                st.write('The score combines evidence frequency (25%), specificity (20%), source diversity (15%), potential user impact (15%), customer-side addressability (15%) and relevance to the journey (10%). You can adjust the weights below.')
                st.caption('Impact and addressability are hypotheses. An unknown value scores zero because information is missing; it does not prove there is no impact. Weights are normalized to 100%.')
                w1,w2=st.columns(2)
                weights={}
                for i,(k,v) in enumerate(WEIGHTS.items()):
                    col=w1 if i%2==0 else w2
                    weights[k]=col.number_input(k.replace('_',' ').title(),0,100,int(v*100),key='weight_'+k)
            if sum(weights.values())==0: st.warning('Choose at least one weight above zero. Default weights are being used.'); weights=WEIGHTS
            ranked=score_themes(stored_theme['themes'],results,weights)
            for t in ranked:
                with st.expander(f"{t['name']}  ·  {t['priority_score']}/100" + ('  ·  Out of scope' if t['out_of_scope'] else '')):
                    st.write(t['description'])
                    a,b,c=st.columns(3)
                    a.metric('Supporting entries',t['supporting_count'],help='Distinct relevant entries with a matching quote linked to this theme.')
                    b.metric('Share of relevant sample',f"{t['evidence_percent']}%",help=f"Out of {t['denominator']} relevant analyzed entries, not all customers.")
                    c.metric('Sources',len(t['supporting_platforms']))
                    st.write('**Possible root cause:**',t['root_cause_hypothesis'] or 'Not stated')
                    st.write('**Customer segment:**',t['segment'] or 'Not stated',' · **Journey stage:**',t['metric_stage'])
                    st.write('**Potential user impact:**',t['potential_user_impact'],' · **Potential business impact:**',t['potential_business_impact'],' · **Customer-side addressability:**',t['customer_side_addressable'])
                    st.write('**Questions to explore:**', '; '.join(t['research_questions']) or 'Not specified')
                    st.write('**Score breakdown**')
                    table([{'Factor':k.replace('_',' ').title(),'Value (0–1)':round(v,2)} for k,v in t['score_dimensions'].items()])
                    for label,ids in [('Supporting',t['supporting_ids']),('Contradicting',t['contradicting_ids'])]:
                        st.markdown(f'**{label} evidence**')
                        evidence=[r for r in results if r['review_id'] in ids]
                        if evidence: table([{k:r.get(k,'') for k in ('review_id','source','source_url','evidence_quote','confidence')} for r in evidence])
                        else: st.caption('None identified. This does not prove that no other evidence exists.')
            a,b=st.columns(2)
            with a: download('Download opportunity analysis',ranked,'opportunity_analysis.csv')
            with b: download('Download theme summary',ranked,'theme_summary.csv')
            st.write('')
            note('Evidence, not a population estimate.', 'Theme percentages describe the relevant analyzed sample. Review original feedback and validate promising ideas with further research.')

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
        configured=bool(get_key(provider,safe_secrets()))
        if not configured: st.warning('The selected provider needs a server-side key before the AI can evaluate new entries.')
        if st.button('Compare AI with reference answers  →',type='primary',disabled=not configured):
            progress=st.progress(0,text='Evaluating raw input only')
            summary=process(store,golden_rows,provider,model,5,session_limit,safe_secrets(),callback=lambda s,d,t:progress.progress(d/max(t,1),text=f'Evaluated {d}/{t}'))
            st.session_state.golden_run=summary
            st.rerun()
        predictions=results_for(store,golden_rows,provider,model)
        if predictions:
            section('How closely did the answers match?', 'Agreement is a comparison with these reference labels, not a guarantee that either answer is correct.', 'EVALUATION RESULTS')
            st.caption(f'{len(predictions)} of {len(golden_rows)} entries in {golden_name} have predictions for the selected model. Unevaluated entries are not included in agreement.')
            details,dist,matrices=evaluate(refs,predictions)
            auto=[d for d in details if d['assessment']=='automatic']
            agreement=100*sum(x['agreement'] is True for x in auto)/len(auto) if auto else None
            store.set_metadata('last_eval',{'agreement':agreement,'count':len(predictions),'role':role,'provider':provider,'model':model,'prompt':PROMPT_VERSION,'golden_set':golden_name,'timestamp':datetime.now(timezone.utc).isoformat()})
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
                    by_field.append({'field':field,'correct':count,'incorrect':len(rows)-count,'denominator':len(rows),'agreement_percent':round(100*count/len(rows),1),'reference_distribution':json.dumps(dist[field],ensure_ascii=False)})
                    if set(dist[field]).issubset({'unknown','','not stated'}): st.warning(f"All reference values for {field} are unknown; agreement does not measure the ability to identify positive or negative cases.")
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
