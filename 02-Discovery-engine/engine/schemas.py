from typing import Literal
from pydantic import BaseModel, Field, ConfigDict, field_validator
from .config import STAGES

class Extraction(BaseModel):
    model_config = ConfigDict(extra='ignore')
    review_id: str
    relevance_groups: list[Literal['uc_customer_experience','general_household_behaviour','alternative_provider_experience','service_professional_feedback','potential_customer_discussion','irrelevant','uncertain']] = Field(min_length=1)
    exclusion_reason: str = ''
    language: str = ''
    uc_customer_status: Literal['customer','non-customer','unknown'] = 'unknown'
    service_category: list[str] = Field(default_factory=list)
    sentiment: Literal['positive','negative','neutral','mixed']
    service_experience: Literal['satisfactory','unsatisfactory','mixed','unknown'] = 'unknown'
    journey_stage: list[str] = Field(default_factory=list)
    need_type: Literal['planned','reactive','recurring','unknown'] = 'unknown'
    subsequent_service_need: Literal['yes','no','unknown'] = 'unknown'
    repeat_booking_status: Literal['returned','did not return','unknown'] = 'unknown'
    repeat_within_90_days: Literal['yes','no','unknown'] = 'unknown'
    alternative_provider: str = ''
    repeat_barrier: str = ''
    repeat_driver: str = ''
    opportunity_theme: str = ''
    evidence_quote: str = ''
    annotation_notes: str = ''
    city: str = ''
    household_type: str = ''
    acquisition_channel: str = ''
    subsequent_service_category: str = ''
    post_service_expectation: str = ''
    need_recognition_trigger: str = ''
    provider_selection_reason: str = ''
    unmet_need: str = ''
    existing_workaround: str = ''
    root_cause_hypothesis: str = ''
    customer_side_addressable: Literal['yes','no','partial','unknown'] = 'unknown'
    metric_stage: Literal['subsequent need','need recognition','decision to address','UC consideration','UC selection','qualifying completion','unknown'] = 'unknown'
    evidence_type: Literal['direct statement','inferred hypothesis','general discussion'] = 'general discussion'
    confidence: Literal['high','medium','low'] = 'low'
    confidence_reason: str = ''

class ExtractionResponse(BaseModel):
    items: list[Extraction]

class Theme(BaseModel):
    model_config = ConfigDict(extra='ignore')
    name: str = Field(min_length=1)
    description: str = ''
    root_cause_hypothesis: str = ''
    segment: str = ''
    metric_stage: Literal['subsequent need','need recognition','decision to address','UC consideration','UC selection','qualifying completion','unknown'] = 'unknown'
    supporting_ids: list[str] = Field(default_factory=list)
    contradicting_ids: list[str] = Field(default_factory=list)
    customer_side_addressable: Literal['yes','no','partial','unknown'] = 'unknown'
    potential_user_impact: Literal['low','medium','high','unknown'] = 'unknown'
    potential_business_impact: Literal['low','medium','high','unknown'] = 'unknown'
    research_questions: list[str] = Field(default_factory=list)
    out_of_scope: bool = False

class ThemeResponse(BaseModel):
    themes: list[Theme]
