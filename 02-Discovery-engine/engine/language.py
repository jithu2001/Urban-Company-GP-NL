"""Screen feedback before extraction; uncertain or mixed language is held out."""
import json
import unicodedata
from pydantic import BaseModel, Field
from typing import Literal
from .config import ROOT
from .ingestion import redact
from providers.client import ProviderError,request_json

LANGUAGE_VERSION='language_screen_v1'
LANGUAGE_PROMPT=(ROOT/'prompts'/f'{LANGUAGE_VERSION}.txt').read_text(encoding='utf-8')

class LanguageDecision(BaseModel):
    review_id: str
    decision: Literal['english','other_or_mixed','uncertain']
    reason: str = ''

class LanguageResponse(BaseModel):
    items: list[LanguageDecision] = Field(default_factory=list)


def non_latin_script(text):
    # Non-Latin letters are direct evidence of mixed/non-English script. Ignore
    # emoji, punctuation and combining accents in otherwise Latin text.
    return any(unicodedata.category(ch).startswith('L') and 'LATIN' not in unicodedata.name(ch,'') for ch in text)


def screen_language(rows,provider,model,*,secrets=None,requester=request_json):
    """Return one validated decision per entry. Provider failures fail closed."""
    result={}; pending=[]
    usage={'input_tokens':0,'output_tokens':0}
    for row in rows:
        text=row.get('review_text','')
        if non_latin_script(text):
            result[row['review_id']]={'decision':'other_or_mixed','reason':'Feedback contains non-Latin letters; only English feedback is analyzed.'}
        elif not any(ch.isalpha() for ch in text):
            result[row['review_id']]={'decision':'uncertain','reason':'Feedback has no language-identifying words.'}
        else:
            pending.append({'review_id':row['review_id'],'review_text':text})
    if pending:
        # Never truncate feedback; requests too large for the local model fail
        # safely and can be retried in smaller batches or reviewed manually.
        kwargs={'secrets':secrets}
        if provider in ('ollama','gemini'): kwargs['schema']=LanguageResponse.model_json_schema()
        payload,tokens=requester(provider,model,LANGUAGE_PROMPT,{'language_reviews':pending},**kwargs)
        parsed=LanguageResponse.model_validate(payload)
        ids=[x.review_id for x in parsed.items]
        if len(ids)!=len(set(ids)) or set(ids)!={r['review_id'] for r in pending}:
            raise ValueError('Language screen did not return exactly one decision per entry')
        for item in parsed.items:
            result[item.review_id]={'decision':item.decision,'reason':redact(item.reason)}
        for k in usage: usage[k]+=tokens.get(k,0) or 0
    return result,usage
