"""Batched structured extraction, evidence checks, caching, and recovery."""
import hashlib
import json
import re
from pydantic import ValidationError
from .config import ROOT, RAW_FIELDS, PROMPT_VERSION, EVIDENCE_VERSION, RELEVANT
from .ingestion import redact
from .evidence import PROMPT as EVIDENCE_PROMPT, prepare_observations, review_claims, classify_eligibility
from .language import LANGUAGE_PROMPT, LANGUAGE_VERSION, screen_language
from .scope import SCOPE_PROMPT, SCOPE_VERSION, screen_scope, explicit_instahelp
from .schemas import ExtractionResponse
from .storage import Store
from .services import canonical_services
from providers.client import request_json, ProviderError

PROMPT = (ROOT/'prompts'/f'{PROMPT_VERSION}.txt').read_text(encoding='utf-8')
LEGACY_PROMPT = (ROOT/'prompts'/'extraction_v1.txt').read_text(encoding='utf-8')

def previous_cache_key(row,provider,model):
    payload=f'{Store.input_hash(row)}|{provider}|{model}|{PROMPT_VERSION}|{hashlib.sha256(PROMPT.encode()).hexdigest()}|{EVIDENCE_VERSION}|{hashlib.sha256(EVIDENCE_PROMPT.encode()).hexdigest()}'
    return hashlib.sha256(payload.encode()).hexdigest()

def english_cache_key(row,provider,model):
    payload=f'{previous_cache_key(row,provider,model)}|{LANGUAGE_VERSION}|{hashlib.sha256(LANGUAGE_PROMPT.encode()).hexdigest()}'
    return hashlib.sha256(payload.encode()).hexdigest()

def cache_key(row,provider,model):
    payload=f'{english_cache_key(row,provider,model)}|{SCOPE_VERSION}|{hashlib.sha256(SCOPE_PROMPT.encode()).hexdigest()}'
    return hashlib.sha256(payload.encode()).hexdigest()

def legacy_cache_key(row,provider,model):
    payload=f'{Store.input_hash(row)}|{provider}|{model}|extraction_v1|{hashlib.sha256(LEGACY_PROMPT.encode()).hexdigest()}'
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
    completion=re.search(r'\b(complet\w*|received|used|done|finished|using)\b',quote_lower)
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

def is_relevant(item):
    # Previous-policy labels remain inspectable but must not affect current
    # insights before the English and service-scope screens have been applied.
    if item.get('analysis_version') and item['analysis_version']!=PROMPT_VERSION: return False
    if item.get('service_scope_decision') in ('instahelp','uncertain'): return False
    disposition=item.get('eligibility')
    if disposition in ('excluded_professional','excluded_unrelated','excluded_language','excluded_scope'): return False
    if disposition in ('eligible_customer','eligible_prospective'): return True
    return bool(set(item.get('relevance_groups',[])) & RELEVANT)

def theme_eligible(item):
    return (item.get('eligibility') in ('eligible_customer','eligible_prospective')
            and item.get('language_decision')=='english' and item.get('service_scope_decision')=='in_scope')

def retention_evidence(item):
    known=lambda value: bool(value and str(value).strip().lower() not in ('unknown', 'not stated', 'n/a', 'none'))
    return bool(theme_eligible(item) and item.get('eligibility')=='eligible_customer' and item.get('evidence_valid') and (known(item.get('repeat_booking_status')) or known(item.get('repeat_barrier')) or known(item.get('repeat_driver')) or known(item.get('subsequent_service_need'))))

