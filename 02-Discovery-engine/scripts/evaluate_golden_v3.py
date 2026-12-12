"""Run the existing local model on the development set in an isolated store."""
import json
from pathlib import Path
import sys
from datetime import datetime,timezone
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine.config import ROOT,PROMPT_VERSION
from engine.analysis import process,results_for
from engine.evaluation import read_golden,evaluate,evaluate_observation_quotes,classification_metrics,evidence_validity
from engine.ingestion import csv_bytes
from engine.storage import Store

rows,refs,errors=read_golden('golden_set_labeled.csv',(ROOT/'golden_set_labeled.csv').read_bytes())
if errors: raise RuntimeError(errors)
folder=ROOT/'outputs'/('golden_v3_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f'))
folder.mkdir(parents=True,exist_ok=False)
with TemporaryDirectory(prefix='temporary_store_',dir=folder) as temp:
    store=Store('a'*32,root=temp)
    summary=process(store,rows,'ollama','llama3.1:8b',1,len(rows),callback=lambda s,d,t:print(f'{d}/{t}: {s["success"]} processed, {s["failed"]} failed',flush=True))
    screened=results_for(store,rows,'ollama','llama3.1:8b')
    predictions=[r for r in screened if r.get('language_decision')=='english' and r.get('service_scope_decision')=='in_scope']
    details,_,_=evaluate(refs,predictions)
    quotes=evaluate_observation_quotes(refs,predictions)
    metrics=classification_metrics(refs,predictions)
    for name,data in [('validation_results.csv',details),('classification_metrics.csv',metrics),('quote_checks.csv',quotes),('predictions.csv',predictions)]:
        (folder/name).write_bytes(csv_bytes(data))
    auto=[d for d in details if d['assessment']=='automatic']
    report={'provider':'ollama','model':'llama3.1:8b','prompt_version':PROMPT_VERSION,'set_role':'development',
            'run':summary,'reference_entries':len(refs),'reviews_compared':len(predictions),'held_out':len(screened)-len(predictions),
            'automatic_fields_matched':sum(d['agreement'] is True for d in auto),'automatic_fields_compared':len(auto),
            'evidence_validity':evidence_validity(predictions),
            'reference_quote_exact_matches':sum(x['reference_quote_found_in_observations'] for x in quotes),
            'reference_quote_comparisons':sum(bool(x['reference_quote']) for x in quotes),
            'limitations':'Development set; no respondent intent, booking qualification, or observation-level semantic reference labels. All repeat-within-90-day references are unknown.'}
    (folder/'summary.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    store.close()
    print('OUTPUT_FOLDER',folder,flush=True)
    print(json.dumps(report),flush=True)
