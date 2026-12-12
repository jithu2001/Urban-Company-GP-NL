"""Reuse equivalent screened predictions and rerun only missing reference entries.

The earlier run is accepted only if it used the immediately preceding policy,
all raw inputs match, and the sole new scope guard matches no Golden Set input.
This avoids rerunning the local model on unaffected entries.
"""
import csv
import json
from pathlib import Path
import sys
from datetime import datetime,timezone
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine.config import ROOT,RAW_FIELDS,PROMPT_VERSION,ANALYSIS_POLICY_VERSION
from engine.analysis import process,results_for,cache_key
from engine.evaluation import read_golden,evaluate,evaluate_observation_quotes,classification_metrics,evidence_validity,norm
from engine.ingestion import csv_bytes
from engine.scope import suspected_instahelp
from engine.storage import Store

if len(sys.argv)!=2: raise SystemExit('Usage: python scripts/resume_golden_v3.py <previous-evaluation-directory>')
old=Path(sys.argv[1]).resolve()
metadata=json.loads((old/'summary.json').read_text())
if (metadata.get('provider'),metadata.get('model'),metadata.get('prompt_version'),metadata.get('analysis_policy')) != ('ollama','llama3.1:8b',PROMPT_VERSION,'research_checks_v3_1'):
    raise RuntimeError('Previous evaluation did not use the expected model and preceding policy.')
rows,refs,errors=read_golden('golden_set_labeled.csv',(ROOT/'golden_set_labeled.csv').read_bytes())
if errors: raise RuntimeError(errors)
if any(suspected_instahelp(r) for r in rows): raise RuntimeError('The new scope guard matches reference entries; run the full evaluation instead.')
with (old/'predictions.csv').open(encoding='utf-8-sig',newline='') as file:
    prior=list(csv.DictReader(file))
if len(prior)!=metadata['reviews_compared'] or len({r['review_id'] for r in prior})!=len(prior): raise RuntimeError('Previous predictions do not reconcile.')
lookup={r['review_id']:r for r in rows}
folder=ROOT/'outputs'/('golden_final_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f'))
folder.mkdir(parents=True,exist_ok=False)
with TemporaryDirectory(prefix='temporary_store_',dir=folder) as tmp:
    store=Store('a'*32,root=tmp)
    migrated=[]
    for item in prior:
        source=lookup.get(item['review_id'])
        if not source: raise RuntimeError('An earlier prediction is absent from the reference set.')
        # csv_bytes protects spreadsheet formulas; accept only an exact raw
        # match or that known reversible CSV prefix for input columns.
        if any(item.get(k,'') not in (str(source.get(k,'') or ''),"'"+str(source.get(k,'') or '')) for k in RAW_FIELDS):
            raise RuntimeError('Reference input changed since the earlier run.')
        result={k:v for k,v in item.items() if k not in RAW_FIELDS and k!='analysis_version'}
        # Do not silently re-import spreadsheet-escaped model outputs.
        if any(isinstance(v,str) and v.startswith(("'=","'+","'-","'@")) for v in result.values()):
            continue
        for name in ('relevance_groups','service_category','suggested_service_category','journey_stage'):
            result[name]=[v.strip() for v in result.get(name,'').split(';') if v.strip()]
        result['observations']=json.loads(result['observations']) if result.get('observations','').startswith('[') else []
        result['evidence_valid']=str(result.get('evidence_valid','')).lower()=='true'
        if result.get('language_decision')!='english' or result.get('service_scope_decision')!='in_scope':
            raise RuntimeError('Previous prediction did not pass the language and service-scope screens.')
        store.put_cache(cache_key(source,'ollama','llama3.1:8b'),result,{})
        migrated.append(source['review_id'])
    summary=process(store,rows,'ollama','llama3.1:8b',1,len(rows),callback=lambda s,d,t:print(f'Newly screened {d}/{t}: {s["success"]} processed, {s["failed"]} failed',flush=True))
    screened=results_for(store,rows,'ollama','llama3.1:8b')
    predictions=[r for r in screened if r.get('language_decision')=='english' and r.get('service_scope_decision')=='in_scope']
    held_out=[r for r in screened if r not in predictions]
    details,_,_=evaluate(refs,predictions)
    metrics=classification_metrics(refs,predictions)
    quotes=evaluate_observation_quotes(refs,predictions)
    by_id={p['review_id']:p for p in predictions}
    examples=[{**d,'review_text':by_id[d['review_id']].get('review_text',''),'evidence_quote':by_id[d['review_id']].get('evidence_quote','')}
              for d in details if d['assessment']=='automatic' and d['agreement'] is False and norm(d['reference']) not in ('','unknown','not stated','n/a')]
    for name,data in [('validation_results.csv',details),('classification_metrics.csv',metrics),('error_examples.csv',examples),('quote_checks.csv',quotes),('predictions.csv',predictions),('held_out.csv',held_out)]:
        (folder/name).write_bytes(csv_bytes(data))
    auto=[d for d in details if d['assessment']=='automatic']
    report={'provider':'ollama','model':'llama3.1:8b','prompt_version':PROMPT_VERSION,'analysis_policy':ANALYSIS_POLICY_VERSION,'set_role':'development',
            'reused_prediction_count':len(migrated),'reused_from_policy':metadata['analysis_policy'],
            'reuse_basis':'The only new helper/chore guard matched none of the 20 reference inputs; raw inputs were checked against the earlier run.',
            'run':summary,'reference_entries':len(refs),'reviews_compared':len(predictions),'held_out':len(held_out),
            'automatic_fields_matched':sum(d['agreement'] is True for d in auto),'automatic_fields_compared':len(auto),
            'evidence_validity':evidence_validity(predictions),'reference_quote_exact_matches':sum(x['reference_quote_found_in_observations'] for x in quotes),
            'reference_quote_comparisons':sum(bool(x['reference_quote']) for x in quotes),
            'limitations':'Development set; no respondent intent, booking qualification, or observation-level semantic reference labels. All repeat-within-90-day references are unknown.'}
    (folder/'summary.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    store.close()
    print('OUTPUT_FOLDER',folder,flush=True)
    print(json.dumps(report),flush=True)
