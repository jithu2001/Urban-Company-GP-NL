"""Minimal, server-side provider integrations. Never put keys in request URLs."""
import json
import copy
import os
import random
import re
import threading
import time
from collections import deque
from urllib.parse import urlsplit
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
    if provider == 'ollama':
        return ''  # Local Ollama does not use an API key.
    names={'gemini':'GEMINI_API_KEY','openai':'OPENAI_API_KEY','anthropic':'ANTHROPIC_API_KEY'}
    name=names[provider]
    key=os.environ.get(name,'')
    if not key and secrets is not None:
        try: key=secrets.get(name,'')
        except Exception: pass
    return str(key).strip()

def ollama_base_url():
    """Keep local feedback on this machine (or the Docker host)."""
    base=os.environ.get('OLLAMA_BASE_URL','http://127.0.0.1:11434').rstrip('/')
    try:
        parsed=urlsplit(base)
        if (parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1','localhost','::1','host.docker.internal')
                or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment):
            raise ValueError
        parsed.port  # Validate a supplied port.
    except ValueError:
        raise ProviderError('OLLAMA_BASE_URL must be a local HTTP address such as http://127.0.0.1:11434.') from None
    return base

def provider_status(provider, model, secrets=None, transport=None):
    """Return whether the chosen model is available, without loading it."""
    if provider != 'ollama':
        return (True, '') if get_key(provider,secrets) else (False, f'The server has no {provider.title()} key configured.')
    try:
        base=ollama_base_url()
        response=(transport or requests).get(base+'/api/tags',timeout=3)
        response.raise_for_status()
        models=[x.get('name','') for x in response.json().get('models',[])]
        normalized=model if ':' in model else model+':latest'
        if normalized not in models:
            return False, f'Ollama is running, but {model} is not installed. Check your model name with `ollama list`.'
        return True, ''
    except (requests.RequestException, ValueError, TypeError, AttributeError, ProviderError):
        return False, 'Cannot connect to local Ollama. Check that the Ollama service is running and OLLAMA_BASE_URL is correct.'

def complete_schema(schema):
    """Require all fields so local models cannot omit evidence and return defaults."""
    schema=copy.deepcopy(schema)
    def visit(node):
        if isinstance(node,dict):
            if node.get('type')=='object' and isinstance(node.get('properties'),dict):
                node['required']=list(node['properties'])
            for value in node.values(): visit(value)
        elif isinstance(node,list):
            for value in node: visit(value)
    visit(schema)
    return schema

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

def request_json(provider, model, system, payload, *, secrets=None, transport=None, max_attempts=3, schema=None):
    if provider not in ('ollama','gemini','openai','anthropic'): raise ProviderError('Unsupported provider')
    key=get_key(provider,secrets)
    if provider != 'ollama' and not key: raise ProviderError(f'{provider} API key is not configured on the server.')
    if not model or len(model)>128 or not all(c.isalnum() or c in '-._:/' for c in model): raise ProviderError('Invalid model name')
    transport = transport or requests
    user=json.dumps(payload,ensure_ascii=False)
    if provider=='ollama':
        # Bound the prompt conservatively by UTF-8 bytes so Ollama cannot silently
        # discard earlier input when the 8K context is exceeded. Leave room for output.
        if len(system.encode('utf-8')) + len(user.encode('utf-8')) > 6000:
            raise ProviderError('The local model input is too long for a reliable response. Use a smaller batch or a shorter individual review.')
        url=ollama_base_url()+'/api/chat'
        headers={'Content-Type':'application/json'}
        body={'model':model,'messages':[{'role':'system','content':system},{'role':'user','content':user}],
              'stream':False,'format':complete_schema(schema) if schema else 'json',
              'options':{'temperature':0.1,'num_ctx':8192},'keep_alive':'5m'}
    elif provider=='gemini':
        if '/' in model: raise ProviderError('Invalid Gemini model name')
        url=f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
        headers={'x-goog-api-key':key,'Content-Type':'application/json'}
        body={'systemInstruction':{'parts':[{'text':system}]},'contents':[{'role':'user','parts':[{'text':user}]}], 'generationConfig':{'responseMimeType':'application/json','temperature':0.1}}
        # Without a schema Gemini guesses field types and enum values, failing validation.
        if schema: body['generationConfig']['responseJsonSchema']=complete_schema(schema)
    elif provider=='openai':
        url='https://api.openai.com/v1/chat/completions'
        headers={'Authorization':f'Bearer {key}','Content-Type':'application/json'}
        body={'model':model,'messages':[{'role':'system','content':system},{'role':'user','content':user}],'response_format':{'type':'json_object'}}
    else:
        url='https://api.anthropic.com/v1/messages'
        headers={'x-api-key':key,'anthropic-version':'2023-06-01','Content-Type':'application/json'}
        body={'model':model,'max_tokens':8192,'system':system,'messages':[{'role':'user','content':user}]}
    for attempt in range(max_attempts):
        if provider != 'ollama': rate_limit()
        try:
            timeout=(5,integer_env('OLLAMA_TIMEOUT_SECONDS',600)) if provider=='ollama' else 90
            response=transport.post(url,headers=headers,json=body,timeout=timeout)
        except requests.RequestException as exc:
            if provider=='ollama': raise ProviderError(f'Local Ollama request failed ({type(exc).__name__}). Check that Ollama is running and the model fits in memory.') from None
            if attempt + 1 == max_attempts: raise ProviderError(f'Provider network error ({type(exc).__name__}); retry later.') from None
            time.sleep(min(2**attempt + random.random(),8)); continue
        if response.status_code in (429,500,502,503,504):
            if attempt + 1 == max_attempts: raise ProviderError(f'Provider returned HTTP {response.status_code}; retry later.')
            time.sleep(min(2**attempt + random.random(),8)); continue
        if response.status_code >= 400:
            if provider=='ollama': raise ProviderError(f'Ollama returned HTTP {response.status_code}. Check the installed model and available memory.')
            raise ProviderError(f'Provider returned HTTP {response.status_code}. Check server key, model access and quota.')
        try:
            result=response.json()
            if provider=='ollama':
                if result.get('done_reason')=='length': raise ValueError('Local model response exceeded the context limit')
                text=result['message']['content']
                usage={'input_tokens':result.get('prompt_eval_count',0),'output_tokens':result.get('eval_count',0)}
            elif provider=='gemini':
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
