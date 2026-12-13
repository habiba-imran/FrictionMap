"""Bounded request schemas; instrumentation intentionally excludes visitor data."""
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,field_validator,model_validator
import re

from .config import origin,website_url


class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)


class Credentials(Strict):
    email: str=Field(min_length=3,max_length=254)
    password: str=Field(min_length=12,max_length=256)
    @field_validator('email')
    @classmethod
    def valid_email(cls,value):
        value=value.strip().lower()
        if not re.fullmatch(r'[a-z0-9.!#$%&\'*+/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?',value) or '..' in value:
            raise ValueError('Invalid email')
        return value
    @field_validator('password')
    @classmethod
    def valid_password(cls,value):
        if not value.strip() or len(value.encode('utf-8'))>1024: raise ValueError('Invalid password')
        return value


def name_check(value):
    value=value.strip()
    if not value or any(ord(c)<32 for c in value): raise ValueError('Invalid name')
    return value


class ProjectCreate(Strict):
    name: str=Field(min_length=1,max_length=100)
    website_url: str=Field(min_length=1,max_length=2048)
    @field_validator('name')
    @classmethod
    def check_name(cls,v): return name_check(v)
    @field_validator('website_url')
    @classmethod
    def check_url(cls,v): return website_url(v)[0]


class ProjectUpdate(Strict):
    name: str|None=Field(default=None,min_length=1,max_length=100)
    website_url: str|None=Field(default=None,min_length=1,max_length=2048)
    status: Literal['active','archived']|None=None
    @model_validator(mode='after')
    def nonempty(self):
        if not self.model_fields_set or any(getattr(self,k) is None for k in self.model_fields_set): raise ValueError('Empty update')
        return self
    @field_validator('name')
    @classmethod
    def check_name(cls,v): return name_check(v) if v is not None else v
    @field_validator('website_url')
    @classmethod
    def check_url(cls,v): return website_url(v)[0] if v is not None else v


class OriginsUpdate(Strict):
    origins: list[str]=Field(min_length=1,max_length=10)
    @field_validator('origins')
    @classmethod
    def check(cls,values):
        values=[origin(x) for x in values]
        if len(set(values))!=len(values): raise ValueError('Duplicate origins')
        return sorted(values)


Identifier=str
def safe_id(v):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,63}',v) or re.search(r'\d{7,}',v):
        raise ValueError('Use a bounded non-identifying static identifier')
    return v


class Task(Strict):
    task_id: Identifier=Field(min_length=1,max_length=64)
    elements: list[Identifier]=Field(max_length=50)
    event_types: list[Literal['click','keydown','focusin','input_change','scroll','page_step_change',
                              'visibility_change','validation_error','submit_attempt','submit_result']]=Field(min_length=1,max_length=10)
    fields: list[Identifier]=Field(default_factory=list,max_length=50)
    ordered_steps: list[Identifier]=Field(default_factory=list,max_length=100)
    @field_validator('task_id')
    @classmethod
    def task_check(cls,v): return safe_id(v)
    @field_validator('elements')
    @classmethod
    def elements_check(cls,values):
        values=[safe_id(v) for v in values]
        if len(set(values))!=len(values): raise ValueError('Duplicate element')
        return values
    @field_validator('event_types')
    @classmethod
    def events_check(cls,values):
        if len(set(values))!=len(values): raise ValueError('Duplicate event type')
        return values

    @model_validator(mode='after')
    def check_instrumentation(self):
        for values in (self.fields,self.ordered_steps):
            for value in values: safe_id(value)
            if len(values)!=len(set(values)): raise ValueError('Duplicate identifier')
        if not set(self.fields)<=set(self.elements): raise ValueError('Fields must be approved elements')
        if self.ordered_steps and len(self.ordered_steps)<2:
            raise ValueError('An ordered flow requires at least two steps')
        return self


class Instrumentation(Strict):
    tasks: list[Task]=Field(max_length=25)
    @model_validator(mode='after')
    def unique_tasks(self):
        ids=[t.task_id for t in self.tasks]
        if len(set(ids))!=len(ids): raise ValueError('Duplicate task')
        return self


class DeveloperView(Strict):
    id: str
    email: str
    email_verified: bool
    status: Literal['active','disabled']


class LoginView(Strict):
    developer: DeveloperView
    csrf_token: str
    expires_at: int


class LogoutView(Strict):
    logged_out: bool


class ProjectView(Strict):
    id: str
    public_id: str
    name: str
    website_url: str
    status: Literal['active','archived']
    created_at: int
    updated_at: int


class ProjectList(Strict):
    projects: list[ProjectView]


class OriginsView(Strict):
    origins: list[str]


class InstrumentationView(Instrumentation):
    version: int


class SDKView(Strict):
    public_project_id: str
    sdk_config_version: str
    project_status: Literal['active','archived']
    approved_origins: list[str]
    instrumentation: InstrumentationView
    ingestion_endpoint: str|None
    ingestion_status: Literal['pending','available']
    sdk_status: Literal['pending','available']
    notice: str


class HealthView(Strict):
    status: Literal['ok']
    service: Literal['product-backend']
    schema_version: int
