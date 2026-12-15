"""Explicit, fail-closed SQLite preparation for a future hosted demo.

This helper is deliberately not connected to the local server entry point. A
hosted entry point must call it before accepting traffic and must verify its
proxy, static assets and model separately.
"""
from pathlib import Path
import os
import sqlite3

from .database import APP_ID, DDL, INGESTION_DDL, INGESTION_SCHEMA_VERSION
from .config import Settings


def prepare_store(path, *, mode, persistent_mount=None):
    """Create only a new schema-v2 store, or verify an existing v2 store.

    Temporary storage is an explicit choice. Persistent mode requires a real
    mount point and never falls back to a local directory. Neither mode adopts
    an unmarked SQLite file or upgrades an existing database.
    """
    path = Path(path).resolve()
    # Retain the application's existing protections for study, data and
    # artifact directories even when this helper is invoked independently.
    Settings(database=path)
    if path.suffix.lower() not in ('.sqlite', '.db'):
        raise ValueError('A SQLite database filename is required')
    if mode not in ('temporary', 'persistent'):
        raise ValueError('Choose temporary or persistent storage explicitly')
    if mode == 'persistent':
        if persistent_mount is None:
            raise ValueError('Persistent mode requires a mounted directory')
        mount = Path(persistent_mount).resolve()
        if not os.path.ismount(mount) or path.parent != mount:
            raise ValueError('Persistent database must be directly on the mounted directory')
    elif persistent_mount is not None:
        raise ValueError('Temporary mode cannot specify a persistent mount')
    if not path.parent.is_dir():
        raise ValueError('Database directory does not exist')

    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        pass
    else:
        os.close(fd)
        statements = ';\n'.join(INGESTION_DDL)
        with sqlite3.connect(path, isolation_level=None) as db:
            db.executescript(f'BEGIN IMMEDIATE;\n{DDL}\n{statements};\n'
                             f'PRAGMA application_id={APP_ID};\n'
                             f'PRAGMA user_version={INGESTION_SCHEMA_VERSION};\nCOMMIT;')

    # Read-only verification ensures incompatible or damaged files are not
    # repaired, migrated, replaced or reset by a restart.
    with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as db:
        if db.execute('PRAGMA application_id').fetchone()[0] != APP_ID:
            raise ValueError('Existing database is not a FrictionMap product database')
        if db.execute('PRAGMA user_version').fetchone()[0] != INGESTION_SCHEMA_VERSION:
            raise ValueError('Existing database has an unsupported schema')
        if db.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise ValueError('Existing database failed integrity verification')
        if db.execute('PRAGMA foreign_key_check').fetchone() is not None:
            raise ValueError('Existing database failed foreign key verification')
    return path
