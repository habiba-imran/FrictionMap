"""Explicit product-store selection and small, shared storage operations.

Only qmark value binding is adapted for PostgreSQL; no SQL dialect is guessed.
SQLite's original store and its public testing interfaces remain intact.
"""
from contextlib import contextmanager
import sqlite3
from .database import Database

IntegrityError = sqlite3.IntegrityError


class DatabaseUnavailable(RuntimeError):
    def __init__(self):
        super().__init__('Product database unavailable')


class StorageCompatibilityError(RuntimeError):
    def __init__(self):
        super().__init__('Unsupported product storage operation')


def create_store(settings):
    if settings.database_engine == 'sqlite':
        return Database(settings.database)
    from .postgres_store import PostgresDatabase
    return PostgresDatabase(settings.database_url)


def schema_version(db):
    if getattr(db, 'postgres', False):
        return db.schema_version()
    return db.execute('PRAGMA user_version').fetchone()[0]


@contextmanager
def read_snapshot(db):
    # PostgreSQL connect() already provides REPEATABLE READ READ ONLY.
    if getattr(db, 'postgres', False):
        yield db
    else:
        db.execute('BEGIN')
        try:
            yield db
        finally:
            db.execute('ROLLBACK')


@contextmanager
def savepoint(db):
    db.execute('SAVEPOINT analytics_work')
    try:
        yield
    except BaseException:
        db.execute('ROLLBACK TO SAVEPOINT analytics_work')
        db.execute('RELEASE SAVEPOINT analytics_work')
        raise
    else:
        db.execute('RELEASE SAVEPOINT analytics_work')


def upsert_analytics(db, values):
    db.execute('''INSERT INTO attempt_analytics(attempt_id,schema_version,result_json,created_at)
        VALUES (?,?,?,?) ON CONFLICT(attempt_id) DO UPDATE SET
        schema_version=excluded.schema_version,result_json=excluded.result_json,created_at=excluded.created_at''', values)
