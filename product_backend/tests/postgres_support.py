"""Opt-in actual PostgreSQL fixtures; only fresh, uniquely named local databases."""
import os
from dataclasses import dataclass
from urllib.parse import urlsplit,urlunsplit
from uuid import uuid4
import pytest

psycopg=pytest.importorskip('psycopg')
from psycopg import sql
from product_backend.postgres_store import PostgresDatabase,initialize_schema


@dataclass
class Case:
    owner: str
    runtime: str
    role: str
    def store(self): return PostgresDatabase(self.runtime)


@pytest.fixture
def pg_case():
    base=os.environ.get('FRICTIONMAP_TEST_POSTGRES_URL')
    if not base: pytest.skip('Set the explicit disposable local PostgreSQL test URI')
    parsed=urlsplit(base)
    if parsed.hostname not in ('127.0.0.1','localhost','::1') or os.environ.get('FRICTIONMAP_TEST_POSTGRES_DISPOSABLE')!='1':
        pytest.fail('PostgreSQL tests require an explicitly disposable loopback server')
    name='fm_d143_'+uuid4().hex
    role=name+'_runtime'
    owner=urlunsplit(parsed._replace(path='/'+name))
    # Only these fixture-local trust-authenticated roles are passwordless.
    runtime=urlunsplit(parsed._replace(netloc=role+'@'+parsed.netloc.split('@',1)[-1],path='/'+name))
    with psycopg.connect(base,autocommit=True) as admin:
        admin.execute(sql.SQL('CREATE ROLE {} LOGIN').format(sql.Identifier(role)))
        admin.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
    try:
        yield Case(owner,runtime,role)
    finally:
        # Identifiers are generated here; no existing database is selected/reset.
        assert name.startswith('fm_d143_') and len(name)==40
        with psycopg.connect(base,autocommit=True) as admin:
            admin.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(name)))
            admin.execute(sql.SQL('DROP ROLE {}').format(sql.Identifier(role)))


def initialized(case):
    initialize_schema(case.owner,runtime_role=case.role)
    store=case.store();store.initialize()
    return store
