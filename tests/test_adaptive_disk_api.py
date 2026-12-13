"""FastAPI integration tests, runnable in the AgentChess conda environment.
Stockfish responses are deterministic doubles here; real engine smoke test below.
"""
import json
import sqlite3
import sys
from pathlib import Path
import pytest
chess=pytest.importorskip('chess')
pytest.importorskip('passlib')
pytest.importorskip('multipart')
from fastapi.testclient import TestClient
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from adaptive import runtime

@pytest.fixture
def client(tmp_path,monkeypatch):
    data=tmp_path/'data';data.mkdir();db=data/'agentchess.sqlite3'
    with sqlite3.connect(ROOT/'data/agentchess.sqlite3') as src,sqlite3.connect(db) as dst:src.backup(dst)
    monkeypatch.setenv('AGENTCHESS_DATA',str(data))
    monkeypatch.setenv('AGENTCHESS_TEMP_DB',str(tmp_path/'runtime'/'free.sqlite3'))
    monkeypatch.setenv('AGENTCHESS_TEMP_STORAGE','sqlite_disk')
    # Import only after pointing the app at a disposable database.
    import importlib
    sys.modules.pop('app',None)
    app=importlib.import_module('app')
    monkeypatch.setattr(app,'engine_move',lambda b,skill:next(iter(b.legal_moves)))
    def demonstration(fen,engine,max_plies,think_time):
        board=chess.Board(fen);moves=[]
        for _ in range(max_plies):
            if board.is_game_over():break
            move=next(iter(board.legal_moves));moves.append(move.uci());board.push(move)
        return {'moves':moves,'status':'max_plies_reached','timeline':app.timeline(fen,moves),'warning':'test double'}
    monkeypatch.setattr(app,'engine_selfplay',demonstration)
    with TestClient(app.app) as c:
        reg=c.post('/api/auth/register',json={'username':'disk-integration-test','password':'password123'})
        assert reg.status_code==200,reg.text
        c.headers['Authorization']='Bearer '+reg.json()['token']
        yield c,db,app
    sys.modules.pop('app',None)

def snapshot(db):
    with sqlite3.connect(db) as c:return {t:c.execute('SELECT * FROM '+t+' ORDER BY rowid').fetchall() for t in runtime.TABLES}

def checked(response):
    assert response.status_code==200,response.text
    return response.json()

def test_free_training_all_activity_routes(client):
    c,db,app=client
    uid=checked(c.get('/api/users/me'))['id']
    with sqlite3.connect(db) as d:
        eid,fen,answer,rid=d.execute("SELECT id,starting_fen,answer_uci,record_id FROM cdb_exercises WHERE validation_method='EXACT_MATE_IN_ONE' AND topic='мат' AND readiness='READY' LIMIT 1").fetchone()
    board=chess.Board(fen);right=json.loads(answer)[0]
    wrong=next(m.uci() for m in board.legal_moves if m.uci() not in json.loads(answer))
    checked(c.patch('/api/settings/training',json={'statistics_enabled':False}))
    before=snapshot(db)
    checked(c.get('/api/exercises/topics'))
    checked(c.get('/api/catalog'))
    checked(c.get('/api/catalog/'+str(rid)))
    task=checked(c.post('/api/exercises/start',json={'exercise_id':eid}));sid=task['session_id']
    assert task['attempt_id'] is None and not task['statistics_enabled']
    assert checked(c.post('/api/exercises/attempt',json={'session_id':sid,'move':wrong}))['correct'] is False
    checked(c.post('/api/exercises/hint',json={'session_id':sid}))
    checked(c.get(f'/api/exercises/{sid}/solution'))
    checked(c.get(f'/api/exercises/{sid}/tree'))
    assert checked(c.post('/api/exercises/attempt',json={'session_id':sid,'move':right}))['finished']
    run=checked(c.post('/api/stockfish/solve',json={'session_id':sid,'max_plies':2,'think_time':.1}))
    assert run['run_id']<0
    checked(c.get(f"/api/stockfish/solutions/{run['run_id']}"))
    game=checked(c.post('/api/games',json={'color':'white','skill':4}));gid=game['id']
    assert gid<0
    checked(c.post(f'/api/games/{gid}/moves',json={'move':'e2e4'}))
    checked(c.get(f'/api/games/{gid}/timeline'))
    checked(c.post(f'/api/games/{gid}/flip'))
    new=checked(c.post('/api/exercises/reset-current',json={'session_id':sid}))
    assert new['session_id']!=sid and new['attempt_id'] is None
    assert c.get(f'/api/exercises/{sid}/tree').status_code==404
    assert snapshot(db)==before
    path=runtime._store.path
    checked(c.patch('/api/settings/training',json={'statistics_enabled':True}))
    with sqlite3.connect(path) as temp:
        assert all(temp.execute('SELECT count(*) FROM '+t+' WHERE user_id=?',(uid,)).fetchone()[0]==0 for t in ('exercise_sessions','attempts','games','stockfish_solutions'))
    assert c.get(f'/api/games/{gid}').status_code==404
    assert c.post('/api/exercises/attempt',json={'session_id':new['session_id'],'move':right}).status_code==404
    tracked=checked(c.post('/api/exercises/start',json={'exercise_id':eid}))
    assert tracked['attempt_id'] is not None
    checked(c.patch('/api/settings/training',json={'statistics_enabled':False}))
    assert c.post('/api/exercises/attempt',json={'session_id':tracked['session_id'],'move':right}).status_code==404
    path=runtime._store.path
    checked(c.post('/api/auth/logout'))
    with sqlite3.connect(path) as temp:
        assert all(temp.execute('SELECT count(*) FROM '+t+' WHERE user_id=?',(uid,)).fetchone()[0]==0 for t in ('exercise_sessions','attempts','games','stockfish_solutions'))
    assert c.get('/api/users/me').status_code==401
