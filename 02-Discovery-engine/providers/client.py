"""Minimal, server-side provider integrations. Never put keys in request URLs."""
import json
import os
import random
import re
import threading
import time
from collections import deque
import requests
from engine.config import integer_env

_LOCK = threading.Lock()
_REQUESTS = deque()

class ProviderError(Exception): pass

def rate_limit():
    limit = integer_env('REQUESTS_PER_MINUTE',30)
    with _LOCK:
        now = time.monotonic()
        while _REQUESTS and now - _REQUESTS[0] >= 60: _REQUESTS.popleft()
        if len(_REQUESTS) >= limit:
            raise ProviderError('Server request rate limit reached. Please wait and retry.')
        _REQUESTS.append(now)

def get_key(provider, secrets=None):
    names={'gemini':'GEMINI_API_KEY','openai':'OPENAI_API_KEY','anthropic':'ANTHROPIC_API_KEY'}
    name=names[provider]
    key=os.environ.get(name,'')
    if not key and secrets is not None:
        try: key=secrets.get(name,'')
        except Exception: pass
    return str(key).strip()

def strip_fence(text):
    text=text.strip()
    if text.startswith('```'):
        text=text.split('\n',1)[-1].rsplit('```',1)[0].strip()
    return text

def parse_json(text):
    text = strip_fence(text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Some models append redundant closing brackets after an otherwise complete
        # JSON value. Accept only that harmless suffix; never discard another value.
        value, end = json.JSONDecoder().raw_decode(text)
        if not re.fullmatch(r'[\s\]}]+', text[end:]):
            raise
        return value

def request_json(provider, model, system, payload, *, secrets=None, transport=None, max_attempts=3):
    if provider not in ('gemini','openai','anthropic'): raise ProviderError('Unsupported provider')
    key=get_key(provider,secrets)
    if not key: raise ProviderError(f'{provider} API key is not configured on the server.')
    if not model or len(model)>128 or not all(c.isalnum() or c in '-._:/' for c in model): raise ProviderError('Invalid model name')
    transport = transport or requests
    user=json.dumps(payload,ensure_ascii=False)
    if provider=='gemini':
        if '/' in model: raise ProviderError('Invalid Gemini model name')
        url=f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
        headers={'x-goog-api-key':key,'Content-Type':'application/json'}
        body={'systemInstruction':{'parts':[{'text':system}]},'contents':[{'role':'user','parts':[{'text':user}]}], 'generationConfig':{'responseMimeType':'application/json','temperature':0.1}}
    elif provider=='openai':
        url='https://api.openai.com/v1/chat/completions'
        headers={'Authorization':f'Bearer {key}','Content-Type':'application/json'}
        body={'model':model,'messages':[{'role':'system','content':system},{'role':'user','content':user}],'response_format':{'type':'json_object'}}
    else:
        url='https://api.anthropic.com/v1/messages'
        headers={'x-api-key':key,'anthropic-version':'2023-06-01','Content-Type':'application/json'}
        body={'model':model,'max_tokens':8192,'system':system,'messages':[{'role':'user','content':user}]}
    for attempt in range(max_attempts):
        rate_limit()
        try:
            response=transport.post(url,headers=headers,json=body,timeout=90)
        except requests.RequestException as exc:
            if attempt + 1 == max_attempts: raise ProviderError(f'Provider network error ({type(exc).__name__}); retry later.') from None
            time.sleep(min(2**attempt + random.random(),8)); continue
        if response.status_code in (429,500,502,503,504):
            if attempt + 1 == max_attempts: raise ProviderError(f'Provider returned HTTP {response.status_code}; retry later.')
            time.sleep(min(2**attempt + random.random(),8)); continue
        if response.status_code >= 400: raise ProviderError(f'Provider returned HTTP {response.status_code}. Check server key, model access and quota.')
        try:
            result=response.json()
            if provider=='gemini':
                text=result['candidates'][0]['content']['parts'][0]['text']
                usage=result.get('usageMetadata',{})
                usage={'input_tokens':usage.get('promptTokenCount',0),'output_tokens':usage.get('candidatesTokenCount',0)}
            elif provider=='openai':
                text=result['choices'][0]['message']['content']
                u=result.get('usage',{})
                usage={'input_tokens':u.get('prompt_tokens',0),'output_tokens':u.get('completion_tokens',0)}
            else:
                text=''.join(block.get('text','') for block in result['content'] if block.get('type')=='text')
                u=result.get('usage',{})
                usage={'input_tokens':u.get('input_tokens',0),'output_tokens':u.get('output_tokens',0)}
            return parse_json(text), usage
        except (ValueError,KeyError,IndexError,TypeError) as exc:
            if attempt + 1 == max_attempts: raise ProviderError(f'Invalid or incomplete JSON response ({type(exc).__name__}).') from None
            time.sleep(min(2**attempt,4))
    raise ProviderError('Provider failed')
