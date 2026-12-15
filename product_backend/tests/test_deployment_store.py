"""Isolated checks for explicit demo storage; no historical data are opened."""
import sqlite3

import pytest

from product_backend.database import APP_ID, Database
from product_backend.deployment_store import prepare_store
from product_backend.config import ROOT


def test_fresh_v2_and_restart_preserves_records(tmp_path):
    path = tmp_path / 'demo.sqlite'
    prepare_store(path, mode='temporary')
    with sqlite3.connect(path) as db:
        assert db.execute('PRAGMA application_id').fetchone()[0] == APP_ID
        assert db.execute('PRAGMA user_version').fetchone()[0] == 2
        db.execute("INSERT INTO developers VALUES ('one','demo@example.invalid','hash',0,'active')")
    prepare_store(path, mode='temporary')
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT count(*) FROM developers').fetchone()[0] == 1


def test_existing_foreign_and_old_databases_are_never_changed(tmp_path):
    foreign = tmp_path / 'foreign.sqlite'
    with sqlite3.connect(foreign) as db:
        db.execute('CREATE TABLE keep_me (value TEXT)')
    before = foreign.read_bytes()
    with pytest.raises(ValueError, match='not a FrictionMap'):
        prepare_store(foreign, mode='temporary')
    assert foreign.read_bytes() == before
    old = tmp_path / 'old.sqlite'
    Database(old).initialize()
    before = old.read_bytes()
    with pytest.raises(ValueError, match='unsupported schema'):
        prepare_store(old, mode='temporary')
    assert old.read_bytes() == before


def test_modes_fail_closed_without_an_actual_mount(tmp_path):
    path = tmp_path / 'demo.sqlite'
    with pytest.raises(ValueError, match='explicitly'):
        prepare_store(path, mode='')
    with pytest.raises(ValueError, match='mounted'):
        prepare_store(path, mode='persistent', persistent_mount=tmp_path)
    assert not path.exists()
    with pytest.raises(ValueError, match='cannot specify'):
        prepare_store(path, mode='temporary', persistent_mount=tmp_path)
    assert not path.exists()


def test_explicit_persistent_mount_with_isolated_fixture(tmp_path, monkeypatch):
    monkeypatch.setattr('product_backend.deployment_store.os.path.ismount', lambda p: p == tmp_path)
    path = tmp_path / 'demo.sqlite'
    prepare_store(path, mode='persistent', persistent_mount=tmp_path)
    assert path.exists()
    with pytest.raises(ValueError, match='directly'):
        prepare_store(tmp_path / 'nested' / 'demo.sqlite', mode='persistent', persistent_mount=tmp_path)


def test_protected_study_database_path_is_rejected():
    with pytest.raises(ValueError, match='protected'):
        prepare_store(ROOT / 'demo_website/data/study.sqlite', mode='temporary')
