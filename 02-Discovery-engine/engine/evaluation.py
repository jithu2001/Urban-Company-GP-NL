"""Reference labels never enter extraction prompts; free-text agreement needs a human."""
import csv
import io
from collections import Counter, defaultdict
from .config import RAW_FIELDS,LABEL_FIELDS,CATEGORICAL_FIELDS,MULTI_FIELDS
from .ingestion import parse_files, redact

def norm(value): return ' '.join(str(value or '').casefold().strip().replace('_',' ').split())
def values(value):
    if isinstance(value,list): return {norm(v) for v in value if norm(v) not in ('','unknown','not stated')}
    return {norm(v) for v in str(value or '').split(';') if norm(v) not in ('','unknown','not stated')}
def compare(field,ref,pred):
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
            if pred is None: continue
            expected=ref.get(field,''); actual=pred.get(field,'')
            pairs.append((expected,actual))
            details.append({'review_id':ref['review_id'],'field':field,'reference':expected,
                            'prediction':'; '.join(actual) if isinstance(actual,list) else actual,
                            'agreement':compare(field,expected,actual), 'assessment':'automatic'})
        distributions[field]=dict(Counter(norm(a) for a,b in pairs))
        matrices[field]=dict(Counter((norm(a),norm(b)) for a,b in pairs)) if field in CATEGORICAL_FIELDS else {}
    for ref in references:
        pred=lookup.get(ref['review_id'])
        if not pred: continue
        for field in sorted(set(LABEL_FIELDS)-CATEGORICAL_FIELDS-MULTI_FIELDS):
            details.append({'review_id':ref['review_id'],'field':field,'reference':ref.get(field,''),
                            'prediction':pred.get(field,''),'agreement':'','assessment':'human review required'})
    return details, distributions, matrices