def results_for(store,rows,provider,model):
    output=[]
    for row in rows:
        cached=store.get_cache(cache_key(row,provider,model))
        if cached:
            output.append({**row, **cached[0], 'analysis_version':PROMPT_VERSION})
            output[-1]['service_category']=canonical_services(output[-1].get('service_category',[]),row.get('review_text',''))
        else:
            legacy=store.get_cache(english_cache_key(row,provider,model))
            version='extraction_v2 (before InstaHelp screening)'
            if not legacy:
                legacy=store.get_cache(previous_cache_key(row,provider,model))
                version='extraction_v2 (before language screening)'
            if not legacy:
                legacy=store.get_cache(legacy_cache_key(row,provider,model))
                version='extraction_v1'
            if legacy:
                output.append({**row, **legacy[0], 'analysis_version':version,
                               'eligibility':'manual_review',
                               'eligibility_reason':'Previous analysis has not passed the current English and InstaHelp screens; re-analyze this entry.',
                               'observations':[]})
                output[-1]['service_category']=canonical_services(output[-1].get('service_category',[]),row.get('review_text',''))
    return output

def process(store, rows, provider, model, batch_size=5, session_limit=50, secrets=None, callback=None, requester=request_json, retry_uncertain=False):
    existing=store.get_metadata('analysis_spent',0)
    available=max(0,session_limit-existing)
    def needs_review(row):
        cached=store.get_cache(cache_key(row,provider,model))
        return not cached or (retry_uncertain and (cached[0].get('eligibility')=='manual_review' or cached[0].get('language_decision')=='uncertain' or cached[0].get('service_scope_decision')=='uncertain'))
    required=[r for r in rows if needs_review(r)]
    pending=required
    pending=pending[:available]
    summary={'cached':len(rows)-len(required),'success':0,'excluded_language':0,'excluded_scope':0,'failed':0,'input_tokens':0,'output_tokens':0}
    def one_batch(batch):
        # Count every attempted review against the per-session cap, including malformed output.
        spent=store.get_metadata('analysis_spent',0)
        store.set_metadata('analysis_spent',spent+len(batch))
        for row in batch: store.attempt(row['review_id'],cache_key(row,provider,model),'started')
        try:
            language,language_usage=screen_language(batch,provider,model,secrets=secrets,requester=requester)
            for k in ('input_tokens','output_tokens'): summary[k]+=language_usage.get(k,0) or 0
            english=[]
            for row in batch:
                decision=language[row['review_id']]
                if decision['decision']=='english':
                    english.append(row); continue
                reason=('Language is unclear; manual review is needed before analysis.' if decision['decision']=='uncertain'
                        else 'Non-English or mixed-language feedback is excluded from analysis.')
                if decision.get('reason'): reason+=' '+decision['reason']
                result={'language_decision':decision['decision'],'language_reason':decision.get('reason',''),
                        'eligibility':'excluded_language','eligibility_reason':reason,
                        'relevance_groups':[],'respondent_type':'unknown','observations':[],'evidence_valid':False}
                store.put_cache(cache_key(row,provider,model),result,language_usage)
                store.attempt(row['review_id'],cache_key(row,provider,model),'success')
                summary['success']+=1; summary['excluded_language']+=1
            batch=english
            if not batch:
                if callback: callback(summary.copy(), min(len(pending),summary['success']+summary['failed']), len(pending))
                return
            scope,scope_usage=screen_scope(batch,provider,model,secrets=secrets,requester=requester)
            for k in ('input_tokens','output_tokens'): summary[k]+=scope_usage.get(k,0) or 0
            in_scope=[]
            for row in batch:
                decision=scope[row['review_id']]
                if decision['decision']=='in_scope':
                    in_scope.append(row); continue
                reason=('Possible InstaHelp feedback; service scope is uncertain and needs manual review.' if decision['decision']=='uncertain'
                        else 'InstaHelp / quick-service housekeeping is excluded from analysis.')
                if decision.get('reason'): reason+=' '+decision['reason']
                result={'language_decision':'english','language_reason':language[row['review_id']].get('reason',''),
                        'service_scope_decision':decision['decision'],'service_scope_reason':decision.get('reason',''),
                        'eligibility':'excluded_scope','eligibility_reason':reason,
                        'relevance_groups':[],'respondent_type':'unknown','observations':[],'evidence_valid':False}
                store.put_cache(cache_key(row,provider,model),result,scope_usage)
                store.attempt(row['review_id'],cache_key(row,provider,model),'success')
                summary['success']+=1; summary['excluded_scope']+=1
            batch=in_scope
            if not batch:
                if callback: callback(summary.copy(),min(len(pending),summary['success']+summary['failed']),len(pending))
                return
            prompt_rows=[{k:r.get(k,'') for k in RAW_FIELDS} for r in batch]
            for validation_attempt in range(2):
                kwargs={'secrets':secrets}
                if provider in ('ollama','gemini'): kwargs['schema']=ExtractionResponse.model_json_schema()
                payload,usage=requester(provider,model,PROMPT,{'reviews':prompt_rows},**kwargs)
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
                source=lookup[item.review_id]
                if explicit_instahelp({'review_text':' '.join(item.service_category)}):
                    reason='Extraction identified InstaHelp as a service category; held out for scope review.'
                    result={'language_decision':'english','service_scope_decision':'instahelp','service_scope_reason':reason,
                            'eligibility':'excluded_scope','eligibility_reason':reason,'relevance_groups':[],
                            'respondent_type':'unknown','observations':[],'evidence_valid':False}
                    store.put_cache(cache_key(source,provider,model),result,usage)
                    store.attempt(item.review_id,cache_key(source,provider,model),'success')
                    summary['success']+=1; summary['excluded_scope']+=1
                    continue
                label=item.language.strip()
                # The extraction model's own language label is a second signal.
                # When it conflicts with the screen, hold the entry out instead
                # of publishing potentially non-English interpretations.
                if label and not re.fullmatch(r'(?i)(?:english|en)(?:[ -](?:in|us|gb|uk|indian))?|english\s*\((?:india|indian|us|uk)\)',label):
                    reason=f'The English screen and extraction language label disagree ({redact(label)}); manual review required.'
                    result={'language_decision':'uncertain','language_reason':reason,'eligibility':'excluded_language',
                            'eligibility_reason':reason,'relevance_groups':[],'respondent_type':'unknown',
                            'observations':[],'evidence_valid':False}
                    store.put_cache(cache_key(source,provider,model),result,usage)
                    store.attempt(item.review_id,cache_key(source,provider,model),'success')
                    summary['success']+=1; summary['excluded_language']+=1
                    continue
                result=validate_evidence(item.model_dump(),source)
                result['language_decision']='english'
                result['language_reason']=language[item.review_id].get('reason','')
                result['service_scope_decision']='in_scope'
                result['service_scope_reason']=scope[item.review_id].get('reason','')
                observations=prepare_observations(source,item.observations)
                claims=[{'claim_id':o['observation_id'],'statement':o['statement'],'quote':o['quote']} for o in observations]
                role,reviewed,check_usage=review_claims(source,claims,provider,model,secrets=secrets,requester=requester)
                judgments={c['claim_id']:c for c in reviewed}
                for observation in observations:
                    judgment=judgments.get(observation['observation_id'],{})
                    observation['semantic_status']=judgment.get('semantic_status',observation['semantic_status'])
                    observation['semantic_reason']=judgment.get('semantic_reason',observation['semantic_reason'])
                result['observations']=observations
                result['reviewed_respondent_type']=role['respondent_type']
                result['role_quote']=role['role_quote']
                result['role_reason']=role['role_reason']
                # Never treat a generated explanation as an established cause.
                result['root_cause_hypothesis']=''
                result['eligibility'],result['eligibility_reason']=classify_eligibility({**source,**result})
                if result['eligibility'] in ('manual_review','excluded_professional','excluded_unrelated'):
                    result['uc_customer_status']='unknown'
                supported=[o for o in observations if o['semantic_status']=='supported' and o['exact_quote']]
                if not result['evidence_valid'] and supported:
                    result['evidence_quote']=supported[0]['quote']
                    result['evidence_valid']=True
                    result['evidence_issue']='Primary quote was unavailable; showing a supported observation quote.'
                for k in ('input_tokens','output_tokens'):
                    summary[k]+=check_usage.get(k,0) or 0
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
