import sqlite3, sys, datetime, json
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from adaptive import runtime as rt, telemetry as t
from adaptive.schema import migrate

@pytest.fixture
def db(tmp_path):
    path=tmp_path/'test.sqlite3'
    c=sqlite3.connect(path)
    c.executescript('''CREATE TABLE users(id INTEGER PRIMARY KEY); INSERT INTO users VALUES(1);
    CREATE TABLE cdb_exercises(id INTEGER PRIMARY KEY, starting_fen TEXT, topic TEXT, mate_in INTEGER, readiness TEXT, validation_method TEXT, difficulty INTEGER, answer_uci TEXT,record_id INTEGER);
    INSERT INTO cdb_exercises VALUES(1,'8/8/8/8/8/8/4K3/6k1 w - - 0 1','test',1,'READY','EXACT',1,'[]',2);
    CREATE TABLE exercise_sessions(id TEXT PRIMARY KEY,user_id INTEGER,exercise_id INTEGER,created_at TEXT,finished_at TEXT,finished INTEGER,wrong_attempts INTEGER,hint_count INTEGER,session_type TEXT);
    INSERT INTO exercise_sessions VALUES('s',1,1,'2026-01-01T00:00:00+00:00',NULL,0,0,0,'VERIFIED');''')
    c.commit();migrate(c);migrate(c)
    c.execute('DELETE FROM task_attempts');c.execute('DELETE FROM user_task_exposures');c.commit();c.close()
    return path

def test_atomic_and_replay(db):
    conn=lambda:rt.connect(db)
    with pytest.raises(RuntimeError):
        with t.atomic(conn) as c:
            rt.begin(c,'s')
            with conn() as nested:nested.execute('UPDATE exercise_sessions SET wrong_attempts=1')
            raise RuntimeError('injected failure')
    with conn() as c:
        assert c.execute('SELECT count(*) FROM task_attempts').fetchone()[0]==0
        assert c.execute('SELECT wrong_attempts FROM exercise_sessions').fetchone()[0]==0
    with t.atomic(conn) as c:
        rt.begin(c,'s');t.remember(c,1,'key','move',{'move':'a'}, {'correct':True})
    with conn() as c:
        assert t.cached(c,1,'key','move',{'move':'a'})=={'correct':True}
        with pytest.raises(ValueError):t.cached(c,1,'key','move',{'move':'b'})

def test_exposure_and_verified_completion(db):
    with rt.connect(db) as c:
        t.catalog_exposure(c,1,2,'catalog_solution',True)
        rt.begin(c,'s')
        assert c.execute('SELECT first_exposure FROM task_attempts').fetchone()[0]==0
        rt.event(c,'s','illegal_move',number=1,metadata={'input':'bad'})
        rt.event(c,'s','move_played','e2e3',True,1)
        rt.event(c,'s','correct_move','e2e3',True,1)
        c.execute('UPDATE task_attempts SET illegal_moves_count=1,user_moves_count=1,first_move_correct=1')
        rt.event(c,'s','task_solved');rt.finish(c,'s','solved_clean')
        assert c.execute('SELECT telemetry_complete FROM task_attempts').fetchone()[0]==1
        c.execute("DELETE FROM task_attempt_events WHERE event_type='move_played'")
        rt.verify(c,'s')
        assert c.execute('SELECT telemetry_complete FROM task_attempts').fetchone()[0]==0

def test_activity_visibility_and_timeout(db,monkeypatch):
    with rt.connect(db) as c:
        rt.begin(c,'s')
        base=datetime.datetime.fromisoformat(c.execute('SELECT started_at FROM task_attempts').fetchone()[0])
        for seconds,visible,expected in [(10,False,10),(20,True,0),(30,True,10),(200,True,0)]:
            monkeypatch.setattr(t,'now',lambda s=seconds:(base+datetime.timedelta(seconds=s)).isoformat())
            assert t.activity(c,'s',visible)==pytest.approx(expected)
        assert c.execute('SELECT active_seconds FROM task_attempts').fetchone()[0]==pytest.approx(20)
        monkeypatch.setattr(rt,'now',lambda:(base+datetime.timedelta(seconds=2100)).isoformat())
        rt.expire(c)
        assert c.execute('SELECT status FROM task_attempts').fetchone()[0]=='interrupted'
        assert c.execute("SELECT count(*) FROM task_attempt_events WHERE event_type='task_interrupted'").fetchone()[0]==1
        rt.expire(c)
        assert c.execute("SELECT count(*) FROM task_attempt_events WHERE event_type='task_interrupted'").fetchone()[0]==1

def test_normalized_fen():
    pytest.importorskip('chess')
    assert t.position_key('8/8/8/8/4p3/8/4K3/6k1 w - e6 0 1')==t.position_key('8/8/8/8/4p3/8/4K3/6k1 w - - 5 10')

def test_post_completion_help_does_not_change_result(db):
    with rt.connect(db) as c:
        rt.begin(c,'s')
        rt.event(c,'s','task_abandoned',metadata={'reason':'user'})
        rt.finish(c,'s','abandoned')
        rt.event(c,'s','stockfish_play_from',metadata={'game_id':99},after_completion=True)
        rt.verify(c,'s')
        r=c.execute('SELECT status,stockfish_used,telemetry_complete FROM task_attempts').fetchone()
        assert tuple(r)==('abandoned',0,1)
        assert json.loads(c.execute("SELECT metadata_json FROM task_attempt_events WHERE event_type='stockfish_play_from'").fetchone()[0])['phase']=='post_completion'

def test_disk_atomic_no_permanent_changes(tmp_path,monkeypatch):
    import hashlib
    source=Path(__file__).resolve().parents[1]/'data/agentchess.sqlite3'
    path=tmp_path/'real.sqlite3'
    with sqlite3.connect(source) as src,sqlite3.connect(path) as dst:src.backup(dst)
    with sqlite3.connect(path) as c:
        migrate(c);uid=c.execute('SELECT id FROM users LIMIT 1').fetchone()[0]
    before=hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setenv('AGENTCHESS_TEMP_STORAGE','sqlite_disk')
    monkeypatch.setenv('AGENTCHESS_TEMP_DB',str(tmp_path/'runtime'/'free.sqlite3'))
    ctx=rt.workspace.set(rt.temporary(path,uid))
    try:
        def connect():return rt.connect(path)
        with t.atomic(connect):
            with connect() as c:c.execute('INSERT INTO attempts(user_id,move) VALUES(?,?)',(uid,'local'))
        with pytest.raises(RuntimeError):
            with t.atomic(connect):
                with connect() as c:c.execute('INSERT INTO attempts(user_id,move) VALUES(?,?)',(uid,'rollback'))
                raise RuntimeError('test')
        with connect() as c:
            assert c.execute('SELECT move FROM attempts').fetchall()[0][0]=='local'
            assert c.execute('SELECT count(*) FROM attempts').fetchone()[0]==1
    finally:rt.workspace.reset(ctx);rt.clear(uid);rt.shutdown()
    assert hashlib.sha256(path.read_bytes()).hexdigest()==before
