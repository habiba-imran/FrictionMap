"""Explicit migration is tested only against temporary product databases."""
import sqlite3
import pytest
from fastapi.testclient import TestClient
from product_backend import database as store
from product_backend.config import Settings
from product_backend.main import create_app
from product_backend import manage


def test_populated_migration_preserves_accounts_projects_and_sessions(tmp_path):
    settings=Settings(environment='test',database=tmp_path/'product.sqlite',auth_attempts=100)
    app=create_app(settings)
    with TestClient(app) as c:
        assert c.post('/api/v1/auth/register',json={'email':'owner@example.test','password':'a strong temporary password'}).status_code==201
        login=c.post('/api/v1/auth/login',json={'email':'owner@example.test','password':'a strong temporary password'})
        assert login.status_code==200
        h={'X-CSRF-Token':login.json()['csrf_token']}
        p=c.post('/api/v1/projects',headers=h,json={'name':'Existing','website_url':'https://example.test'})
        assert p.status_code==201
        pid=p.json()['id']
        app.state.db.migrate_ingestion_v2()
        app.state.db.migrate_ingestion_v2()
        app.state.db.initialize()
        assert c.get('/health').json()['schema_version']==2
        assert c.get('/api/v1/projects/'+pid).status_code==200
        with app.state.db.connect() as db:
            assert db.execute('PRAGMA foreign_keys').fetchone()[0]==1
            assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
            assert db.execute('SELECT COUNT(*) FROM developers').fetchone()[0]==1
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0]==1
            assert db.execute('SELECT COUNT(*) FROM instrumentation').fetchone()[0]==1
            assert db.execute('SELECT COUNT(*) FROM origins WHERE active=1').fetchone()[0]==1
    with TestClient(create_app(settings)) as restarted:
        assert restarted.post('/api/v1/auth/login',json={'email':'owner@example.test','password':'a strong temporary password'}).status_code==200
        assert restarted.get('/api/v1/projects/'+pid).status_code==200


def test_failed_migration_rolls_back_ddl_and_version(tmp_path,monkeypatch):
    db=store.Database(tmp_path/'product.sqlite');db.initialize()
    monkeypatch.setattr(store,'INGESTION_DDL',store.INGESTION_DDL+('THIS IS NOT VALID SQL',))
    with pytest.raises(sqlite3.OperationalError): db.migrate_ingestion_v2()
    with db.connect() as c:
        assert c.execute('PRAGMA user_version').fetchone()[0]==1
        assert c.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='visitor_sessions'").fetchone()[0]==0


def test_migration_rejects_foreign_and_unknown_databases(tmp_path):
    foreign=tmp_path/'foreign.sqlite'
    with sqlite3.connect(foreign) as c: c.execute('CREATE TABLE preserved(value TEXT)')
    before=foreign.read_bytes()
    with pytest.raises(ValueError,match='not a FrictionMap'): store.Database(foreign).migrate_ingestion_v2()
    assert foreign.read_bytes()==before
    db=store.Database(tmp_path/'product.sqlite');db.initialize()
    with db.connect() as c: c.execute('PRAGMA user_version=3')
    with pytest.raises(ValueError,match='Unsupported'): db.migrate_ingestion_v2()
    with db.connect() as c: assert c.execute('PRAGMA user_version').fetchone()[0]==3


def test_cross_project_session_and_version_constraints(tmp_path):
    db=store.Database(tmp_path/'product.sqlite');db.initialize();db.migrate_ingestion_v2()
    with db.transaction() as c:
        c.execute("INSERT INTO developers VALUES ('owner','owner@example.test','hash',0,'active')")
        for pid in ('project_a','project_b'):
            c.execute('INSERT INTO projects VALUES (?,?,?,?,?,?,?,?)',(pid,'owner','public_'+pid,pid,'https://example.test','active',0,0))
            c.execute('INSERT INTO instrumentation VALUES (?,?,?,?)',(pid,1,'{}',0))
        c.execute('INSERT INTO visitor_sessions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',('session_a','project_a','https://example.test',1,'test-policy',0,'digest',100,None,'request','hash',200))
        with pytest.raises(sqlite3.IntegrityError):
            c.execute('INSERT INTO task_attempts VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                      ('attempt','project_b','session_a','client','task',1,'active',0,0,None,'pending'))
        with pytest.raises(sqlite3.IntegrityError):
            c.execute('INSERT INTO task_attempts VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                      ('attempt','project_a','session_a','client','task',2,'active',0,0,None,'pending'))


def test_migration_command_rejects_non_test_environment(tmp_path,monkeypatch):
    path=tmp_path/'product.sqlite'
    monkeypatch.setattr(manage.Settings,'from_env',lambda: Settings(environment='development',database=path))
    monkeypatch.setattr('sys.argv',['manage','migrate-ingestion-v2'])
    with pytest.raises(ValueError,match='incomplete'): manage.main()
    assert not path.exists()


def test_fresh_v2_test_initialization_and_refuse_existing(tmp_path,monkeypatch,capsys):
    path=tmp_path/'fresh.sqlite'
    monkeypatch.setattr(manage.Settings,'from_env',lambda: Settings(environment='test',database=path))
    monkeypatch.setattr('sys.argv',['manage','init-ingestion-v2-test'])
    manage.main()
    assert 'schema 2' in capsys.readouterr().out
    with store.Database(path).connect() as c: assert c.execute('PRAGMA user_version').fetchone()[0]==2
    with pytest.raises(ValueError,match='new database path'): manage.main()
    with store.Database(path).connect() as c: assert c.execute('PRAGMA user_version').fetchone()[0]==2


def test_fresh_v2_development_initialization_refuses_existing(tmp_path,monkeypatch,capsys):
    path=tmp_path/'fresh-development.sqlite'
    monkeypatch.setattr(manage.Settings,'from_env',lambda: Settings(environment='development',database=path))
    monkeypatch.setattr('sys.argv',['manage','init-ingestion-v2-fresh'])
    manage.main()
    assert 'schema 2' in capsys.readouterr().out
    with store.Database(path).connect() as c: assert c.execute('PRAGMA user_version').fetchone()[0]==2
    before=path.read_bytes()
    with pytest.raises(ValueError,match='new database path'): manage.main()
    assert path.read_bytes()==before
