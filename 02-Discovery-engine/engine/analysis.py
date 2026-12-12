"""Batched structured extraction, evidence checks, caching, and recovery."""
import hashlib
import json
import re
from pydantic import ValidationError
from .config import ROOT, RAW_FIELDS, PROMPT_VERSION, RELEVANT
from .ingestion import redact
from .schemas import ExtractionResponse
from .storage import Store
from providers.client import request_json, ProviderError

PROMPT = (ROOT/'prompts'/f'{PROMPT_VERSION}.txt').read_text(encoding='utf-8')

def cache_key(row,provider,model):
    payload=f'{Store.input_hash(row)}|{provider}|{model}|{PROMPT_VERSION}|{hashlib.sha256(PROMPT.encode()).hexdigest()}'
    return hashlib.sha256(payload.encode()).hexdigest()

def validate_evidence(result, row):
    result=dict(result)
    quote=result.get('evidence_quote','')
    valid=bool(quote and quote in row['review_text'])
    result['evidence_valid'] = valid
    result['evidence_issue'] = '' if valid else ('Quote not found verbatim in review' if quote else 'No evidence quote supplied')
    if not valid:
        result['evidence_quote']=''
        result['repeat_booking_status']='unknown'
        result['repeat_within_90_days']='unknown'
        result['subsequent_service_need']='unknown'
        result['confidence']='low'
    # A conservative guard: qualifying repeat cannot rely on a redo/cancellation or an unspecified interval.
    # Exact quotes still require human review; these checks are not proof of a qualifying transaction.
    quote_lower=quote.lower()
    corrective=re.search(r'\b(cancel(?:led|ed|lation)?|redo|re-do|warrant\w*|refund\w*|corrective|revisit)\b',quote_lower)
    future=re.search(r'\b(will|would|plan to|intend to|going to|hope to|want to|may|might)\b',quote_lower)
    repeat=re.search(r'\b(repeat(?:ed)?|again|another|second|twice|multiple times|years? of|for \d+ years?)\b',quote_lower)
    completion=re.search(r'\b(complet\w*|received|used|done|finished|servic\w*|visited|using|booked)\b',quote_lower)
    if result.get('repeat_booking_status') == 'returned' and (future or not repeat or not completion):
        result['repeat_booking_status']='unknown'
        result['evidence_issue'] += ('; ' if result['evidence_issue'] else '') + 'Repeat completion not explicit in supporting quote'
    if result.get('repeat_booking_status') == 'did not return':
        historical_negative=re.search(r"\b(?:never (?:returned|rebooked|used)|did(?: not|n't) (?:return|rebook|use)|have(?: not|n't) (?:returned|rebooked|used))\b",quote_lower)
        if not historical_negative or future:
            result['repeat_booking_status']='unknown'
            result['evidence_issue'] += ('; ' if result['evidence_issue'] else '') + 'Non-return is not explicitly historical in supporting quote'
    if result.get('repeat_within_90_days') == 'yes':
        timing_match=re.search(r'\b(\d+)\s*(days?|weeks?)\b',quote_lower)
        timing=bool(timing_match and int(timing_match.group(1)) > 0 and int(timing_match.group(1)) * (7 if timing_match.group(2).startswith('week') else 1) <= 90)
        if not timing or not completion or not repeat or corrective or future:
            result['repeat_within_90_days']='unknown'
            result['evidence_issue'] += ('; ' if result['evidence_issue'] else '') + '90-day completion lacks clear qualifying evidence'
    elif result.get('repeat_within_90_days') == 'no':
        number=re.search(r'\b(\d+)\s*(days?|weeks?)\b',quote_lower)
        days=int(number.group(1))*(7 if number.group(2).startswith('week') else 1) if number else 0
        explicit_no=re.search(r"\b(?:never|no|not|didn't|haven't)\b",quote_lower)
        if not number or not repeat or future or corrective or not (days>90 and completion or days>=90 and explicit_no):
            result['repeat_within_90_days']='unknown'
            result['evidence_issue'] += ('; ' if result['evidence_issue'] else '') + '90-day non-repeat lacks clear timing evidence'
    if corrective and result.get('repeat_booking_status') == 'returned':
        result['repeat_booking_status']='unknown'
        result['evidence_issue'] += ('; ' if result['evidence_issue'] else '') + 'Corrective/cancelled service is not a confirmed repeat'
    for k,v in list(result.items()):
        if isinstance(v,str) and k not in ('review_id','evidence_quote'): result[k]=redact(v)
        elif isinstance(v,list): result[k]=[redact(x) if isinstance(x,str) else x for x in v]
    return result

