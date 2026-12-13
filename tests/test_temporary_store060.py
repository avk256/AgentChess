"""Regression tests for the minimal disk/RAM storage. No chess dependency."""
import os
import sqlite3
import sys
from pathlib import Path
from contextlib import closing, contextmanager
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from adaptive import runtime
from adaptive.temporary_store import (TemporaryStore, Settings, ACTIVITY_TABLES,
                                      APP_ID)


@pytest.fixture
def permanent(tmp_path):
    db = tmp_path / 'permanent.sqlite3'
    with closing(sqlite3.connect(db)) as c, c:
        c.executescript('''
        CREATE TABLE users(id INTEGER PRIMARY KEY, token TEXT);
        INSERT INTO users VALUES(1,'private-token'),(2,'private-token2');
        CREATE TABLE cdb_sources(id INTEGER PRIMARY KEY, filename TEXT);
        INSERT INTO cdb_sources VALUES(1,'example.cdb');
        CREATE TABLE cdb_records(id INTEGER PRIMARY KEY, source_id INTEGER, mainline_json TEXT);
        INSERT INTO cdb_records VALUES(10,1,'["e2e4"]');
        CREATE TABLE cdb_exercises(id INTEGER PRIMARY KEY, record_id INTEGER, starting_fen TEXT);
        INSERT INTO cdb_exercises VALUES(20,10,'example-fen');
        CREATE TABLE task_attempts(id INTEGER PRIMARY KEY, user_id INTEGER);
        INSERT INTO task_attempts VALUES(1,1);
        CREATE TABLE attempts(id INTEGER PRIMARY KEY, user_id INTEGER, move TEXT);
        INSERT INTO attempts VALUES(1,1,'legacy');
        CREATE TABLE exercise_sessions(id TEXT PRIMARY KEY,user_id INTEGER);
        INSERT INTO exercise_sessions VALUES('legacy',1);
        CREATE TABLE games(id INTEGER PRIMARY KEY,user_id INTEGER);
        INSERT INTO games VALUES(1,1);
        CREATE TABLE stockfish_solutions(id INTEGER PRIMARY KEY,user_id INTEGER);
        INSERT INTO stockfish_solutions VALUES(1,1);
        CREATE TABLE user_task_progress(id INTEGER PRIMARY KEY,user_id INTEGER);
        CREATE TABLE user_task_exposures(id INTEGER PRIMARY KEY,user_id INTEGER);
        CREATE TABLE task_attempt_events(id INTEGER PRIMARY KEY,attempt_id INTEGER);
        ''')
    return db


@pytest.fixture(params=['sqlite_disk', 'memory'])
def store(request, permanent, tmp_path):
    s = TemporaryStore(permanent, Settings(request.param, tmp_path / 'private' / 'free.sqlite3', 1800, 60))
    try:
        yield s
    finally:
        s.close()


@contextmanager
def routed(store, uid=1):
    token = runtime.workspace.set(store.acquire(uid))
    try:
        yield
    finally:
        runtime.workspace.reset(token)


def populate(c, uid, sid):
    c.execute('INSERT INTO exercise_sessions(id,user_id,exercise_id,current_fen,created_at) VALUES(?,?,?,?,?)', (sid, uid, 20, 'example-fen', 'now'))
    c.execute('INSERT INTO attempts(user_id,record_id,move) VALUES(?,?,?)', (uid, 10, 'e2e4'))
    c.execute('INSERT INTO games(user_id,fen,start_fen,moves,skill,status,created) VALUES(?,?,?,?,?,?,?)', (uid, 'fen', 'fen', '[]', 4, 'active', 'now'))
    c.execute('INSERT INTO stockfish_solutions(user_id,exercise_id,start_fen,moves,status,max_plies,think_time,created) VALUES(?,?,?,?,?,?,?,?)', (uid, 20, 'fen', '[]', 'max_plies_reached', 24, .12, 'now'))


