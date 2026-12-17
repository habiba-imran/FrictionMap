"""Real PostgreSQL constraints, exact payloads, isolation and failed transactions."""
from dataclasses import replace
import pytest
from product_backend.tests.postgres_support import pg_case,initialized,psycopg
from product_backend.config import Settings,database_url
from product_backend.postgres_store import initialize_schema,parameters,Row
from product_backend.storage import IntegrityError,DatabaseUnavailable,StorageCompatibilityError,savepoint,schema_version


def test_environment_conflicts_fail_closed(monkeypatch):
    monkeypatch.setenv('FRICTIONMAP_PRODUCT_DB_ENGINE','postgresql')
    monkeypatch.setenv('FRICTIONMAP_PRODUCT_DATABASE_URL','postgresql://runtime@localhost/test?sslmode=disable')
    for name in ('FRICTIONMAP_PRODUCT_DB','FRICTIONMAP_DB_MODE','FRICTIONMAP_PERSISTENT_MOUNT'):
        monkeypatch.setenv(name,'conflict')
        with pytest.raises(ValueError,match='SQLite deployment'): Settings.from_env()
        monkeypatch.delenv(name)
    assert Settings.from_env().database is None


def test_explicit_engine_configuration_and_secret_repr():
    secret='postgresql://runtime:private-test-only@example.invalid/db?sslmode=verify-full&sslrootcert=system'
    settings=Settings(environment='test',database_engine='postgresql',database_url=secret)
    assert secret not in repr(settings) and 'private-test-only' not in repr(settings)
    for changes in ({'database':'some.sqlite'},{'database_engine':'sqlite'},{'database_url':secret.replace('verify-full','require')}):
        with pytest.raises(ValueError) as error: replace(settings,**changes)
        assert secret not in str(error.value)
    for bad in ('not-a-uri','postgresql://x:secret@example.invalid/db?sslmode=disable',secret+'&options=bad'):
        with pytest.raises(ValueError): database_url(bad,'production')
    assert Settings().database_engine=='sqlite'


def test_qmark_binding_and_mapping():
    assert parameters("SELECT ? AS n, '?' AS literal, '100%' AS pct")=="SELECT %s AS n, '?' AS literal, '100%%' AS pct"
    assert parameters("SELECT 'it''s ?' AS literal")=="SELECT 'it''s ?' AS literal"
    with pytest.raises(ValueError): parameters('SELECT ?; DELETE FROM developers')
    with pytest.raises(StorageCompatibilityError): parameters('PRAGMA user_version')
    row=Row(('name','count'),('x',2))
    assert row['name']==row[0]=='x' and dict(row)=={'name':'x','count':2}
    with pytest.raises(KeyError): row['missing']


def test_schema_initialization_idempotency_and_restricted_role(pg_case):
    store=initialized(pg_case)
    try:
        initialize_schema(pg_case.owner,runtime_role=pg_case.role)
        with store.connect() as db:
            assert schema_version(db)==2
            assert db.execute('SELECT ? AS value, \'?\' AS literal',(17,)).fetchone()['value']==17
            assert db.execute('SELECT pg_catalog.current_setting(?)',('transaction_isolation',)).fetchone()[0]=='repeatable read'
            assert db.execute('SELECT pg_catalog.current_setting(?)',('transaction_read_only',)).fetchone()[0]=='on'
            assert not db.execute('SELECT pg_catalog.has_schema_privilege(current_user,?,?)',('frictionmap_product','CREATE')).fetchone()[0]
            assert not db.execute('SELECT pg_catalog.has_table_privilege(current_user,?,?)',('frictionmap_product.product_schema','UPDATE')).fetchone()[0]
        with store.transaction() as db:
            assert db.execute('SELECT pg_catalog.current_setting(?)',('transaction_isolation',)).fetchone()[0]=='read committed'
    finally: store.close()


