"""Explicit PostgreSQL product schema and bounded, synchronous storage adapter.

Runtime never creates schemas. Every application writer takes the same
transaction-scoped lock before reading business state. No automatic write retry.
"""
from collections.abc import Mapping
from contextlib import contextmanager
import hashlib
import json
import logging
import threading
import psycopg
from psycopg import sql
from psycopg_pool import ConnectionPool, PoolTimeout, TooManyRequests
from .storage import DatabaseUnavailable, IntegrityError, StorageCompatibilityError

SCHEMA='frictionmap_product'
IDENTITY='frictionmap-product'
VERSION=2
WRITER_LOCK=0x464D5031
DDL='''
CREATE TABLE developers(id TEXT PRIMARY KEY,email TEXT NOT NULL UNIQUE,password_hash TEXT NOT NULL,
 created_at BIGINT NOT NULL,status TEXT NOT NULL CHECK(status IN ('active','disabled')));
CREATE TABLE sessions(id TEXT PRIMARY KEY,developer_id TEXT NOT NULL REFERENCES developers(id),
 token_hash TEXT NOT NULL UNIQUE,csrf_hash TEXT NOT NULL,created_at BIGINT NOT NULL,
 expires_at BIGINT NOT NULL,revoked_at BIGINT);
CREATE INDEX sessions_owner ON sessions(developer_id);
CREATE TABLE projects(id TEXT PRIMARY KEY,developer_id TEXT NOT NULL REFERENCES developers(id),
 public_id TEXT NOT NULL UNIQUE,name TEXT NOT NULL,website_url TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('active','archived')),created_at BIGINT NOT NULL,updated_at BIGINT NOT NULL);
CREATE INDEX projects_owner ON projects(developer_id);
CREATE TABLE origins(project_id TEXT NOT NULL REFERENCES projects(id),origin TEXT NOT NULL,
 active INTEGER NOT NULL CHECK(active IN (0,1)),PRIMARY KEY(project_id,origin));
CREATE TABLE instrumentation(project_id TEXT NOT NULL REFERENCES projects(id),version INTEGER NOT NULL,
 config_json TEXT NOT NULL,created_at BIGINT NOT NULL,PRIMARY KEY(project_id,version));
CREATE TABLE visitor_sessions(
 id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),origin TEXT NOT NULL,
 instrumentation_version INTEGER NOT NULL,consent_policy_version TEXT NOT NULL,consented_at BIGINT NOT NULL,
 token_hash TEXT NOT NULL UNIQUE,expires_at BIGINT NOT NULL,revoked_at BIGINT,request_key TEXT NOT NULL,
 request_hash TEXT NOT NULL,withdrawal_expires_at BIGINT NOT NULL,
 UNIQUE(project_id,request_key),UNIQUE(id,project_id,instrumentation_version),
 FOREIGN KEY(project_id,instrumentation_version) REFERENCES instrumentation(project_id,version));
CREATE TABLE task_attempts(
 id TEXT PRIMARY KEY,project_id TEXT NOT NULL,visitor_session_id TEXT NOT NULL,client_attempt_id TEXT NOT NULL,
 task_id TEXT NOT NULL,instrumentation_version INTEGER NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('active','completed','failed','abandoned','timed_out','incomplete','invalid')),
 created_at BIGINT NOT NULL,last_activity_at BIGINT NOT NULL,finalized_at BIGINT,
 processing_status TEXT NOT NULL CHECK(processing_status IN ('not_ready','pending','processing','completed','partial','unavailable','failed')),
 UNIQUE(id,project_id,visitor_session_id),UNIQUE(visitor_session_id,client_attempt_id),
 FOREIGN KEY(visitor_session_id,project_id,instrumentation_version)
 REFERENCES visitor_sessions(id,project_id,instrumentation_version) ON DELETE CASCADE,
 FOREIGN KEY(project_id,instrumentation_version) REFERENCES instrumentation(project_id,version));
CREATE TABLE interaction_events(
 attempt_id TEXT NOT NULL,project_id TEXT NOT NULL,visitor_session_id TEXT NOT NULL,event_id TEXT NOT NULL,
 sequence_no INTEGER NOT NULL CHECK(sequence_no>0),elapsed_ms BIGINT NOT NULL CHECK(elapsed_ms>=0),
 event_type TEXT NOT NULL,event_json TEXT NOT NULL,payload_hash TEXT NOT NULL,
 PRIMARY KEY(attempt_id,event_id),UNIQUE(attempt_id,sequence_no),
 FOREIGN KEY(attempt_id,project_id,visitor_session_id)
 REFERENCES task_attempts(id,project_id,visitor_session_id) ON DELETE CASCADE);
CREATE TABLE attempt_analytics(attempt_id TEXT PRIMARY KEY REFERENCES task_attempts(id) ON DELETE CASCADE,
 schema_version TEXT NOT NULL,result_json TEXT NOT NULL,created_at BIGINT NOT NULL);
CREATE INDEX visitor_sessions_project ON visitor_sessions(project_id);
CREATE INDEX task_attempts_project ON task_attempts(project_id,visitor_session_id);
CREATE INDEX interaction_events_sequence ON interaction_events(attempt_id,sequence_no);
CREATE TABLE product_schema(application_id TEXT PRIMARY KEY,schema_version INTEGER NOT NULL,
 ddl_sha256 TEXT NOT NULL,catalog_sha256 TEXT NOT NULL);
'''
DDL_HASH=hashlib.sha256(DDL.encode()).hexdigest()


