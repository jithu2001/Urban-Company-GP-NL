from collections import Counter
from .analysis import is_relevant, retention_evidence

def funnel(raw,valid,unique,results):
    relevant=[r for r in results if is_relevant(r)]
    return [('Raw entries',raw),('Valid entries',valid),('Unique entries',unique),('Relevant analyzed entries',len(relevant)),('Analyzed entries',len(results)),('Retention-related evidence',sum(retention_evidence(r) for r in relevant))]

def distribution(rows,field):
    values=[]
    for row in rows:
        value=row.get(field,'')
        values.extend(value if isinstance(value,list) else [value or 'unknown'])
    return dict(Counter(values))

def unknown_rates(rows):
    fields=['uc_customer_status','service_category','service_experience','subsequent_service_need','repeat_booking_status','repeat_within_90_days','city','household_type','acquisition_channel']
    return [{'field':field,'unknown':sum(not r.get(field) or r.get(field)=='unknown' for r in rows),'denominator':len(rows),
             'percentage':round(100*sum(not r.get(field) or r.get(field)=='unknown' for r in rows)/len(rows),1) if rows else 0} for field in fields]
