"""Evaluate the local model against the project development set without touching sessions."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine.config import ROOT
from engine.analysis import process,results_for
from engine.evaluation import read_golden,evaluate,evaluate_observation_quotes
from engine.ingestion import csv_bytes
from engine.storage import Store

rows,refs,errors=read_golden('golden_set_labeled.csv',(ROOT/'golden_set_labeled.csv').read_bytes())
if errors: raise RuntimeError(errors)
with TemporaryDirectory(prefix='golden-eval-',dir=ROOT/'outputs') as temp:
    store=Store('a'*32,root=temp)
    summary=process(store,rows,'ollama','llama3.1:8b',1,len(rows),callback=lambda s,d,t:print(f'{d}/{t}: {s["success"]} succeeded, {s["failed"]} failed',flush=True))
    screened=results_for(store,rows,'ollama','llama3.1:8b')
    predictions=[r for r in screened if r.get('language_decision')=='english' and r.get('service_scope_decision')=='in_scope']
    details,_,_=evaluate(refs,predictions)
    quotes=evaluate_observation_quotes(refs,predictions)
    (ROOT/'outputs'/'validation_results_english_in_scope.csv').write_bytes(csv_bytes(details))
    (ROOT/'outputs'/'golden_observations_english_in_scope.csv').write_bytes(csv_bytes(quotes))
    auto=[d for d in details if d['assessment']=='automatic']
    report={'provider':'ollama','model':'llama3.1:8b','prompt_version':'extraction_v2','language_policy':'language_screen_v1','scope_policy':'service_scope_v1','set_role':'development',
            'run':summary,'reviews_compared':len(predictions),'language_held_out':len(screened)-len(predictions),'automatic_fields_matched':sum(d['agreement'] is True for d in auto),'automatic_fields_compared':len(auto),
            'reference_quote_exact_matches':sum(x['reference_quote_found_in_observations'] for x in quotes),
            'reference_quote_comparisons':sum(bool(x['reference_quote']) for x in quotes),
            'limitations':'Development-set agreement only; quote overlap is not semantic accuracy. Role and observation-level semantic correctness have no reference labels.'}
    (ROOT/'outputs'/'golden_evaluation_english_in_scope.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    store.close()
    print(json.dumps(report),flush=True)