class _SafePoolLog(logging.Filter):
    def filter(self,record):
        record.msg='Product PostgreSQL pool connection unavailable'
        record.args=();record.exc_info=None;record.exc_text=None
        return True


# Pool workers otherwise log driver exception messages outside request handlers.
logging.getLogger('psycopg.pool').addFilter(_SafePoolLog())


class Row(Mapping):
    def __init__(self,names,values): self.names=names;self.values=tuple(values)
    def __getitem__(self,key):
        if isinstance(key,int): return self.values[key]
        try: return self.values[self.names.index(key)]
        except ValueError: raise KeyError(key) from None
    def __iter__(self): return iter(self.names)
    def __len__(self): return len(self.names)


def row_factory(cursor):
    names=tuple(c.name for c in cursor.description) if cursor.description else ()
    return lambda values: Row(names,values)


def parameters(statement):
    """Only explicit qmark value binding; preserve quoted text, reject comments.

    PRAGMA, INSERT OR REPLACE and other dialect differences must be changed at
    their call sites. They are never translated here. Values stay driver-bound.
    """
    if not isinstance(statement,str) or ';' in statement or '--' in statement or '/*' in statement:
        raise ValueError('Unsupported application SQL')
    if statement.lstrip().upper().startswith('PRAGMA') or 'INSERT OR REPLACE' in statement.upper():
        raise StorageCompatibilityError()
    out=[];quoted=None;i=0
    while i<len(statement):
        c=statement[i]
        if quoted:
            out.append('%%' if c=='%' else c)
            if c==quoted:
                if i+1<len(statement) and statement[i+1]==quoted:
                    out.append(quoted);i+=1
                else: quoted=None
        elif c in ("'",'"'):
            quoted=c;out.append(c)
        elif c=='?': out.append('%s')
        elif c=='%': out.append('%%')
        else: out.append(c)
        i+=1
    if quoted: raise ValueError('Unclosed application SQL literal')
    return ''.join(out)


def _call(operation):
    try: return operation()
    except psycopg.IntegrityError: raise IntegrityError('Product constraint violation') from None
    except psycopg.ProgrammingError: raise StorageCompatibilityError() from None
    except (psycopg.Error,PoolTimeout,TooManyRequests): raise DatabaseUnavailable() from None


class Cursor:
    def __init__(self,cursor): self.cursor=cursor
    def fetchone(self): return _call(self.cursor.fetchone)
    def fetchall(self): return _call(self.cursor.fetchall)
    @property
    def rowcount(self): return self.cursor.rowcount
    def __iter__(self): return iter(self.fetchall())


class Connection:
    postgres=True
    def __init__(self,connection): self.connection=connection
    def execute(self,statement,values=()):
        compiled=parameters(statement)
        cursor=self.connection.cursor(row_factory=row_factory)
        _call(lambda:cursor.execute(compiled,values))
        return Cursor(cursor)
    def executemany(self,statement,values):
        compiled=parameters(statement);cursor=self.connection.cursor(row_factory=row_factory)
        _call(lambda:cursor.executemany(compiled,values))
        return Cursor(cursor)
    def schema_version(self):
        row=self.execute('SELECT application_id,schema_version,ddl_sha256 FROM product_schema').fetchall()
        if len(row)!=1 or row[0][0]!=IDENTITY or row[0][2]!=DDL_HASH:
            raise ValueError('Unsupported product database identity')
        return row[0][1]


def _settings(connection):
    connection.execute('SET LOCAL search_path = frictionmap_product, pg_catalog')
    connection.execute("SET LOCAL statement_timeout = '10s'")
    connection.execute("SET LOCAL lock_timeout = '5s'")
    connection.execute("SET LOCAL idle_in_transaction_session_timeout = '30s'")


def catalog_hash(connection):
    records=[]
    queries=[
      '''SELECT table_name,column_name,ordinal_position,data_type,is_nullable,column_default
         FROM information_schema.columns WHERE table_schema=%s ORDER BY table_name,ordinal_position''',
      '''SELECT c.relname,p.conname,pg_catalog.pg_get_constraintdef(p.oid)
         FROM pg_catalog.pg_constraint p JOIN pg_catalog.pg_class c ON c.oid=p.conrelid
         JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
         WHERE n.nspname=%s ORDER BY c.relname,p.conname''',
      '''SELECT tablename,indexname,indexdef FROM pg_catalog.pg_indexes
         WHERE schemaname=%s ORDER BY tablename,indexname''']
    for query in queries:
        records.append(connection.execute(query,(SCHEMA,)).fetchall())
    return hashlib.sha256(json.dumps(records,separators=(',',':')).encode()).hexdigest()


