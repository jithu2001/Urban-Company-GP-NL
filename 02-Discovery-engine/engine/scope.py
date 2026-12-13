"""Hold out explicitly identified or uncertain InstaHelp-related feedback."""
import re
from typing import Literal
from pydantic import BaseModel, Field
from .config import ROOT
from .ingestion import redact
from providers.client import request_json

SCOPE_VERSION='service_scope_v1'
SCOPE_PROMPT=(ROOT/'prompts'/f'{SCOPE_VERSION}.txt').read_text(encoding='utf-8')
INSTAHELP=re.compile(r'(?i)\b(?:insta[\s_-]*help|quick[\s_-]*service[\s_-]*housekeeping)\b')

class ScopeDecision(BaseModel):
    review_id: str
    decision: Literal['in_scope','instahelp','uncertain']
    reason: str = ''

class ScopeResponse(BaseModel):
    items: list[ScopeDecision] = Field(default_factory=list)


def explicit_instahelp(row):
    for field in ('review_text','title','context'):
        if INSTAHELP.search(str(row.get(field,'') or '')): return field
    return ''


def screen_scope(rows,provider,model,*,secrets=None,requester=request_json):
    result={}; pending=[]; usage={'input_tokens':0,'output_tokens':0}
    for row in rows:
        field=explicit_instahelp(row)
        if field:
            result[row['review_id']]={'decision':'instahelp','reason':f'InstaHelp or quick-service housekeeping is explicitly mentioned in {field}.'}
        elif INSTAHELP.search(str(row.get('collection_query','') or '')):
            result[row['review_id']]={'decision':'uncertain','reason':'The collection query mentions InstaHelp, but the feedback does not identify its service; review is needed.'}
        else:
            pending.append({k:row.get(k,'') for k in ('review_id','review_text','title','context')})
    if pending:
        kwargs={'secrets':secrets}
        if provider in ('ollama','gemini'): kwargs['schema']=ScopeResponse.model_json_schema()
        response,tokens=requester(provider,model,SCOPE_PROMPT,{'scope_reviews':pending},**kwargs)
        parsed=ScopeResponse.model_validate(response)
        ids=[x.review_id for x in parsed.items]
        if len(ids)!=len(set(ids)) or set(ids)!={r['review_id'] for r in pending}:
            raise ValueError('Service scope screen did not return exactly one decision per entry')
        for item in parsed.items:
            result[item.review_id]={'decision':item.decision,'reason':redact(item.reason)}
        for k in usage: usage[k]+=tokens.get(k,0) or 0
    return result,usage
