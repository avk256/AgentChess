"""API-level regression suite; real python-chess, deterministic test engine.
The actual Stockfish executable still needs a manual smoke test.
"""
import importlib.util
import json
import sqlite3
import sys
from pathlib import Path
from contextlib import closing
import pytest

chess = pytest.importorskip('chess')
pytest.importorskip('passlib')
pytest.importorskip('fastapi')
pytest.importorskip('httpx')
pytest.importorskip('multipart')
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'backend'))
from adaptive import runtime
from adaptive.schema import fingerprints


@pytest.fixture
def application(tmp_path, monkeypatch):
    runtime.shutdown()
    monkeypatch.setenv('AGENTCHESS_DATA', str(tmp_path/'data'))
    monkeypatch.setenv('AGENTCHESS_TEMP_DB', str(tmp_path/'private'/'free.sqlite3'))
    conf = tmp_path/'adaptive.json'
    conf.write_text(json.dumps({'temporary_sessions': {'storage':'sqlite_disk', 'ttl_seconds':1800, 'cleanup_interval_seconds':60}}))
    monkeypatch.setenv('AGENTCHESS_ADAPTIVE_CONFIG', str(conf))
    spec = importlib.util.spec_from_file_location('agentchess_disk_test_app', ROOT/'backend'/'app.py')
    app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app)
    fen = chess.STARTING_FEN
    line = ['e2e4','e7e5','g1f3']
    tree = {'variations':[{'uci':'e2e4','children':[{'uci':'e7e5','children':[{'uci':'g1f3','children':[]}]}]}]}
    with app.conn() as c:
        c.execute("INSERT INTO cdb_sources(id,filename,origin_path,sha256,metadata_json,imported_at) VALUES(1,'test.cdb','test','test','{}','now')")
        c.execute('''INSERT INTO cdb_records(id,source_id,original_id,origin_index,normalized_fen,raw_json,record_type,topic,status,mainline_json,tree_json,errors_json,movetext)
          VALUES(1,1,1,1,?,'{}','puzzle','подвійний удар','LEGAL_MOVES',?,?,'[]','1. e4 e5 2. Nf3')''', (fen,json.dumps(line),json.dumps(tree)))
        c.execute('''INSERT INTO cdb_exercises(id,record_id,topic,difficulty,goal_type,starting_fen,solution_tree_json,readiness,created_at)
          VALUES(1,1,'подвійний удар',1,'SOURCE_LINE_STUDY',?,'{}','GUIDED','now')''',(fen,))
        fingerprints(c)
    monkeypatch.setattr(app, 'engine_move', lambda b, skill: next(iter(b.legal_moves)))
    def selfplay(fen, engine, plies, think):
        b=chess.Board(fen); moves=[]
        for _ in range(2):
            m=next(iter(b.legal_moves)); moves.append(m.uci()); b.push(m)
        return {'moves':moves,'timeline':app.timeline(fen,moves),'status':'max_plies_reached'}
    monkeypatch.setattr(app, 'engine_selfplay', selfplay)
    with TestClient(app.app) as client:
        yield app, client, tmp_path/'private'/'free.sqlite3'
    assert not (tmp_path/'private'/'free.sqlite3').exists()


def call(client, method, path, headers=None, data=None):
    response=client.request(method,path,headers=headers,json=data)
    assert response.status_code == 200, (path,response.status_code,response.text)
    return response.json()


def snapshot(db):
    with closing(sqlite3.connect(db)) as c:
        return {table: c.execute('SELECT * FROM '+table+' ORDER BY rowid').fetchall() for table in runtime.TABLES}


def register(client,name):
    token=call(client,'POST','/api/auth/register',data={'username':name,'password':'synthetic-test-password'})['token']
    return {'Authorization':'Bearer '+token}


def mode(client,h,enabled):
    return call(client,'PATCH','/api/settings/training',h,{'statistics_enabled':enabled})


def start(client,h):
    return call(client,'POST','/api/exercises/start',h,{'exercise_id':1})


