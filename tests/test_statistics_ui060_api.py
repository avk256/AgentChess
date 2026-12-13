"""Run these tests in the real AgentChess Conda environment (Stockfish double)."""
import json
import sqlite3
from test_adaptive_disk_api import client, checked, snapshot
from test_adaptive_telemetry2_api import fixture_task


def test_hint_count_replay_solution_and_terminal_heartbeat(client):
    c,db,app=client;eid,fen,answers,rid=fixture_task(db)
    task=checked(c.post('/api/exercises/start',json={'exercise_id':eid}));sid,aid=task['session_id'],task['attempt_id']
    hint={'session_id':sid,'request_id':'ui-hint-1'}
    first=checked(c.post('/api/exercises/hint',json=hint))
    assert first['hint_counted'] and first['session_hint_count']==1
    assert checked(c.post('/api/exercises/hint',json=hint))==first
    row=checked(c.get(f'/api/adaptive/attempts/{aid}'));assert row['hints_count']==1
    checked(c.get(f'/api/exercises/{sid}/tree'))
    before=checked(c.get(f'/api/adaptive/attempts/{aid}'));assert before['status']=='solution_revealed'
    study=checked(c.post('/api/exercises/hint',json={'session_id':sid,'request_id':'ui-hint-2'}))
    assert not study['hint_counted'] and not study['restart_required'] and study['session_hint_count']==1
    assert checked(c.get(f'/api/adaptive/attempts/{aid}'))==before
    events=checked(c.get(f'/api/adaptive/attempts/{aid}/events'))
    assert json.loads([e for e in events if e['event_type']=='hint_requested'][-1]['metadata_json'])['phase']=='post_completion'
    before_tables=snapshot(db)
    assert checked(c.post(f'/api/adaptive/attempts/{aid}/heartbeat',json={'request_id':'closed-ui-heartbeat','visible':True}))==before
    assert snapshot(db)==before_tables


def test_interrupted_hint_restart_and_local_stats_routes(client):
    c,db,app=client;eid,fen,answers,rid=fixture_task(db)
    task=checked(c.post('/api/exercises/start',json={'exercise_id':eid}));sid,aid=task['session_id'],task['attempt_id']
    with sqlite3.connect(db) as d:d.execute("UPDATE task_attempts SET last_activity_at='2020-01-01T00:00:00+00:00' WHERE id=?",(aid,))
    with app.conn() as d:app.adaptive.expire(d)
    before=snapshot(db)
    result=checked(c.post('/api/exercises/hint',json={'session_id':sid,'request_id':'expired-hint'}))
    assert result['restart_required'] and not result['hint_counted'] and result['attempt_status']=='interrupted'
    assert snapshot(db)==before
    assert checked(c.get(f'/api/adaptive/tasks/{eid}/exposures'))['exposures']
    assert checked(c.get('/api/adaptive/exposures'))
    assert checked(c.get('/api/adaptive/history/export'))['progress']
    assert checked(c.post('/api/position/status',json={'fen':fen}))==checked(c.get('/api/position/status',params={'fen':fen}))
    new=checked(c.post('/api/exercises/reset-current',json={'session_id':sid}))
    assert new['attempt_id']!=aid
    assert checked(c.post('/api/exercises/hint',json={'session_id':new['session_id']}))['hint_counted']
    assert checked(c.get(f'/api/adaptive/attempts/{aid}'))['hints_count']==0


def test_untracked_hint_does_not_write_learning_data(client):
    c,db,app=client;eid,*_=fixture_task(db)
    checked(c.patch('/api/settings/training',json={'statistics_enabled':False}));before=snapshot(db)
    task=checked(c.post('/api/exercises/start',json={'exercise_id':eid}));assert task['attempt_id'] is None
    r=checked(c.post('/api/exercises/hint',json={'session_id':task['session_id']}))
    assert not r['hint_counted'] and r['session_hint_count']==1
    assert snapshot(db)==before
