"""Regression tests for eligibility, using controlled proof doubles and actual catalogue."""
import sqlite3
from pathlib import Path
import pytest
from test_skill_profile062 import db,add,cell,f
from adaptive import skill_mate_validation as validation
from adaptive import skill_profiler as profiler

@pytest.mark.parametrize('status,success',[('solved_clean',1),('solved_assisted',0),('solution_revealed',0)])
def test_outcome_independent_selection(db,monkeypatch,status,success):
    monkeypatch.setattr(validation,'validate_mate_one',lambda e:'mate_one_verified')
    monkeypatch.setattr(profiler,'result_consistent',lambda r:True)
    with sqlite3.connect(db) as c:
        c.execute('CREATE TABLE cdb_records(id INTEGER PRIMARY KEY, mainline_json TEXT)')
        c.execute('ALTER TABLE cdb_exercises ADD COLUMN record_id INTEGER')
        c.execute('INSERT INTO cdb_records VALUES(45,?)',('["a1a3"]',))
        c.execute("UPDATE cdb_exercises SET record_id=45,mate_in=1,readiness='REVIEW_REQUIRED',validation_method=NULL WHERE id=45")
        c.execute("UPDATE task_skills SET skill_id='mate_1' WHERE exercise_id=45")
        add(c,1,eid=45,scope='full_line',status=status);add(c,2,eid=45,scope='full_line',exposure=False)
        c.execute("UPDATE task_attempts SET readiness_snapshot='REVIEW_REQUIRED',validation_method_snapshot=NULL")
    before=db.read_bytes()
    d=profiler.report(db,1,f(skill_id='mate_1',scope='full_line',difficulty='2'),True);r=cell(d,'mate_1',scope='full_line')
    assert r['raw_count']==1 and r['weighted_successes']==success
    assert r['mastery_score']==pytest.approx((success+2)/5) and r['confidence_score']==pytest.approx(1/11)
    assert r['weakness_score'] is None and r['excluded_reasons']=={'repeat':1}
    assert d['diagnostics']=={'total':2,'included':1,'excluded':1,'reasons':{'repeat':1}}
    assert db.read_bytes()==before
    monkeypatch.setattr(validation,'validate_mate_one',lambda e:'mate_unverified_line')
    assert profiler.report(db,1,f(scope='full_line'))['diagnostics']['included']==0
    with sqlite3.connect(db) as c:c.execute("UPDATE task_attempts SET task_fingerprint_snapshot='changed' WHERE id=1")
    assert profiler.report(db,1,f(scope='full_line'))['diagnostics']['reasons']['mate_identity_mismatch']==1


def test_diagnostics_isolation(db):
    from fastapi import FastAPI,HTTPException
    from fastapi.testclient import TestClient
    from adaptive.skill_api import create_router
    with sqlite3.connect(db) as c:add(c,1);add(c,2,status='abandoned');add(c,3,uid=2)
    def owner(auth):
        if auth not in ('Bearer one','Bearer two'):raise HTTPException(401)
        return {'id':1 if auth=='Bearer one' else 2}
    app=FastAPI();app.include_router(create_router(db,owner));c=TestClient(app);url='/api/adaptive/skills/diagnostics'
    assert c.get(url).status_code==401
    h={'Authorization':'Bearer one'};r=c.get(url+'?limit=1',headers=h)
    assert r.status_code==200 and r.headers['Cache-Control']=='no-store'
    assert r.json()['total']==2 and r.json()['included']==1 and r.json()['excluded']==1
    assert r.json()['items'][0]['attempt_id']==2
    assert c.get(url+'?offset=1&limit=1',headers=h).json()['items'][0]['attempt_id']==1
    assert c.get(url+'?user_id=2',headers=h).status_code==422
    assert c.get(url,headers={'Authorization':'Bearer two'}).json()['items'][0]['attempt_id']==3


def test_real_catalogue_243_proof():
    pytest.importorskip('chess')
    path=Path(__file__).resolve().parents[1]/'data/agentchess.sqlite3'
    with sqlite3.connect(path) as c:
        c.row_factory=sqlite3.Row
        e=dict(c.execute('''SELECT e.id,e.topic,e.mate_in,e.readiness,e.validation_method,e.goal_type,e.starting_fen,r.mainline_json,f.position_hash,f.task_fingerprint,f.fingerprint_version FROM cdb_exercises e JOIN cdb_records r ON r.id=e.record_id JOIN exercise_fingerprints f ON f.exercise_id=e.id WHERE e.id=243''').fetchone())
    assert validation.validate_mate_one(e)=='mate_one_verified'
    assert validation.validate_mate_one({**e,'mainline_json':'["a1a2"]'})=='mate_unverified_line'
    assert validation.validate_mate_one({**e,'task_fingerprint':'wrong'})=='mate_identity_mismatch'
    r={'status':'solved_clean','skill_validation_fen':e['starting_fen'],'events':[{'event_type':'move_played','meta':{},'is_correct':1,'move_uci':'a1a3'}]}
    assert validation.result_consistent(r)
    r['events'][0]['move_uci']='a1a2';assert not validation.result_consistent(r)
    r['status']='solution_revealed';assert validation.result_consistent(r)
