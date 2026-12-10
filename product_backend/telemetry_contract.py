"""Strict product telemetry value objects; no free-form visitor content.

This module defines validation only. It does not enable public ingestion.
"""
from typing import Annotated, Literal, Union
from uuid import UUID
from pydantic import Field, TypeAdapter, field_validator
from .schemas import Strict, safe_id


class EventBase(Strict):
    event_id: str
    sequence_no: int=Field(ge=1,le=10000)
    elapsed_ms: int=Field(ge=0,le=86400000)

    @field_validator('event_id')
    @classmethod
    def uuid_id(cls,value):
        try:
            parsed=UUID(value)
        except (ValueError,AttributeError):
            raise ValueError('Invalid event ID') from None
        if str(parsed)!=value: raise ValueError('Use a canonical event ID')
        return value


class TargetEvent(EventBase):
    element_id: str=Field(min_length=1,max_length=64)

    @field_validator('element_id')
    @classmethod
    def element(cls,value): return safe_id(value)


class Start(EventBase):
    event_type: Literal['task_start']
    visibility: Literal['visible','hidden']


class End(EventBase):
    event_type: Literal['task_end']
    outcome: Literal['completed','abandoned','failed','timeout']


class Click(TargetEvent):
    event_type: Literal['click']


class Keydown(TargetEvent):
    event_type: Literal['keydown']


class Focus(TargetEvent):
    event_type: Literal['focusin']


class InputChange(TargetEvent):
    event_type: Literal['input_change']


class ValidationError(TargetEvent):
    event_type: Literal['validation_error']
    validation_cycle_id: int=Field(ge=1,le=10000)
    rule: Literal['required','format','range','other']


class SubmitAttempt(EventBase):
    event_type: Literal['submit_attempt']
    submission_id: int=Field(ge=1,le=10000)
    validation_cycle_id: int=Field(ge=1,le=10000)


class SubmitResult(EventBase):
    event_type: Literal['submit_result']
    submission_id: int=Field(ge=1,le=10000)
    result: Literal['success','failed','validation_blocked']


class StepChange(EventBase):
    event_type: Literal['page_step_change']
    from_step: int=Field(ge=0,le=100)
    to_step: int=Field(ge=0,le=100)


class Visibility(EventBase):
    event_type: Literal['visibility_change']
    state: Literal['visible','hidden']


class Scroll(EventBase):
    event_type: Literal['scroll']
    scroll_top: int=Field(ge=0,le=10000000)


ProductEvent=Annotated[Union[Start,End,Click,Keydown,Focus,InputChange,ValidationError,
                             SubmitAttempt,SubmitResult,StepChange,Visibility,Scroll],
                       Field(discriminator='event_type')]
EVENT_ADAPTER=TypeAdapter(ProductEvent)


def validate_event(value):
    """Validate event shape; caller must also enforce scope, order and capabilities."""
    return EVENT_ADAPTER.validate_python(value).model_dump()