def verify(connection):
    if connection.execute('SELECT pg_catalog.to_regclass(%s)',(SCHEMA+'.product_schema',)).fetchone()[0] is None:
        raise ValueError('Product PostgreSQL schema must be explicitly initialized')
    rows=connection.execute('SELECT application_id,schema_version,ddl_sha256,catalog_sha256 FROM product_schema').fetchall()
    if len(rows)!=1 or tuple(rows[0][:3])!=(IDENTITY,VERSION,DDL_HASH):
        raise ValueError('Unsupported product database identity or schema version')
    if catalog_hash(connection)!=rows[0][3]:
        raise ValueError('Product schema constraints or indexes do not match')


def initialize_schema(url,*,runtime_role=None):
    """Authorized, direct-connection command only. No reset or upgrade path."""
    from urllib.parse import urlsplit
    if '-pooler.' in (urlsplit(url).hostname or ''):
        raise ValueError('Schema initialization requires a direct connection')
    try:
        with psycopg.connect(url,connect_timeout=10,autocommit=True,prepare_threshold=None) as connection:
            with connection.transaction():
                _settings(connection)
                connection.execute('SELECT pg_catalog.pg_advisory_xact_lock(%s)',(WRITER_LOCK,))
                exists=connection.execute('SELECT pg_catalog.to_regnamespace(%s)',(SCHEMA,)).fetchone()[0]
                if exists is None:
                    connection.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(SCHEMA)))
                    # Versioned, static PostgreSQL DDL only; never user-supplied SQL.
                    for statement in DDL.split(';'):
                        if statement.strip(): connection.execute(statement)
                    fingerprint=catalog_hash(connection)
                    connection.execute('INSERT INTO product_schema VALUES (%s,%s,%s,%s)',(IDENTITY,VERSION,DDL_HASH,fingerprint))
                verify(connection)
                if runtime_role:
                    flags=connection.execute('SELECT rolsuper,rolcreaterole,rolcreatedb,rolbypassrls FROM pg_catalog.pg_roles WHERE rolname=%s',(runtime_role,)).fetchone()
                    if flags is None or any(flags):
                        raise ValueError('A separate restricted runtime role must already exist')
                    role=sql.Identifier(runtime_role)
                    dbname=connection.execute('SELECT current_database()').fetchone()[0]
                    connection.execute(sql.SQL('GRANT CONNECT ON DATABASE {} TO {}').format(sql.Identifier(dbname),role))
                    connection.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(sql.Identifier(SCHEMA),role))
                    tables=connection.execute('SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname=%s',(SCHEMA,)).fetchall()
                    for (table,) in tables:
                        rights=sql.SQL('SELECT') if table=='product_schema' else sql.SQL('SELECT,INSERT,UPDATE,DELETE')
                        connection.execute(sql.SQL('GRANT {} ON {}.{} TO {}').format(rights,sql.Identifier(SCHEMA),sql.Identifier(table),role))
                    if (connection.execute('SELECT pg_catalog.has_database_privilege(%s,%s,%s)',(runtime_role,dbname,'CREATE')).fetchone()[0] or
                        connection.execute('SELECT pg_catalog.has_schema_privilege(%s,%s,%s)',(runtime_role,SCHEMA,'CREATE')).fetchone()[0] or
                        connection.execute('SELECT pg_catalog.has_table_privilege(%s,%s,%s)',(runtime_role,SCHEMA+'.product_schema','UPDATE')).fetchone()[0]):
                        raise ValueError('Runtime role must not own or modify the product schema')
    except psycopg.Error:
        raise DatabaseUnavailable() from None


class PostgresDatabase:
    def __init__(self,url):
        self._local=threading.local()
        self.pool=ConnectionPool(url,min_size=0,max_size=2,max_waiting=8,timeout=10,
            max_idle=60,num_workers=1,open=False,name='frictionmap-postgresql',
            kwargs={'autocommit':True,'prepare_threshold':None,'connect_timeout':10})
        self._open_lock=threading.Lock();self._opened=False
    def _open(self):
        with self._open_lock:
            if not self._opened:
                self.pool.open();self._opened=True
    def close(self): self.pool.close()
    @contextmanager
    def _session(self,write):
        if getattr(self._local,'held',False):
            raise RuntimeError('Nested product database acquisition is forbidden')
        self._open();self._local.held=True
        try:
            with self.pool.connection() as connection:
                with connection.transaction():
                    connection.execute('SET TRANSACTION ISOLATION LEVEL READ COMMITTED' if write else
                                       'SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                    _settings(connection)
                    if write:
                        connection.execute('SELECT pg_catalog.pg_advisory_xact_lock(%s)',(WRITER_LOCK,))
                    yield Connection(connection)
        except psycopg.IntegrityError: raise IntegrityError('Product constraint violation') from None
        except (psycopg.Error,PoolTimeout,TooManyRequests): raise DatabaseUnavailable() from None
        finally: self._local.held=False
    def connect(self): return self._session(False)
    def transaction(self): return self._session(True)
    def initialize(self):
        try:
            with self.connect() as db:
                # Catalog reads use native tuple rows; application reads use Row.
                verify(db.connection)
        except BaseException:
            self.close()
            raise
