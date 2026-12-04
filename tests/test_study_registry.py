"""Private registry software fixtures contain no real people."""
import json
from uuid import uuid4

from scripts import study_registry


def test_private_registry_rejects_unconfirmed_and_preserves_grouping(tmp_path):
    path=tmp_path/'registry.json'
    assert study_registry.main(['init','--registry',str(path)])==0
    assert study_registry.main(['init','--registry',str(path)])==1
    group=str(uuid4()); session=str(uuid4()); participant=str(uuid4())
    base=['add','--registry',str(path),'--session-id',session,'--participant-id',participant,
          '--person-group-id',group,'--phase','pilot']
    assert study_registry.main(base)==1
    assert json.loads(path.read_text(encoding='utf8'))['sessions']==[]
    assert study_registry.main(base+['--confirmed-genuine','--consent-verified'])==0
    assert study_registry.main(base+['--confirmed-genuine','--consent-verified'])==1
    assert study_registry.main(['withdraw','--registry',str(path),'--session-id',session])==0
    item=json.loads(path.read_text(encoding='utf8'))['sessions'][0]
    assert item['withdrawn'] and item['person_group_id']==group
    assert set(item)==study_registry.FIELDS


def test_qa_cannot_be_marked_genuine(tmp_path):
    path=tmp_path/'registry.json';study_registry.main(['init','--registry',str(path)])
    args=['add','--registry',str(path),'--session-id',str(uuid4()),'--participant-id',str(uuid4()),
          '--person-group-id',str(uuid4()),'--phase','qa','--confirmed-genuine']
    assert study_registry.main(args)==1
    assert json.loads(path.read_text(encoding='utf8'))['sessions']==[]


def test_registry_refuses_nonprivate_repository_path():
    assert study_registry.main(['init','--registry',str(study_registry.ROOT/'docs'/'DO_NOT_CREATE.json')])==1
    assert not (study_registry.ROOT/'docs'/'DO_NOT_CREATE.json').exists()
