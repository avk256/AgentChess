"""Real FastAPI routes with the existing isolated test fixture and deterministic engine doubles."""
import json,sqlite3
from test_adaptive_disk_api import client,checked,snapshot,chess


def fixture_task(db):
    with sqlite3.connect(db) as d:
        return d.execute("SELECT id,starting_fen,answer_uci,record_id FROM cdb_exercises WHERE validation_method='EXACT_MATE_IN_ONE' AND topic='мат' AND readiness='READY' LIMIT 1").fetchone()

def test_catalog_move_replay_reset_and_stockfish(client):
    c,db,app=client;eid,fen,answers,rid=fixture_task(db)
    response=checked(c.get(f'/api/catalog/{rid}?request_id=position1'))
    assert checked(c.get(f'/api/catalog/{rid}?request_id=position1'))==response
    task=checked(c.post('/api/exercises/start',json={'exercise_id':eid,'request_id':'start1'}))
    assert checked(c.post('/api/exercises/start',json={'exercise_id':eid,'request_id':'start1'}))==task
    aid=task['attempt_id'];sid=task['session_id']
    assert checked(c.get(f'/api/adaptive/attempts/{aid}'))['first_exposure']==0
    payload={'session_id':sid,'move':'a1a1','request_id':'illegal1'}
    assert c.post('/api/exercises/attempt',json=payload).status_code==422
    assert c.post('/api/exercises/attempt',json=payload).status_code==422
    hint={'session_id':sid,'request_id':'hint1'}
    assert checked(c.post('/api/exercises/hint',json=hint))==checked(c.post('/api/exercises/hint',json=hint))
    move={'session_id':sid,'move':json.loads(answers)[0],'request_id':'move1'}
    result=checked(c.post('/api/exercises/attempt',json=move));assert result['finished']
    assert checked(c.post('/api/exercises/attempt',json=move))==result
    r=checked(c.get(f'/api/adaptive/attempts/{aid}'))
    assert (r['status'],r['illegal_moves_count'],r['hints_count'],r['user_moves_count'],r['telemetry_complete'])==('solved_assisted',1,1,1,1)
    ev=checked(c.get(f'/api/adaptive/attempts/{aid}/events'))
    assert next(e for e in ev if e['event_type']=='move_played')['move_number']==chess.Board(fen).fullmove_number
    reset={'session_id':sid,'request_id':'reset1'}
    next_task=checked(c.post('/api/exercises/reset-current',json=reset))
    assert checked(c.post('/api/exercises/reset-current',json=reset))==next_task
    game={'session_id':next_task['session_id'],'skill':4,'request_id':'game1'}
    game_result=checked(c.post('/api/games/from-exercise',json=game))
    assert checked(c.post('/api/games/from-exercise',json=game))==game_result
    r=checked(c.get('/api/adaptive/attempts/'+str(next_task['attempt_id'])))
    assert r['status']=='abandoned' and r['stockfish_used']==1

def test_atomic_move_failure_rolls_back(client,monkeypatch):
    c,db,app=client;eid,fen,answers,rid=fixture_task(db)
    task=checked(c.post('/api/exercises/start',json={'exercise_id':eid}))
    before=snapshot(db)
    original=app.adaptive.event
    def fail(c,sid,kind,*args,**kwargs):
        if kind=='correct_move':raise RuntimeError('Injected failure')
        return original(c,sid,kind,*args,**kwargs)
    monkeypatch.setattr(app.adaptive,'event',fail)
    response=c.post('/api/exercises/attempt',json={'session_id':task['session_id'],'move':json.loads(answers)[0],'request_id':'fail1'})
    assert response.status_code==409
    assert snapshot(db)==before
