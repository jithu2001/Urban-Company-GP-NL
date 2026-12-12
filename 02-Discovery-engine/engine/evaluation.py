"""Reference labels never enter extraction prompts; free-text agreement needs a human."""
import csv
import io
from collections import Counter, defaultdict
from .config import RAW_FIELDS,LABEL_FIELDS,CATEGORICAL_FIELDS,MULTI_FIELDS
from .ingestion import parse_files, redact
from .services import canonical_services

def norm(value): return ' '.join(str(value or '').casefold().strip().replace('_',' ').split())
def values(value):
    if isinstance(value,list): return {norm(v) for v in value if norm(v) not in ('','unknown','not stated')}
    return {norm(v) for v in str(value or '').split(';') if norm(v) not in ('','unknown','not stated')}
def compare(field,ref,pred):
    if field=='service_category': return set(canonical_services(ref))==set(canonical_services(pred))
    if field in MULTI_FIELDS: return values(ref)==values(pred)
    return norm(ref)==norm(pred)

def read_golden(name, data, max_bytes=10_000_000,max_rows=10000):
    rows,errors,raw=parse_files([(name,data)],max_bytes,max_rows)
    if errors: return [],[],errors
    try:
        reader=csv.DictReader(io.StringIO(data.decode('utf-8-sig'),newline=''),strict=True)
        if not set(LABEL_FIELDS).issubset(reader.fieldnames or []):
            return [],[],[{'reason':'Golden set is missing label columns: '+', '.join(sorted(set(LABEL_FIELDS)-set(reader.fieldnames or [])))}]
        references=[{k:redact(v) if isinstance(v,str) else v for k,v in row.items()} for row in reader]
    except (UnicodeDecodeError,csv.Error) as exc: return [],[],[{'reason':str(exc)}]
    ids=[r['review_id'] for r in rows]
    if len(ids)!=len(set(ids)): return [],[],[{'reason':'Golden set contains duplicate review_id values'}]
    return rows,references,[]

def evaluate(references,predictions):
    lookup={r['review_id']:r for r in predictions}
    details=[]; distributions={}; matrices={}
    for field in list(sorted(CATEGORICAL_FIELDS))+list(sorted(MULTI_FIELDS)):
        pairs=[]
        for ref in references:
            pred=lookup.get(ref['review_id'])
            if pred is None or pred.get('language_decision') in ('other_or_mixed','uncertain') or pred.get('service_scope_decision') in ('instahelp','uncertain'): continue
            expected=ref.get(field,''); actual=pred.get(field,'')
            pairs.append((expected,actual))
            details.append({'review_id':ref['review_id'],'field':field,'reference':expected,
                            'prediction':'; '.join(actual) if isinstance(actual,list) else actual,
                            'agreement':compare(field,expected,actual), 'assessment':'automatic'})
        distributions[field]=dict(Counter(norm(a) for a,b in pairs))
        matrices[field]=dict(Counter((norm(a),norm(b)) for a,b in pairs)) if field in CATEGORICAL_FIELDS else {}
    for ref in references:
        pred=lookup.get(ref['review_id'])
        if not pred or pred.get('language_decision') in ('other_or_mixed','uncertain') or pred.get('service_scope_decision') in ('instahelp','uncertain'): continue
        for field in sorted(set(LABEL_FIELDS)-CATEGORICAL_FIELDS-MULTI_FIELDS):
            details.append({'review_id':ref['review_id'],'field':field,'reference':ref.get(field,''),
                            'prediction':pred.get(field,''),'agreement':'','assessment':'human review required'})
    return details, distributions, matrices


def evaluate_observation_quotes(references,predictions):
    """Reference quote overlap is measurable; semantic correctness needs human labels."""
    lookup={r['review_id']:r for r in predictions}
    out=[]
    for ref in references:
        pred=lookup.get(ref['review_id'])
        if not pred or pred.get('language_decision') in ('other_or_mixed','uncertain') or pred.get('service_scope_decision') in ('instahelp','uncertain'): continue
        observations=pred.get('observations',[])
        quote=ref.get('evidence_quote','')
        out.append({'review_id':ref['review_id'],'reference_quote':quote,
                    'reference_quote_found_in_observations':bool(quote and any(quote==o.get('quote') for o in observations)),
                    'observations':len(observations),
                    'exact_quotes':sum(bool(o.get('exact_quote')) for o in observations),
                    'ai_supported':sum(o.get('semantic_status')=='supported' for o in observations),
                    'human_semantic_accuracy':'not measured: no observation-level reference labels'})
    return out


def classification_metrics(references,predictions,fields=None):
    """Per-class metrics only for fields that actually have reference labels."""
    lookup={p['review_id']:p for p in predictions if p.get('language_decision') not in ('other_or_mixed','uncertain') and p.get('service_scope_decision') not in ('instahelp','uncertain')}
    output=[]
    for field in sorted(fields or CATEGORICAL_FIELDS):
        pairs=[(norm(r.get(field,'')),norm(lookup[r['review_id']].get(field,''))) for r in references
               if r.get('review_id') in lookup and str(r.get(field,'')).strip()]
        labels=sorted({v for a,b in pairs for v in (a,b) if v})
        for label in labels:
            tp=sum(a==label and b==label for a,b in pairs)
            fp=sum(a!=label and b==label for a,b in pairs)
            fn=sum(a==label and b!=label for a,b in pairs)
            output.append({'field':field,'class':label,'reference_count':tp+fn,'predicted_count':tp+fp,
                           'true_positives':tp,'false_positives':fp,'false_negatives':fn,'entries_compared':len(pairs),
                           'precision':round(tp/(tp+fp),3) if tp+fp else None,
                           'recall':round(tp/(tp+fn),3) if tp+fn else None,
                           'f1':round(2*tp/(2*tp+fp+fn),3) if 2*tp+fp+fn else None})
    return output


def evidence_validity(predictions):
    obs=[(r,o) for r in predictions for o in r.get('observations',[])]
    return {'entries_compared':len(predictions),'observation_count':len(obs),
            'exact_quote_count':sum(bool(o.get('quote') and o['quote'] in r.get('review_text','')) for r,o in obs),
            'ai_supported_count':sum(o.get('semantic_status')=='supported' and bool(o.get('quote') and o['quote'] in r.get('review_text','')) for r,o in obs),
            'human_semantic_accuracy':'not measurable without observation-level reference labels'}