def test_untracked_api_and_mode_switch(application):
    app,client,path=application
    h=register(client,'tester-one'); h2=register(client,'tester-two')
    # Preserve a tracked completed attempt while free training is performed.
    s=start(client,h); sid=s['session_id']
    call(client,'POST','/api/exercises/attempt',h,{'session_id':sid,'move':'e2e4'})
    call(client,'POST','/api/exercises/attempt',h,{'session_id':sid,'move':'g1f3'})
    assert call(client,'GET','/api/adaptive/attempts',h)[0]['status']=='solved_clean'
    mode(client,h,False);mode(client,h2,False)
    before=snapshot(app.DB)
    s=start(client,h); free=s['session_id']
    assert s['attempt_id'] is None and s['training_mode']=='untracked'
    s2=start(client,h2)
    assert client.post('/api/exercises/hint',headers=h2,json={'session_id':free}).status_code==404
    call(client,'GET','/api/exercises/catalog?topic=подвійний удар',h)
    call(client,'GET','/api/catalog/1/tree',h)
    call(client,'GET','/api/catalog/1/solution',h)
    wrong=call(client,'POST','/api/exercises/attempt',h,{'session_id':free,'move':'d2d4'})
    assert wrong['correct'] is False
    call(client,'POST','/api/exercises/hint',h,{'session_id':free})
    call(client,'GET',f'/api/exercises/{free}/solution',h)
    call(client,'GET',f'/api/exercises/{free}/tree',h)
    call(client,'POST','/api/exercises/attempt',h,{'session_id':free,'move':'e2e4'})
    result=call(client,'POST','/api/exercises/attempt',h,{'session_id':free,'move':'g1f3'})
    assert result['finished']
    demo=call(client,'POST','/api/stockfish/solve',h,{'session_id':free,'max_plies':2})
    assert demo['run_id']<0
    call(client,'GET',f"/api/stockfish/solutions/{demo['run_id']}",h)
    assert client.get(f"/api/stockfish/solutions/{demo['run_id']}",headers=h2).status_code==404
    g=call(client,'POST','/api/games/from-exercise',h,{'session_id':free,'skill':4})
    assert g['id']<0
    b=chess.Board(g['fen'])
    call(client,'POST',f"/api/games/{g['id']}/moves",h,{'move':next(iter(b.legal_moves)).uci()})
    call(client,'GET',f"/api/games/{g['id']}/timeline",h)
    call(client,'POST',f"/api/games/{g['id']}/flip",h)
    assert client.get(f"/api/games/{g['id']}",headers=h2).status_code==404
    g2=call(client,'POST','/api/games',h,{'fen':chess.STARTING_FEN,'skill':4,'color':'white'})
    assert g2['id']<0
    r=call(client,'POST','/api/exercises/reset-current',h,{'session_id':free})
    assert r['attempt_id'] is None and r['session_id'] != free
    assert client.post('/api/exercises/hint',headers=h,json={'session_id':free}).status_code==404
    assert snapshot(app.DB)==before
    with closing(sqlite3.connect(path)) as c:
        assert c.execute('SELECT COUNT(*) FROM exercise_sessions').fetchone()[0]==2
    mode(client,h,True)
    assert snapshot(app.DB)==before
    assert client.get(f"/api/games/{g2['id']}",headers=h).status_code==404
    assert client.post('/api/exercises/hint',headers=h,json={'session_id':r['session_id']}).status_code==404
    assert start(client,h)['attempt_id'] is not None
    # Another account's free state survives first account's mode change.
    call(client,'POST','/api/exercises/hint',h2,{'session_id':s2['session_id']})
    call(client,'POST','/api/auth/logout',h2)
    assert client.get('/api/users/me',headers=h2).status_code==401
    with closing(sqlite3.connect(path)) as c:
        assert all(c.execute('SELECT COUNT(*) FROM '+t).fetchone()[0]==0 for t in ('exercise_sessions','attempts','games','stockfish_solutions'))
