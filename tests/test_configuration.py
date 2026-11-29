'''Configuration sources and database file permissions.'''
import os
import stat
import sys

import pytest

import cachetronomy.core.cache.cachetronaut as ctr

posix_only = pytest.mark.skipif(sys.platform == 'win32', reason='POSIX file modes')


def _mode(path) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


@pytest.fixture
def clean_env(monkeypatch):
    for name in list(os.environ):
        if name.upper().startswith('CACHE_'):
            monkeypatch.delenv(name)


def test_dotenv_in_working_directory_is_ignored_by_default(tmp_path, monkeypatch, clean_env):
    elsewhere = tmp_path / 'elsewhere.db'
    (tmp_path / '.env').write_text(f'CACHE_DB_PATH={elsewhere}\n')
    monkeypatch.chdir(tmp_path)

    cache = ctr.Cachetronaut()
    try:
        assert cache.db_path == str((tmp_path / 'cachetronomy.db').resolve())
        assert not elsewhere.exists()
    finally:
        cache.shutdown()


def test_dotenv_is_read_when_passed_explicitly(tmp_path, clean_env):
    chosen = tmp_path / 'chosen.db'
    env_file = tmp_path / 'cache.env'
    env_file.write_text(f'CACHE_DB_PATH={chosen}\n')

    cache = ctr.Cachetronaut(env_file=env_file)
    try:
        assert cache.db_path == str(chosen.resolve())
        assert chosen.exists()
    finally:
        cache.shutdown()


def test_explicit_db_path_wins_over_env_file(tmp_path, clean_env):
    env_file = tmp_path / 'cache.env'
    env_file.write_text(f'CACHE_DB_PATH={tmp_path / "from-env.db"}\n')

    cache = ctr.Cachetronaut(db_path=str(tmp_path / 'explicit.db'), env_file=env_file)
    try:
        assert cache.db_path == str((tmp_path / 'explicit.db').resolve())
    finally:
        cache.shutdown()


@posix_only
def test_owner_only_creates_database_directory_and_sidecars_for_owner(tmp_path, clean_env):
    db = tmp_path / 'private' / 'cache.db'

    cache = ctr.Cachetronaut(db_path=str(db), owner_only=True)
    try:
        cache.set('key', {'value': 1})
        assert cache.get('key') == {'value': 1}
        sidecars = [path for path in db.parent.iterdir() if path != db]
        assert sidecars
        assert _mode(db) == 0o600
        assert all(_mode(path) == 0o600 for path in sidecars)
        assert _mode(db.parent) == 0o700
    finally:
        cache.shutdown()


@posix_only
def test_owner_only_tightens_an_existing_database(tmp_path, clean_env):
    db = tmp_path / 'shared.db'
    ctr.Cachetronaut(db_path=str(db)).shutdown()
    os.chmod(db, 0o644)

    cache = ctr.Cachetronaut(db_path=str(db), owner_only=True)
    try:
        assert _mode(db) == 0o600
    finally:
        cache.shutdown()


@posix_only
def test_owner_only_can_come_from_the_environment(tmp_path, monkeypatch, clean_env):
    monkeypatch.setenv('CACHE_OWNER_ONLY', 'true')
    db = tmp_path / 'env-private.db'

    cache = ctr.Cachetronaut(db_path=str(db))
    try:
        assert cache.owner_only is True
        assert _mode(db) == 0o600
    finally:
        cache.shutdown()


@posix_only
def test_default_database_keeps_umask_permissions(tmp_path, clean_env):
    db = tmp_path / 'default.db'
    previous = os.umask(0o022)
    try:
        cache = ctr.Cachetronaut(db_path=str(db))
    finally:
        os.umask(previous)
    try:
        assert cache.owner_only is False
        assert _mode(db) == 0o644
    finally:
        cache.shutdown()
