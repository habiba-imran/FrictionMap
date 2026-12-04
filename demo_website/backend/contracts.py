
"""Strict allowlisted wire contract: values and raw selectors cannot enter storage."""
from __future__ import annotations

from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = '1.0'
SDK_VERSION = '0.1.0'
CAPTURE_VERSION = 'pilot-1'
FEATURE_VERSION = 'custom-1.0'
PROJECT = 'frictionmap-study'
def difficulty_label(rating):
    """Pure label mapping; no condition or interaction feature is an input."""
    return None if rating is None else int(rating>=4)
SCENARIOS = Literal['smooth','validation','repeated','slow','backtracking','lifecycle']
TERMINAL = Literal['completed','failed','timeout','abandoned']
FIELDS = {'profile.name','profile.email','profile.phone','profile.country','profile.dob',
          'appointment.service','appointment.date','appointment.slot'}
CONTROLS = FIELDS | {'profile.submit','profile.help','appointment.next','appointment.back',
                     'appointment.confirm','appointment.help','task.give_up'}
ELEMENTS = CONTROLS | {'task.scroll'}
EVENTS = {'click','keydown','focusin','focusout','input_change','scroll','visibility_change',
          'task_start','task_end','submit_attempt','submit_result','validation_error','page_step_change'}
RULES = {'required','name_format','email_format','phone_format','country_unavailable','date_format',
         'service_unavailable','date_unavailable','slot_unavailable'}

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)

class Registration(Strict):
    consent: Literal[True]
    study_mode: Literal['human','synthetic'] = 'human'
    study_phase: Literal['qa','pilot','main'] | None = None
    scenario_id: SCENARIOS | None = None
    registration_id: str = Field(min_length=36, max_length=36)

    @model_validator(mode='after')
    def valid(self):
        UUID(self.registration_id)
        if (self.study_mode == 'human' and self.scenario_id is not None) or (self.study_mode == 'synthetic' and self.scenario_id is None):
            raise ValueError('Scenario metadata is required only for synthetic studies')
        return self

class Event(Strict):
    schema_version: Literal['1.0'] = SCHEMA_VERSION
    sdk_version: Literal['0.1.0'] = SDK_VERSION
    capture_config_version: Literal['pilot-1'] = CAPTURE_VERSION
    project_id: Literal['frictionmap-study'] = PROJECT
    participant_id: str
    session_id: str
    task_attempt_id: str
    event_id: str
    sequence_no: int = Field(ge=1, le=500000)
    event_type: str
    timestamp: int = Field(ge=0, le=86400000)
    element_key: str | None = None
    page_path: Literal['profile','appointment']
    metadata: dict = Field(default_factory=dict)

    @model_validator(mode='after')
    def allowlist(self):
        for field in ['participant_id','session_id','task_attempt_id','event_id']:
            UUID(getattr(self,field))
        typ, m = self.event_type, self.metadata
        if typ not in EVENTS or (self.element_key is not None and self.element_key not in ELEMENTS):
            raise ValueError('Unknown event or element key')
        expected = {
            'click': {'button'}, 'keydown': {'repeat'}, 'focusin': set(), 'focusout': set(),
            'input_change': set(), 'scroll': {'container_key','scroll_top','scroll_left'},
            'visibility_change': {'state'}, 'task_start': {'visibility'}, 'task_end': {'status'},
            'submit_attempt': {'submit_attempt_id','validation_cycle_id'},
            'submit_result': {'submit_attempt_id','result'},
            'validation_error': {'validation_cycle_id','rule'},
            'page_step_change': {'from_step','to_step','direction'},
        }[typ]
        if set(m) != expected:
            raise ValueError('Only event-specific approved metadata is permitted')
        if any(type(v) not in {str,int,float,bool} for v in m.values()):
            raise ValueError('Nested or missing metadata values are not permitted')
        for k in ['submit_attempt_id','validation_cycle_id']:
            if k in m and type(m[k]) is not str:
                raise ValueError('Metadata identifiers must be UUID strings')
        if typ in {'click','keydown','focusin','focusout','input_change'} and self.element_key not in CONTROLS:
            raise ValueError('Automatic events require an approved interactive element')
        if typ in {'focusin','focusout','input_change'} and self.element_key not in FIELDS:
            raise ValueError('Field event requires an approved field')
        if typ == 'click' and m['button'] != 'primary':
            raise ValueError('Only primary click activations are captured')
        if typ == 'keydown' and type(m['repeat']) is not bool:
            raise ValueError('Only keyboard repeat boolean is permitted')
        if typ == 'scroll':
            if self.element_key != 'task.scroll' or m['container_key'] != 'task.scroll':
                raise ValueError('Unapproved scroll container')
            for k in ['scroll_top','scroll_left']:
                if type(m[k]) not in {int,float} or not 0 <= m[k] <= 1000000:
                    raise ValueError('Invalid bounded scroll offset')
        if typ in {'visibility_change','task_start'} and m.get('state',m.get('visibility')) not in {'visible','hidden'}:
            raise ValueError('Invalid visibility')
        if typ == 'task_end' and m['status'] not in {'completed','failed','timeout','abandoned'}:
            raise ValueError('Invalid terminal outcome')
        if typ in {'submit_attempt','submit_result'}:
            UUID(m['submit_attempt_id'])
        if typ in {'submit_attempt','validation_error'}:
            UUID(m['validation_cycle_id'])
        if typ == 'submit_result' and m['result'] not in {'success','validation_blocked','failed'}:
            raise ValueError('Invalid submit result')
        if typ == 'validation_error' and (m['rule'] not in RULES or self.element_key not in FIELDS):
            raise ValueError('Invalid validation rule/field')
        if typ == 'page_step_change':
            a,b = m['from_step'],m['to_step']
            if type(a) is not int or type(b) is not int or a not in [1,2,3] or b not in [1,2,3] or abs(b-a)!=1 or m['direction'] != ('back' if b<a else 'next'):
                raise ValueError('Invalid step transition')
        if self.element_key and not self.element_key.startswith((self.page_path+'.','task.')):
            raise ValueError('Element does not belong to task family')
        if typ in {'task_start','task_end','visibility_change','page_step_change'} and self.element_key is not None:
            raise ValueError('Lifecycle/navigation events have no element')
        return self

class Batch(Strict):
    events: list[Event] = Field(min_length=1,max_length=300)

class Rating(Strict):
    difficulty_rating_1_5: int | None = Field(default=None, ge=1,le=5)
    difficulty_rating_1_7: int | None = Field(default=None, ge=1,le=7)

    @model_validator(mode='after')
    def one_instrument(self):
        if len(self.model_fields_set & {'difficulty_rating_1_5','difficulty_rating_1_7'}) != 1:
            raise ValueError('Provide exactly one rating instrument, including an explicit null for a skip')
        return self

class Interrupt(Strict):
    reason: Literal['page_exit','reload']