def is_relevant(item): return bool(set(item.get('relevance_groups',[])) & RELEVANT)

def retention_evidence(item):
    known=lambda value: bool(value and str(value).strip().lower() not in ('unknown', 'not stated', 'n/a', 'none'))
    return bool(item.get('evidence_valid') and (known(item.get('repeat_booking_status')) or known(item.get('repeat_barrier')) or known(item.get('repeat_driver')) or known(item.get('subsequent_service_need'))))

def results_for(store,rows,provider,model):
    output=[]
    for row in rows:
        cached=store.get_cache(cache_key(row,provider,model))
        if cached: output.append({**row, **cached[0]})
    return output

def process(store, rows, provider, model, batch_size=5, session_limit=50, secrets=None, callback=None, requester=request_json):
    existing=store.get_metadata('analysis_spent',0)
    available=max(0,session_limit-existing)
    pending=[r for r in rows if not store.get_cache(cache_key(r,provider,model))]
    pending=pending[:available]
    summary={'cached':len(rows)-len([r for r in rows if not store.get_cache(cache_key(r,provider,model))]),'success':0,'failed':0,'input_tokens':0,'output_tokens':0}
    def one_batch(batch):
        # Count every attempted review against the per-session cap, including malformed output.
        spent=store.get_metadata('analysis_spent',0)
        store.set_metadata('analysis_spent',spent+len(batch))
        for row in batch: store.attempt(row['review_id'],cache_key(row,provider,model),'started')
        prompt_rows=[{k:r.get(k,'') for k in RAW_FIELDS} for r in batch]
        try:
            for validation_attempt in range(2):
                payload,usage=requester(provider,model,PROMPT,{'reviews':prompt_rows},secrets=secrets)
                summary['input_tokens']+=usage.get('input_tokens',0) or 0
                summary['output_tokens']+=usage.get('output_tokens',0) or 0
                try:
                    parsed=ExtractionResponse.model_validate(payload)
                    ids=[i.review_id for i in parsed.items]
                    if len(ids)!=len(batch) or len(ids)!=len(set(ids)) or set(ids)!={r['review_id'] for r in batch}:
                        raise ValueError('Response does not contain exactly one matching result per review')
                    break
                except (ValidationError,ValueError):
                    if validation_attempt == 1: raise
            lookup={r['review_id']:r for r in batch}
            for item in parsed.items:
                result=validate_evidence(item.model_dump(),lookup[item.review_id])
                store.put_cache(cache_key(lookup[item.review_id],provider,model),result,usage)
                store.attempt(item.review_id,cache_key(lookup[item.review_id],provider,model),'success')
                summary['success']+=1
        except (ProviderError,ValidationError,ValueError,TypeError) as exc:
            # No silent fabricated analysis; retries are explicit and count against the cap.
            message = str(exc) if isinstance(exc, ProviderError) else f'Invalid structured response ({type(exc).__name__}).'
            for row in batch: store.attempt(row['review_id'],cache_key(row,provider,model),'failed',message)
            summary['failed']+=len(batch)
        if callback: callback(summary.copy(), min(len(pending),summary['success']+summary['failed']), len(pending))
    for start in range(0,len(pending),max(1,batch_size)): one_batch(pending[start:start+max(1,batch_size)])
    store.set_metadata('last_usage',summary)
    return {**summary,'remaining_allowance':max(0,session_limit-store.get_metadata('analysis_spent',0)),'pending':max(0,len(rows)-summary['cached']-summary['success'])}