def test_constraints_savepoints_rollback_and_no_nested_acquisition(pg_case):
    store=initialized(pg_case)
    try:
        with store.transaction() as db:
            db.execute('INSERT INTO developers VALUES (?,?,?,?,?)',('a','owner@example.test','hash',2200000000,'active'))
            with pytest.raises(IntegrityError):
                with savepoint(db):
                    db.execute('INSERT INTO developers VALUES (?,?,?,?,?)',('b','owner@example.test','hash',0,'active'))
            db.executemany('INSERT INTO developers VALUES (?,?,?,?,?)',[('b','b@example.test','hash',0,'active'),('c','c@example.test','hash',0,'active')])
            with pytest.raises(StorageCompatibilityError):
                with savepoint(db): db.execute('SELECT nonexistent_column FROM developers')
            with pytest.raises(RuntimeError,match='Nested'):
                with store.connect(): pass
        with pytest.raises(IntegrityError):
            with store.transaction() as db:
                db.execute('INSERT INTO sessions VALUES (?,?,?,?,?,?,NULL)',('s','nonexistent','token','csrf',0,1))
        with store.connect() as db:
            assert db.execute('SELECT COUNT(*) FROM developers').fetchone()[0]==3
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0]==0
    finally: store.close()


def test_explicit_initialization_command(pg_case,monkeypatch,capsys):
    from product_backend import manage
    monkeypatch.setenv('FRICTIONMAP_PRODUCT_ENV','test')
    monkeypatch.setenv('FRICTIONMAP_PRODUCT_DB_ENGINE','postgresql')
    monkeypatch.setenv('FRICTIONMAP_PRODUCT_DATABASE_URL',pg_case.runtime)
    monkeypatch.setenv('FRICTIONMAP_PRODUCT_MIGRATION_URL',pg_case.owner)
    monkeypatch.setattr('sys.argv',['manage','init-postgres','--runtime-role',pg_case.role])
    manage.main();manage.main()
    output=capsys.readouterr().out
    assert output.count('initialized or verified')==2 and pg_case.owner not in output and pg_case.runtime not in output


def test_failed_initialization_rolls_back_entire_schema(pg_case):
    with pytest.raises(ValueError,match='runtime role'):
        initialize_schema(pg_case.owner,runtime_role='nonexistent_d143_runtime')
    with psycopg.connect(pg_case.owner,autocommit=True) as db:
        assert db.execute("SELECT pg_catalog.to_regnamespace('frictionmap_product')").fetchone()[0] is None


def test_reject_foreign_or_tampered_schema(pg_case):
    with psycopg.connect(pg_case.owner,autocommit=True) as db:
        db.execute('CREATE SCHEMA frictionmap_product')
    with pytest.raises(ValueError,match='initialized'): initialize_schema(pg_case.owner)


def test_catalog_damage_is_detected_without_repair(pg_case):
    store=initialized(pg_case);store.close()
    with psycopg.connect(pg_case.owner,autocommit=True) as db:
        db.execute('DROP INDEX frictionmap_product.projects_owner')
    with pytest.raises(ValueError,match='constraints or indexes'): pg_case.store().initialize()


def test_version_rejection(pg_case):
    store=initialized(pg_case);store.close()
    with psycopg.connect(pg_case.owner,autocommit=True) as db:
        db.execute('UPDATE frictionmap_product.product_schema SET schema_version=99')
    with pytest.raises(ValueError,match='Unsupported'): pg_case.store().initialize()


def test_connection_loss_rolls_back_without_credential_recreation(pg_case):
    store=initialized(pg_case)
    try:
        with pytest.raises(DatabaseUnavailable) as error:
            with store.transaction() as db:
                db.execute('INSERT INTO developers VALUES (?,?,?,?,?)',('lost','lost@example.test','hash',0,'active'))
                pid=db.execute('SELECT pg_catalog.pg_backend_pid()').fetchone()[0]
                with psycopg.connect(pg_case.owner,autocommit=True) as admin:
                    admin.execute('SELECT pg_catalog.pg_terminate_backend(%s)',(pid,))
                db.execute('SELECT 1')
        assert str(error.value)=='Product database unavailable'
        with store.connect() as db:
            assert db.execute('SELECT COUNT(*) FROM developers').fetchone()[0]==0
    finally: store.close()


def test_repeatable_read_snapshot_sees_one_cohort(pg_case):
    from concurrent.futures import ThreadPoolExecutor
    store=initialized(pg_case)
    try:
        def write():
            with store.transaction() as db:
                db.execute('INSERT INTO developers VALUES (?,?,?,?,?)',('new','new@example.test','hash',0,'active'))
        with store.connect() as db:
            assert db.execute('SELECT COUNT(*) FROM developers').fetchone()[0]==0
            with ThreadPoolExecutor(max_workers=1) as pool: pool.submit(write).result(timeout=10)
            assert db.execute('SELECT COUNT(*) FROM developers').fetchone()[0]==0
        with store.connect() as db: assert db.execute('SELECT COUNT(*) FROM developers').fetchone()[0]==1
    finally: store.close()
