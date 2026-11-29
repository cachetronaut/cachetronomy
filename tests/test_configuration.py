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


@posix_only
def test_owner_only_refuses_a_symlinked_sidecar_and_leaves_its_target_alone(
    tmp_path, clean_env
):
    target = tmp_path / 'unrelated.txt'
    target.write_text('keep me')
    os.chmod(target, 0o644)
    db = tmp_path / 'cache.db'
    os.symlink(target, tmp_path / 'cache.db-journal')

    with pytest.raises(PermissionError):
        ctr.Cachetronaut(db_path=str(db), owner_only=True)
    assert _mode(target) == 0o644


@posix_only
def test_cli_does_not_open_the_environment_database_when_given_db_path(tmp_path):
    import subprocess

    shared = tmp_path / 'shared.db'
    private = tmp_path / 'private.db'
    env = {
        **{name: value for name, value in os.environ.items() if not name.startswith('CACHE_')},
        'CACHE_OWNER_ONLY': 'true',
        'CACHE_DB_PATH': str(shared),
    }
    subprocess.run(
        [sys.executable, '-m', 'cachetronomy', '--db-path', str(private), 'list-profiles'],
        cwd=tmp_path,
        env=env,
        check=True,
        capture_output=True,
    )

    assert private.exists()
    assert _mode(private) == 0o600
    assert not shared.exists()


@posix_only
def test_owner_only_does_not_release_another_connections_write_lock(tmp_path, clean_env):
    import sqlite3
    import subprocess

    db = tmp_path / 'locked.db'
    ctr.Cachetronaut(db_path=str(db)).shutdown()
    holder = sqlite3.connect(db, isolation_level=None)
    holder.execute('PRAGMA journal_mode = WAL')
    holder.execute('BEGIN IMMEDIATE')
    holder.execute("INSERT INTO cli_config VALUES ('probe', 'x', 'y')")
    try:
        try:
            ctr.Cachetronaut(db_path=str(db), owner_only=True).shutdown()
        except sqlite3.OperationalError:
            pass
        probe = subprocess.run(
            [
                sys.executable,
                '-c',
                'import sqlite3, sys; c = sqlite3.connect(sys.argv[1], timeout=0); '
                'c.execute("BEGIN IMMEDIATE")',
                str(db),
            ],
            capture_output=True,
            text=True,
        )
        assert probe.returncode != 0
        assert 'locked' in probe.stderr
    finally:
        holder.execute('ROLLBACK')
        holder.close()


@posix_only
def test_owner_only_leaves_a_directory_given_as_db_path_untouched(tmp_path, clean_env):
    folder = tmp_path / 'folder'
    folder.mkdir()
    (folder / 'inside.txt').write_text('x')
    os.chmod(folder, 0o755)

    with pytest.raises(IsADirectoryError):
        ctr.Cachetronaut(db_path=str(folder), owner_only=True)
    assert _mode(folder) == 0o755
