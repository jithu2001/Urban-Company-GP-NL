"""Select a requested number of screened English feedback entries."""
from . import analysis


def process_english_target(store, rows, target, provider, model, batch_size=5, session_limit=50,
                           secrets=None, callback=None, retry_uncertain=False, requester=None):
    """Process entries in order until the target, source, or allowance is exhausted.

    Cached English results count towards the requested sample. Cached language
    exclusions are skipped without spending another attempt. At most the number
    still needed is sent in any batch, so English results cannot overshoot.
    """
    target=max(1,int(target)); batch_size=max(1,int(batch_size))
    summary={'target':target,'english_found':0,'new_english':0,'cached_english':0,'held_out_scope':0,
             'held_out_language':0,'new_language_exclusions':0,'cached_language_exclusions':0,
             'examined':0,'failed':0,'input_tokens':0,'output_tokens':0,'cached':0,
             'success':0,'excluded_language':0,'stop_reason':''}
    cursor=0; batch=[]; skipped_for_allowance=False; consecutive_failures=0

    def report():
        if callback: callback(summary.copy(),summary['english_found'],target)

    def run_batch():
        nonlocal batch,consecutive_failures
        if not batch: return
        items=batch; batch=[]
        english_before=summary['english_found']
        before={r['review_id']:store.get_cache(analysis.cache_key(r,provider,model)) for r in items}
        kwargs={'retry_uncertain':retry_uncertain}
        if requester is not None: kwargs['requester']=requester
        result=analysis.process(store,items,provider,model,batch_size,session_limit,secrets,**kwargs)
        for key in ('success','failed','excluded_language','input_tokens','output_tokens'):
            summary[key]+=result.get(key,0)
        summary['examined']+=len(items)
        statuses={}
        if result.get('failed'):
            statuses={a['review_id']:a['status'] for a in store.attempts() if a['review_id'] in before}
        for row in items:
            old=before[row['review_id']]
            cached=store.get_cache(analysis.cache_key(row,provider,model))
            # A failed retry preserves the old cache, but is not a new result.
            if not cached or (result.get('failed') and old and statuses.get(row['review_id'])!='success'):
                continue
            decision=cached[0].get('language_decision')
            if decision=='english' and cached[0].get('service_scope_decision')=='in_scope':
                summary['english_found']+=1; summary['new_english']+=1
            elif cached[0].get('service_scope_decision') in ('instahelp','uncertain'):
                summary['held_out_scope']+=1
            elif decision in ('other_or_mixed','uncertain'):
                summary['held_out_language']+=1; summary['new_language_exclusions']+=1
        consecutive_failures=consecutive_failures+1 if result.get('failed') and summary['english_found']==english_before else 0
        if consecutive_failures>=3: summary['stop_reason']='repeated_failures'
        report()

    while cursor<len(rows) and summary['english_found']<target:
        row=rows[cursor]; cursor+=1
        cached=store.get_cache(analysis.cache_key(row,provider,model))
        retry=bool(cached and retry_uncertain and (cached[0].get('eligibility')=='manual_review' or cached[0].get('language_decision')=='uncertain' or cached[0].get('service_scope_decision')=='uncertain'))
        if cached and not retry:
            summary['examined']+=1; summary['cached']+=1
            decision=cached[0].get('language_decision')
            if decision=='english' and cached[0].get('service_scope_decision')=='in_scope': summary['english_found']+=1; summary['cached_english']+=1
            elif cached[0].get('service_scope_decision') in ('instahelp','uncertain'): summary['held_out_scope']+=1
            elif decision in ('other_or_mixed','uncertain'):
                summary['held_out_language']+=1; summary['cached_language_exclusions']+=1
            report()
        else:
            allowance=max(0,session_limit-store.get_metadata('analysis_spent',0))
            if allowance<=len(batch):
                if batch: run_batch()
                if summary['stop_reason']: break
                allowance=max(0,session_limit-store.get_metadata('analysis_spent',0))
            if allowance<=0:
                skipped_for_allowance=True
                continue
            batch.append(row)
        if batch and (len(batch)>=batch_size or len(batch)>=target-summary['english_found']):
            run_batch()
            if summary['stop_reason']: break
    if batch and summary['english_found']<target and not summary['stop_reason']:
        run_batch()
    if not summary['stop_reason']:
        summary['stop_reason']='target_reached' if summary['english_found']>=target else ('allowance_exhausted' if skipped_for_allowance else 'source_exhausted')
    summary['remaining_allowance']=max(0,session_limit-store.get_metadata('analysis_spent',0))
    summary['pending']=max(0,target-summary['english_found'])
    store.set_metadata('last_usage',summary)
    return summary
