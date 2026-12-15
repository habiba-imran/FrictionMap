"""Versioned SQLite product store; never adopts an unrelated existing database."""
from contextlib import contextmanager
import sqlite3
from pathlib import Path

APP_ID=0x464D5031
SCHEMA_VERSION=1
INGESTION_SCHEMA_VERSION=2
DDL='''
CREATE TABLE developers(id TEXT PRIMARY KEY,email TEXT NOT NULL UNIQUE,password_hash TEXT NOT NULL,
 created_at INTEGER NOT NULL,status TEXT NOT NULL CHECK(status IN ('active','disabled')));
CREATE TABLE sessions(id TEXT PRIMARY KEY,developer_id TEXT NOT NULL REFERENCES developers(id),
 token_hash TEXT NOT NULL UNIQUE,csrf_hash TEXT NOT NULL,created_at INTEGER NOT NULL,
 expires_at INTEGER NOT NULL,revoked_at INTEGER);
CREATE INDEX sessions_owner ON sessions(developer_id);
CREATE TABLE projects(id TEXT PRIMARY KEY,developer_id TEXT NOT NULL REFERENCES developers(id),
 public_id TEXT NOT NULL UNIQUE,name TEXT NOT NULL,website_url TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('active','archived')),created_at INTEGER NOT NULL,updated_at INTEGER NOT NULL);
CREATE INDEX projects_owner ON projects(developer_id);
CREATE TABLE origins(project_id TEXT NOT NULL REFERENCES projects(id),origin TEXT NOT NULL,
 active INTEGER NOT NULL CHECK(active IN (0,1)),PRIMARY KEY(project_id,origin));
CREATE TABLE instrumentation(project_id TEXT NOT NULL REFERENCES projects(id),version INTEGER NOT NULL,
 config_json TEXT NOT NULL,created_at INTEGER NOT NULL,PRIMARY KEY(project_id,version));
'''

# Product telemetry is separate from study records. Composite foreign keys make
# it impossible for an attempt or event to be attached across project/session
# boundaries, even if a caller supplies inconsistent identifiers.
INGESTION_DDL=(
    '''CREATE TABLE visitor_sessions(
        id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
        origin TEXT NOT NULL, instrumentation_version INTEGER NOT NULL,
        consent_policy_version TEXT NOT NULL, consented_at INTEGER NOT NULL,
        token_hash TEXT NOT NULL UNIQUE, expires_at INTEGER NOT NULL, revoked_at INTEGER,
        request_key TEXT NOT NULL, request_hash TEXT NOT NULL, withdrawal_expires_at INTEGER NOT NULL,
        UNIQUE(project_id,request_key),
        UNIQUE(id,project_id,instrumentation_version),
        FOREIGN KEY(project_id,instrumentation_version) REFERENCES instrumentation(project_id,version))''',
    '''CREATE TABLE task_attempts(
        id TEXT PRIMARY KEY, project_id TEXT NOT NULL, visitor_session_id TEXT NOT NULL,
        client_attempt_id TEXT NOT NULL, task_id TEXT NOT NULL, instrumentation_version INTEGER NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('active','completed','failed','abandoned','timed_out','incomplete','invalid')),
        created_at INTEGER NOT NULL, last_activity_at INTEGER NOT NULL, finalized_at INTEGER,
        processing_status TEXT NOT NULL CHECK(processing_status IN ('not_ready','pending','processing','completed','partial','unavailable','failed')),
        UNIQUE(id,project_id,visitor_session_id), UNIQUE(visitor_session_id,client_attempt_id),
        FOREIGN KEY(visitor_session_id,project_id,instrumentation_version)
          REFERENCES visitor_sessions(id,project_id,instrumentation_version) ON DELETE CASCADE,
        FOREIGN KEY(project_id,instrumentation_version) REFERENCES instrumentation(project_id,version))''',
    '''CREATE TABLE interaction_events(
        attempt_id TEXT NOT NULL, project_id TEXT NOT NULL, visitor_session_id TEXT NOT NULL,
        event_id TEXT NOT NULL, sequence_no INTEGER NOT NULL CHECK(sequence_no>0),
        elapsed_ms INTEGER NOT NULL CHECK(elapsed_ms>=0), event_type TEXT NOT NULL,
        event_json TEXT NOT NULL, payload_hash TEXT NOT NULL,
        PRIMARY KEY(attempt_id,event_id), UNIQUE(attempt_id,sequence_no),
        FOREIGN KEY(attempt_id,project_id,visitor_session_id)
          REFERENCES task_attempts(id,project_id,visitor_session_id) ON DELETE CASCADE)''',
    '''CREATE TABLE attempt_analytics(
        attempt_id TEXT PRIMARY KEY REFERENCES task_attempts(id) ON DELETE CASCADE,
        schema_version TEXT NOT NULL, result_json TEXT NOT NULL, created_at INTEGER NOT NULL)''',
    'CREATE INDEX visitor_sessions_project ON visitor_sessions(project_id)',
    'CREATE INDEX task_attempts_project ON task_attempts(project_id,visitor_session_id)',
    'CREATE INDEX interaction_events_sequence ON interaction_events(attempt_id,sequence_no)',
)


class Database:
    def __init__(self,path): self.path=Path(path)

    def initialize(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        # Examine existing non-empty SQLite files read-only before any write/migration.
        if self.path.exists() and self.path.stat().st_size:
            with sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True) as db:
                if db.execute('PRAGMA application_id').fetchone()[0]!=APP_ID:
                    raise ValueError('Existing database is not a FrictionMap product database')
        with self.connect() as db:
            version=db.execute('PRAGMA user_version').fetchone()[0]
            app_id=db.execute('PRAGMA application_id').fetchone()[0]
            if version==0 and app_id==0:
                db.executescript(f'BEGIN IMMEDIATE;\n{DDL}\nPRAGMA application_id={APP_ID};\nPRAGMA user_version={SCHEMA_VERSION};\nCOMMIT;')
            elif version not in (SCHEMA_VERSION,INGESTION_SCHEMA_VERSION) or app_id!=APP_ID:
                raise ValueError('Unsupported product database schema version')

    def migrate_ingestion_v2(self):
        """Explicit, atomic v1-to-v2 migration; never adopts another SQLite database.

        Back up an existing product database before calling. No research database is
        opened by this method. All DDL and the version marker commit together.
        """
        if not self.path.exists() or not self.path.stat().st_size:
            raise ValueError('Initialize a product database before migration')
        with sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True) as check:
            if check.execute('PRAGMA application_id').fetchone()[0]!=APP_ID:
                raise ValueError('Existing database is not a FrictionMap product database')
        with self.transaction() as db:
            version=db.execute('PRAGMA user_version').fetchone()[0]
            if version==INGESTION_SCHEMA_VERSION:
                return
            if version!=SCHEMA_VERSION or db.execute('PRAGMA application_id').fetchone()[0]!=APP_ID:
                raise ValueError('Unsupported product database schema version')
            for sql in INGESTION_DDL:
                db.execute(sql)
            db.execute(f'PRAGMA user_version={INGESTION_SCHEMA_VERSION}')

    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path,timeout=10,isolation_level=None)
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try: yield db
        finally: db.close()

    @contextmanager
    def transaction(self):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                yield db
                db.execute('COMMIT')
            except BaseException:
                db.execute('ROLLBACK')
                raise
