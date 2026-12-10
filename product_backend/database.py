"""Versioned SQLite product store; never adopts an unrelated existing database."""
from contextlib import contextmanager
import sqlite3
from pathlib import Path

APP_ID=0x464D5031
SCHEMA_VERSION=1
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
            elif version!=SCHEMA_VERSION or app_id!=APP_ID:
                raise ValueError('Unsupported product database schema version')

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
