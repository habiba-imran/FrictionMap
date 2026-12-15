"""Reject unknown telemetry and content before it can reach persistence."""
from uuid import uuid4
import pytest
from pydantic import ValidationError
from product_backend.telemetry_contract import validate_event


def event(**extra):
    return {'event_id':str(uuid4()),'sequence_no':1,'elapsed_ms':10,
            'event_type':'click','element_id':'checkout.submit',**extra}


def test_valid_click_and_keydown_capture_no_key_value():
    click=event()
    assert validate_event(click)==click
    key={**event(),'event_type':'keydown'}
    assert validate_event(key)==key


@pytest.mark.parametrize('change',[
    {'value':'secret'}, {'key':'a'}, {'html':'<input>'}, {'selector':'#password'},
    {'event_type':'typed_value'}, {'elapsed_ms':float('nan')}, {'elapsed_ms':float('inf')},
    {'elapsed_ms':-1}, {'sequence_no':0}, {'element_id':'a@example.test'},
    {'element_id':'a1234567'}, {'event_id':'invalid'},
])
def test_reject_unrecognized_content_or_invalid_values(change):
    with pytest.raises(ValidationError): validate_event(event(**change))


def test_event_specific_required_fields():
    with pytest.raises(ValidationError):
        validate_event({'event_id':str(uuid4()),'sequence_no':1,'elapsed_ms':0,'event_type':'task_start'})
    with pytest.raises(ValidationError):
        validate_event({**event(),'event_type':'submit_result','submission_id':1,'result':'success'})
