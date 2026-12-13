"""SQLite policy, ownership, and HTTP-access-log regressions; no chess engine needed."""
import logging
import sqlite3
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from adaptive import statistics_ui as ui, runtime as rt, telemetry as tel
from adaptive.schema import migrate

@pytest.fixture
def stats_db(tmp_path):
    path=tmp_path/'stats.sqlite3'
    with sqlite3.connect(path) as c:
        c.executescript('''CREATE TABLE users(id INTEGER PRIMARY KEY); INSERT INTO users VALUES(1),(2);
        CREATE TABLE cdb_exercises(id INTEGER PRIMARY KEY,starting_fen TEXT,topic TEXT,mate_in INTEGER,readiness TEXT,validation_method TEXT,difficulty INTEGER,answer_uci TEXT,record_id INTEGER);
        INSERT INTO cdb_exercises VALUES(1,'8/8/8/8/8/8/4K3/6k1 w - - 0 1','test',1,'READY','EXACT',1,'[]',2);
        CREATE TABLE exercise_sessions(id TEXT PRIMARY KEY,user_id INTEGER,exercise_id INTEGER,created_at TEXT,finished_at TEXT,finished INTEGER,wrong_attempts INTEGER,hint_count INTEGER,session_type TEXT);
        INSERT INTO exercise_sessions VALUES('one',1,1,'2026-01-01T00:00:00+00:00',NULL,0,0,0,'VERIFIED'),('two',2,1,'2026-01-01T00:00:00+00:00',NULL,0,0,0,'VERIFIED');''')
        c.commit();migrate(c);c.execute('DELETE FROM task_attempts');c.execute('DELETE FROM user_task_exposures')
    with rt.connect(path) as c:
        rt.begin(c,'one');rt.begin(c,'two')
    return path

@pytest.mark.parametrize('status,finished,expected',[('started',0,'count'),('solution_revealed',0,'study'),('abandoned',0,'restart'),('interrupted',0,'restart'),('solved_clean',1,'restart'),('started',1,'restart')])
def test_hint_policy_does_not_mutate_closed_or_open_sessions(stats_db,status,finished,expected):
    with rt.connect(stats_db) as c:
        c.execute('UPDATE task_attempts SET status=? WHERE session_id=?',(status,'one'))
        c.execute('UPDATE exercise_sessions SET finished=?,hint_count=3 WHERE id=?',(finished,'one'))
        before=c.total_changes
        assert ui.hint_policy(c,1,'one',True)==(expected,status,3)
        assert c.total_changes==before
        with pytest.raises(LookupError):ui.hint_policy(c,2,'one',True)

def test_free_hint_policy_does_not_read_telemetry():
    with sqlite3.connect(':memory:') as c:
        c.execute('CREATE TABLE exercise_sessions(id TEXT,user_id INTEGER,finished INTEGER,hint_count INTEGER)')
        c.execute("INSERT INTO exercise_sessions VALUES('free',1,0,2)")
        assert ui.hint_policy(c,1,'free',False)==('count',None,2)

def test_exposures_and_export_are_personal_read_only(stats_db):
    with rt.connect(stats_db) as c:
        fp=c.execute('SELECT task_fingerprint FROM exercise_fingerprints').fetchone()[0]
        c.execute('INSERT INTO exercise_fingerprint_aliases VALUES(?,?)',('old-alias',fp))
        tel.exposure(c,1,'old-alias','catalog_solution',True)
        tel.exposure(c,2,'private-other','catalog_position')
        before=c.total_changes
        result=ui.exposures_for_task(c,1,1)
        assert {r['match_type'] for r in result['exposures']}=={'direct','legacy_alias'}
        assert all(r['user_id']==1 for r in result['exposures'])
        assert ui.exposures_for_task(c,1,999) is None
        rows=ui.all_exposures(c,1)
        assert all(r['user_id']==1 for r in rows)
        assert next(r for r in rows if r['task_fingerprint']=='old-alias')['alias_exercise_ids']==[1]
        export=ui.export_personal(c,1)
        assert set(export)=={'attempts','events','progress','exposures'}
        for k in ('attempts','progress','exposures'):assert all(r['user_id']==1 for r in export[k])
        assert {r['attempt_id'] for r in export['events']}=={r['id'] for r in export['attempts']}
        assert c.total_changes==before

def test_uvicorn_query_log_redaction():
    record=logging.LogRecord('uvicorn.access',logging.INFO,'',0,'%s - "%s %s HTTP/%s" %d',('127.0.0.1','GET','/api/position/status?fen=SECRET','1.1',200),None)
    assert ui.NoQueryAccessLog().filter(record)
    assert 'SECRET' not in record.getMessage()
    assert 'GET /api/position/status HTTP/1.1' in record.getMessage()


def test_terminal_activity_never_updates_finished_attempt(stats_db):
    with rt.connect(stats_db) as c:
        rt.event(c,'one','task_interrupted',metadata={'reason':'timeout'})
        rt.finish(c,'one','interrupted')
        before=c.total_changes
        row=dict(c.execute("SELECT * FROM task_attempts WHERE session_id='one'").fetchone())
        assert tel.activity(c,'one',True,True)==0
        assert c.total_changes==before
        assert dict(c.execute("SELECT * FROM task_attempts WHERE session_id='one'").fetchone())==row
