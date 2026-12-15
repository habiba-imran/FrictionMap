"""Fictional deterministic event fixtures for the Step 14 CLI and tests."""
from uuid import UUID, uuid5

NS = UUID('9ad619a8-8269-4cc4-bd32-2bcb023677a2')


class Example:
    def __init__(self, name='example', family='profile'):
        self.name=name; self.family=family
        self.attempt={'task_attempt_id':str(uuid5(NS,name+'-attempt')),
                      'participant_id':str(uuid5(NS,name+'-participant')),
                      'session_id':str(uuid5(NS,name+'-session')),
                      'task_family':family,'terminal_status':'completed','duration_ms':None}
        self.events=[]
        self.add('task_start',0,None,{'visibility':'visible'})

    def add(self, typ, timestamp, element=None, metadata=None):
        n=len(self.events)+1
        self.events.append({'schema_version':'1.0','sdk_version':'0.1.0','capture_config_version':'pilot-1',
            'project_id':'frictionmap-study','participant_id':self.attempt['participant_id'],
            'session_id':self.attempt['session_id'],'task_attempt_id':self.attempt['task_attempt_id'],
            'event_id':str(uuid5(NS,self.name+'-event-'+str(n))),'sequence_no':n,
            'event_type':typ,'timestamp':timestamp,'element_key':element,'page_path':self.family,
            'metadata':metadata or {}})
        return self

    def error_submission(self, timestamp, field='profile.email'):
        n=len(self.events)
        cycle=str(uuid5(NS,f'{self.name}-cycle-{n}')); submit=str(uuid5(NS,f'{self.name}-submit-{n}'))
        control='profile.submit' if self.family=='profile' else 'appointment.next'
        self.add('submit_attempt',timestamp,control,{'submit_attempt_id':submit,'validation_cycle_id':cycle})
        self.add('validation_error',timestamp+1,field,{'validation_cycle_id':cycle,'rule':'required'})
        self.add('submit_result',timestamp+2,control,{'submit_attempt_id':submit,'result':'validation_blocked'})
        return self

    def finish(self, timestamp=10000, status='completed'):
        self.attempt.update(terminal_status=status,duration_ms=timestamp)
        self.add('task_end',timestamp,None,{'status':status})
        return self.attempt,self.events


def make_example(name):
    e=Example(name)
    if name=='normal':
        for i in range(30): e.add('keydown',100+i*10,'profile.name',{'repeat':False})
    elif name=='repeated-click':
        for t in (100,400,900): e.add('click',t,'profile.help',{'button':'primary'})
    elif name=='validation-error':
        e.error_submission(100).error_submission(400)
    elif name=='submission-friction':
        e.error_submission(100,'profile.email').error_submission(400,'profile.name')
    elif name=='incomplete':
        e.add('focusin',100,'profile.name')
        e.attempt['terminal_status']='incomplete'
        return e.attempt,e.events
    else:
        raise ValueError('Unknown example')
    return e.finish()