def test_minimal_schema_and_no_permanent_changes(permanent, store):
    before = permanent.read_bytes()
    with routed(store), runtime.connect(permanent) as c:
        for t in ACTIVITY_TABLES:
            assert c.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] == 0
        populate(c, 1, 'free')
        c.execute("UPDATE exercise_sessions SET hint_count=1,wrong_attempts=2,finished=1 WHERE id=? AND user_id=?", ('free',1))
        r = c.execute('''SELECT s.hint_count,s.wrong_attempts,s.finished,e.starting_fen,r.mainline_json,src.filename
            FROM exercise_sessions s JOIN cdb_exercises e ON e.id=s.exercise_id
            JOIN cdb_records r ON r.id=e.record_id JOIN cdb_sources src ON src.id=r.source_id
            WHERE s.id=? AND s.user_id=?''', ('free',1)).fetchone()
        assert tuple(r) == (1,2,1,'example-fen','["e2e4"]','example.cdb')
    assert permanent.read_bytes() == before
    tables = {r[0] for r in store.anchor.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert tables == set(ACTIVITY_TABLES)
    if store.path:
        assert store.path.stat().st_size < 128*1024
        assert store.path.stat().st_mode & 0o777 == 0o600
        assert store.path.parent.stat().st_mode & 0o777 == 0o700
        with closing(sqlite3.connect(store.path)) as c:
            assert c.execute('SELECT COUNT(*) FROM games').fetchone()[0] == 1
            assert c.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'


@pytest.mark.parametrize('sql', [
    'SELECT token FROM users', 'SELECT * FROM catalog.attempts',
    'SELECT * FROM catalog.task_attempts', 'UPDATE cdb_exercises SET starting_fen="bad"',
    'DELETE FROM catalog.attempts', 'INSERT INTO task_attempts VALUES(2,1)',
    'UPDATE catalog.users SET token=NULL', 'DROP TABLE games', 'PRAGMA writable_schema=1',
    'DETACH DATABASE catalog', 'ATTACH DATABASE ":memory:" AS other',
])
def test_authorizer(permanent, store, sql):
    before = permanent.read_bytes()
    with routed(store), runtime.connect(permanent) as c:
        with pytest.raises(sqlite3.DatabaseError):
            c.execute(sql)
    assert permanent.read_bytes() == before


def test_owner_scoped_cleanup_and_replay(permanent, store):
    h1, h2 = store.acquire(1), store.acquire(2)
    with store.connect(h1) as c: populate(c, 1, 'one')
    with store.connect(h2) as c: populate(c, 2, 'two')
    with store.connect(h1) as c:
        c.execute('INSERT INTO exercise_sessions(id,user_id,exercise_id,current_fen,created_at) VALUES(?,?,?,?,?)', ('replacement',1,20,'fen','now'))
    store.clear_exercise(1, 'replacement')
    with store.connect(h2) as c:
        assert c.execute('SELECT id FROM exercise_sessions WHERE user_id=1').fetchone()[0] == 'replacement'
        assert c.execute('SELECT id FROM exercise_sessions WHERE user_id=2').fetchone()[0] == 'two'
        assert c.execute('SELECT count(*) FROM attempts WHERE user_id=2').fetchone()[0] == 1
    store.clear(1)
    with pytest.raises(RuntimeError, match='expired'): store.connect(h1)
    with store.connect(h2) as c:
        for table in ACTIVITY_TABLES:
            assert c.execute('SELECT COUNT(*) FROM '+table+' WHERE user_id=1').fetchone()[0] == 0
            assert c.execute('SELECT COUNT(*) FROM '+table+' WHERE user_id=2').fetchone()[0] == 1
    assert store.acquire(1).generation != h1.generation


def test_ttl(permanent, store, monkeypatch):
    import adaptive.temporary_store as mod
    monkeypatch.setattr(mod.time, 'monotonic', lambda: 100.)
    h1 = store.acquire(1)
    with store.connect(h1) as c: populate(c, 1, 'one')
    monkeypatch.setattr(mod.time, 'monotonic', lambda: 1000.)
    h2 = store.acquire(2)
    with store.connect(h2) as c: populate(c, 2, 'two')
    monkeypatch.setattr(mod.time, 'monotonic', lambda: 1900.)
    store.expire()
    with pytest.raises(RuntimeError): store.connect(h1)
    with store.connect(h2) as c:
        assert c.execute('SELECT id FROM exercise_sessions').fetchone()[0] == 'two'


def test_disk_restart_and_exclusive_worker(permanent, tmp_path):
    path = tmp_path / 'private' / 'free.sqlite3'
    settings = Settings('sqlite_disk', path)
    s = TemporaryStore(permanent, settings)
    try:
        with s.connect(s.acquire(1)) as c: populate(c, 1, 'old')
        with pytest.raises(RuntimeError, match='another process'):
            TemporaryStore(permanent, settings)
    finally:
        s.close()
    assert not path.exists()
    # Model a stale, correctly tagged file left after abrupt termination.
    with closing(sqlite3.connect(path)) as c, c:
        c.execute(f'PRAGMA application_id={APP_ID}')
        c.execute('CREATE TABLE old_state(secret TEXT)')
        c.execute("INSERT INTO old_state VALUES('temporary')")
    s = TemporaryStore(permanent, settings)
    try:
        assert s.anchor.execute('SELECT COUNT(*) FROM exercise_sessions').fetchone()[0] == 0
        assert s.anchor.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='old_state'").fetchone()[0] == 0
    finally: s.close()


def test_reject_primary_and_unrelated_db(permanent, tmp_path):
    before = permanent.read_bytes()
    with pytest.raises(ValueError): TemporaryStore(permanent, Settings('sqlite_disk', permanent))
    private = tmp_path/'private'; private.mkdir(mode=0o700)
    unrelated = private/'unrelated.sqlite3'
    with closing(sqlite3.connect(unrelated)) as c, c:
        c.execute('CREATE TABLE important(data TEXT)')
        c.execute("INSERT INTO important VALUES('keep')")
    original = unrelated.read_bytes()
    with pytest.raises(ValueError, match='unrelated'): TemporaryStore(permanent, Settings('sqlite_disk', unrelated))
    assert unrelated.read_bytes() == original
    assert permanent.read_bytes() == before
