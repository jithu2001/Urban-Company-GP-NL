import html
from collections import Counter
from datetime import datetime, timezone
from .analysis import is_relevant, retention_evidence
from .config import PROMPT_VERSION, THEME_VERSION

def evidence_log(records,excluded,results,themes,attempts,corrections, provider,model,evaluation_summary=None):
    sources=Counter(r.get('source','other') for r in records)
    counts='\n'.join(f'- {k}: {v}' for k,v in sorted(sources.items())) or '- No data uploaded.'
    discovered='\n'.join(f"- {x['name']}: {x['supporting_count']}/{x['denominator']} eligible entries; review: {x.get('review_status','pending')}; IDs: {', '.join(x['supporting_ids'])}" for x in themes) or '- None discovered yet.'
    failures=sum(a['status']=='failed' for a in attempts)
    return f'''# AI Evidence Log — Urban Company Discovery Engine

Generated: {datetime.now(timezone.utc).isoformat()}

## Data sources and collection volume
{counts}
- Unique accepted entries: {len(records)}
- Excluded entries: {len(excluded)}

## Processing and analysis
- UTF-8 CSV validation, source and date normalization, privacy masking, exact and conservative near-duplicate detection.
- English-language and InstaHelp service-scope screening; uncertain cases are held out for review. Model screening can make mistakes.
- Processed by model: {len(results)}; relevant: {sum(is_relevant(x) for x in results)}; retention-related evidence: {sum(retention_evidence(x) for x in results)}.
- AI relevance classifications include customer, general, alternative provider, professional, potential customer, irrelevant and uncertain. Relevance and extraction are performed together; untrusted review text is treated as data.
- Model: {provider}/{model}; extraction prompt: {PROMPT_VERSION}; theme prompt: {THEME_VERSION}.
- Failed model record attempts: {failures}; stored human correction records: {len(corrections)}.
- Quotes are checked for exact matches and reviewed by a second AI pass. Both role and meaning checks are fallible and require human review.

## Golden set and validation
- Selection and annotation methodology: user-supplied; independent provenance requires confirmation.
- {evaluation_summary or 'Evaluation not run in this session.'}
- Corrections or rejected outputs are recorded only when a reviewer enters them; no corrections are assumed.

## Discovered themes
{discovered}

## Limitations and bias
Public feedback is self-selected and may overrepresent negative reviews and YouTube. Reddit may reflect one thread. Duplicate or correlated posts, silent non-returning customers, unknown booking histories, missing demographic data and non-customer comments limit interpretation. Do not extrapolate theme percentages to all Urban Company customers. Actual 90-day repeat booking rate requires eligible customer-level transaction cohorts. Validate hypotheses through interviews, surveys and transaction analysis. Potential impacts and root causes are hypotheses, not measured outcomes.
'''

def as_html(markdown):
    # Preserve readable content without interpreting untrusted HTML.
    return '<!doctype html><html><head><meta charset="utf-8"><title>AI Evidence Log</title></head><body><pre style="white-space:pre-wrap;font:16px/1.5 system-ui">'+html.escape(markdown)+'</pre></body></html>'
