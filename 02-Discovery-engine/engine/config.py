from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent.parent
RAW_FIELDS = ['review_id','source','source_url','published_date','collected_date','rating','title','review_text','context','collection_query','sampling_bucket']
REQUIRED = {'review_id','source','review_text'}
LABEL_FIELDS = ['uc_customer_status','service_category','sentiment','service_experience','journey_stage','need_type','subsequent_service_need','repeat_booking_status','repeat_within_90_days','alternative_provider','repeat_barrier','repeat_driver','opportunity_theme','evidence_quote','annotation_notes']
MULTI_FIELDS = {'service_category','journey_stage'}
CATEGORICAL_FIELDS = {'uc_customer_status','sentiment','service_experience','need_type','subsequent_service_need','repeat_booking_status','repeat_within_90_days'}
FREE_FIELDS = set(LABEL_FIELDS) - CATEGORICAL_FIELDS - MULTI_FIELDS
RELEVANT = {'uc_customer_experience','general_household_behaviour','alternative_provider_experience','potential_customer_discussion'}
PROMPT_VERSION = 'extraction_v3'
EVIDENCE_VERSION = 'evidence_review_v1'
THEME_VERSION = 'themes_v3'
STAGES = ['subsequent need','need recognition','decision to address','UC consideration','UC selection','qualifying completion','unknown']
SCHEMA_DESCRIPTIONS = {
'review_id':('Unique feedback identifier','example-001',True), 'source':('Platform name','playstore',True),
'source_url':('Original source URL','https://example.com/review/1',False), 'published_date':('Publication date','2024-01-02',False),
'collected_date':('Collection date','2024-01-03',False), 'rating':('Rating from 1 to 5','4',False),
'title':('Review title','Helpful',False), 'review_text':('Original feedback text','The technician was helpful.',True),
'context':('Parent discussion or video context','Service discussion',False), 'collection_query':('Collection search query','home cleaning',False),
'sampling_bucket':('Sampling method','newest',False)}

def integer_env(name, default, minimum=1):
    try: return max(minimum, int(os.environ.get(name, default)))
    except (ValueError, TypeError): return default
