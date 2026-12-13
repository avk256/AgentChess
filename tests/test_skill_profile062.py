"""SP_01–SP_11: formulas, mapping, history, migration and authenticated API."""
import json,sqlite3,sys,copy
from pathlib import Path
from datetime import timedelta
import pytest
from test_learning_statistics061 import attempt,BASE
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from adaptive.skill_taxonomy import classify,expand,ancestors,migrate as skill_migrate,snapshot
from adaptive.skill_profiler import settings,formula,aggregate,report,reason
from adaptive.skill_repository import canonical,load_skills
from adaptive.skill_models import SkillFilters
from adaptive.schema import SCHEMA,migrate
from adaptive import runtime
from adaptive.statistics_service import calculate

@pytest.fixture
def db(tmp_path):
    db=tmp_path/'skills.sqlite3'
    with sqlite3.connect(db) as c:
        c.execute('PRAGMA foreign_keys=ON')
        c.executescript('''CREATE TABLE users(id INTEGER PRIMARY KEY,statistics_enabled INTEGER DEFAULT 1);
        CREATE TABLE cdb_exercises(id INTEGER PRIMARY KEY,topic TEXT,mate_in INTEGER,readiness TEXT,validation_method TEXT,starting_fen TEXT,difficulty INTEGER);
        CREATE TABLE exercise_sessions(id TEXT PRIMARY KEY,user_id INTEGER,exercise_id INTEGER,session_type TEXT);
        '''+SCHEMA+'''CREATE TABLE exercise_fingerprint_aliases(old_fingerprint TEXT,new_fingerprint TEXT,PRIMARY KEY(old_fingerprint,new_fingerprint));
        ALTER TABLE task_attempts ADD COLUMN telemetry_version INTEGER DEFAULT 2;
        ''')
        c.executemany('INSERT INTO users(id) VALUES(?)',[(1,),(2,)])
        c.executemany('INSERT INTO schema_migrations VALUES(?,?,?)',[(v,'fixture',BASE.isoformat()) for v in ('0.6.0','0.6.0-telemetry2')])
        for i in range(1,61):
            c.execute('INSERT INTO cdb_exercises VALUES(?,?,?,?,?,?,?)',(i,'зв’язка' if i<45 else 'мат',None if i<45 else 2,'READY','verified','8/8/8/8/8/8/8/8 w - - 0 1',2))
            c.execute('INSERT INTO exercise_fingerprints VALUES(?,?,?,?)',(i,f'pos{i}',f'fp{i}','v2'))
        skill_migrate(c)
    return db

def add(c,i,*,eid=None,uid=1,scope='first_move',status='solved_clean',difficulty=2,primary=True,exposure=True,native=True,topic=None):
    eid=eid or i; topic=topic or ('зв’язка' if eid<45 else 'мат')
    r=attempt(i,status=status,scope=scope,topic=topic,difficulty=difficulty)
    r.update(exercise_id=eid,assessment_type='verified' if scope=='first_move' else 'author_line',readiness_snapshot='READY',validation_method_snapshot='verified',first_exposure=int(exposure),attempt_number=1 if exposure else 2)
    cols=[k for k in r if k in {x[1] for x in c.execute('pragma table_info(task_attempts)')}]
    c.execute('INSERT INTO task_attempts(user_id,session_id,'+','.join(cols)+') VALUES('+','.join('?' for _ in range(len(cols)+2))+')',[uid,f's{i}']+[r[k] for k in cols])
    for e in r['events']:
        c.execute('INSERT INTO task_attempt_events(attempt_id,event_uuid,sequence_number,event_type,is_correct,created_at,metadata_json) VALUES(?,?,?,?,?,?,?)',(i,f'{i}-{e["sequence_number"]}',e['sequence_number'],e['event_type'],e['is_correct'],r['started_at'],json.dumps(e['meta'])))
    if exposure:
        fp=c.execute('SELECT task_fingerprint FROM exercise_fingerprints WHERE exercise_id=?',(eid,)).fetchone()[0]
        c.execute('INSERT OR IGNORE INTO user_task_exposures VALUES(?,?,?,?,?,?,?)',(uid,fp,r['started_at'],r['started_at'],None,1,'exercise'))
    if native:snapshot(c,i,eid)
    return r

def f(**kw):return SkillFilters(**kw).check()
def cell(d,s='pin',diff='2',scope='first_move'):
    return next(x for x in d['profile'] if (x['skill_id'],x['difficulty'],x['scope'])==(s,diff,scope))

@pytest.mark.parametrize('n,N,S,M,C,W',[(0,0,0,None,0,None),(2,2,2,4/6,2/12,None),(10,10,8,10/14,.5,4/14),(100,100,80,82/104,100/110,22/104),(3,2.5,1.5,3.5/6.5,.2,None),(10,5,5,7/9,1/3,None)])
def test_SP01_formula(n,N,S,M,C,W):
    a=formula(n,N,S,settings())
    for k,v in [('mastery_score',M),('confidence_score',C),('weakness_score',W)]:
        assert a[k] is None if v is None else a[k]==pytest.approx(v,abs=1e-9)
    assert a['Afirst']==(S/N if N else None)
    assert a['raw_count']==n and a['weighted_count']==N

def test_SP02_taxonomy():
    assert classify("ЗВ'ЯЗКА") == ('pin','mapped')
    assert classify('мат',4)==('mate_4plus','mapped')
    assert classify('мат',None)==('mates','mapped')
    assert classify('невідома назва')==(None,'unknown')
    assert classify('навчальні партії')==(None,'excluded')
    with pytest.raises(ValueError):list(ancestors({'a':'b','b':'a'},'a'))

def test_SP03_multilabel(db):
    with sqlite3.connect(db) as c:
        c.execute("INSERT INTO task_skills VALUES(1,'fork',0,.5,'reviewed:test','mapped','1',NULL)")
        add(c,1)
    d=report(db,1,f(scope='first_move',difficulty='2'))
    assert cell(d,'pin')['weighted_count']==1
    assert cell(d,'fork')['weighted_count']==.5
    assert cell(d,'basic')['weighted_count']==1
    assert cell(d,'tactics')['raw_count']==1
    assert cell(d,'tactics')['weighted_successes']==1

def test_SP04_scope_and_difficulty(db):
    with sqlite3.connect(db) as c:
        add(c,1);add(c,2,scope='full_line');add(c,3,difficulty=None)
    d=report(db,1,f());assert cell(d)['raw_count']==1
    assert cell(d,scope='full_line')['raw_count']==1
    assert cell(d,diff='unknown')['raw_count']==1
    assert cell(d,diff='all')['raw_count']==2
    assert cell(d,diff='all')['trend'] is None
    assert cell(d,'fork')['mastery_score'] is None

def test_SP05_quality(db):
    with sqlite3.connect(db) as c:
        add(c,1);add(c,2);add(c,3);add(c,4);add(c,5,status='solved_assisted');add(c,6,status='abandoned');add(c,7,status='solution_revealed');add(c,8)
        c.execute("UPDATE task_attempts SET data_origin='legacy_migration' WHERE id=1")
        c.execute('UPDATE task_attempts SET telemetry_complete=0 WHERE id=2')
        c.execute('UPDATE task_attempts SET stockfish_used=1 WHERE id=3')
        c.execute("UPDATE task_attempts SET readiness_snapshot='REVIEW_REQUIRED' WHERE id=4")
        c.execute("UPDATE task_attempts SET evaluation_scope='study' WHERE id=8")
    d=report(db,1,f(scope='first_move',difficulty='2'));x=cell(d)
    assert x['raw_count']==2 and x['weighted_successes']==0
    assert x['excluded_reasons']=={'legacy':1,'incomplete':1,'assistance_conflict':1,'not_assessable':1,'abandoned':1}
    assert d['unclassified_reasons'].get('study',0)==0 # scope filter excludes study
    assert report(db,1,f())['unclassified_reasons']['study']==1

def test_SP06_novelty_and_aliases(db):
    assert canonical('a',{'a':{'b'},'b':{'c'}})=='c'
    assert canonical('a',{'a':{'b'},'b':{'a'}}) is None
    assert canonical('a',{'a':{'b','c'}}) is None
    with sqlite3.connect(db) as c:
        add(c,1,status='solution_revealed');add(c,2,eid=1,exposure=False)
        add(c,3);add(c,4)
        c.execute("INSERT INTO exercise_fingerprint_aliases VALUES('fp3','middle')")
        c.execute("INSERT INTO exercise_fingerprint_aliases VALUES('middle','fp4')")
        c.execute("UPDATE exercise_fingerprints SET position_hash='pos5' WHERE exercise_id=6")
        add(c,5);add(c,6)
        # earlier CDB visit, without an attempt
        add(c,7);c.execute("UPDATE user_task_exposures SET first_seen_at=? WHERE task_fingerprint='fp7'",(BASE.isoformat(),))
        add(c,8);c.execute("INSERT INTO exercise_fingerprint_aliases VALUES('fp8','loop')");c.execute("INSERT INTO exercise_fingerprint_aliases VALUES('loop','fp8')")
    d=report(db,1,f(skill_id='pin',scope='first_move',difficulty='2'),True);x=cell(d)
    assert [e['attempt_id'] for e in d['evidence']]==[5,3,1]
    assert x['raw_count']==3 and x['weighted_successes']==2
    assert x['excluded_reasons']['repeat']==3
    assert x['excluded_reasons']['known_position']==1
    assert x['excluded_reasons']['ambiguous_identity']==1
    # Earlier exposure stays excluded when the date range starts after it.
    d=report(db,1,f(skill_id='pin',scope='first_move',date_from=(BASE+timedelta(minutes=6)).isoformat()))
    assert cell(d)['raw_count']==2

def test_SP07_windows(db):
    with sqlite3.connect(db) as c:
        for i in range(1,41):add(c,i,status='solved_clean' if (i-1)%20<(12 if i<=20 else 15) else 'solution_revealed')
    d=report(db,1,f(skill_id='pin',scope='first_move',difficulty='2'));x=cell(d)
    assert x['trend']==pytest.approx(15) and x['recent_success_rate']==.75
    assert x['mastery_score']==pytest.approx(29/44)
    with sqlite3.connect(db) as c:c.execute('PRAGMA foreign_keys=ON');c.execute('DELETE FROM task_attempts WHERE id=40')
    x=cell(report(db,1,f(skill_id='pin',scope='first_move',difficulty='2')))
    assert x['trend'] is None

def test_SP08_snapshot(db):
    with sqlite3.connect(db) as c:
        add(c,1);add(c,2,native=False)
        c.execute("UPDATE cdb_exercises SET topic='відкритий напад' WHERE id=1")
        c.execute("UPDATE task_skills SET skill_id='discovered' WHERE exercise_id=1")
        c.execute("UPDATE exercise_fingerprints SET task_fingerprint='changed',position_hash='changed' WHERE exercise_id=1")
    d=report(db,1,f(skill_id='pin',scope='first_move',difficulty='2'),True)
    assert cell(d)['raw_count']==2
    assert {e['mapping_origin'] for e in d['evidence']}=={'snapshot','reconstructed'}
    assert {e['fingerprint'] for e in d['evidence']}=={'fp1','fp2'}

def test_SP09_migration(db):
    with sqlite3.connect(db) as c:
        c.execute('PRAGMA foreign_keys=ON');migrate(c);add(c,1);c.execute('UPDATE task_attempts SET last_activity_at=finished_at');c.commit()
        before=c.execute('SELECT * FROM task_attempts').fetchall();migrate(c);migrate(c)
        assert c.execute('SELECT * FROM task_attempts').fetchall()==before
        assert c.execute("SELECT count(*) FROM schema_migrations WHERE version='0.6.2'").fetchone()[0]==1
        assert c.execute('SELECT count(*) FROM task_skills').fetchone()[0]==60
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not c.execute('PRAGMA foreign_key_check').fetchall()
        c.execute("UPDATE skills SET parent_id='pin' WHERE id='basic'");c.commit()
        with pytest.raises(ValueError):migrate(c)
        assert not c.in_transaction

def test_SP10_api(db):
    from fastapi import FastAPI,HTTPException
    from fastapi.testclient import TestClient
    from adaptive.skill_api import create_router
    with sqlite3.connect(db) as c:add(c,1);add(c,2,uid=2)
    def owner(auth):
        if auth not in ('Bearer one','Bearer two'):raise HTTPException(401)
        return {'id':1 if auth=='Bearer one' else 2}
    app=FastAPI();app.include_router(create_router(db,owner));client=TestClient(app);base='/api/adaptive/skills/'
    assert client.get(base+'profile').status_code==401
    client.headers['Authorization']='Bearer one'
    assert client.get(base+'taxonomy').json()['coverage']=={'mapped':60}
    for query in ['?scope=bad','?difficulty=6','?timezone=bad','?date_from=2026-01-01','?window_size=101','?user_id=2']:
        assert client.get(base+'profile'+query).status_code==422
    assert client.get(base+'profile/missing').status_code==404
    r=client.get(base+'profile/pin/evidence?limit=1');assert r.status_code==200 and r.headers['Cache-Control']=='no-store'
    assert r.json()['items'][0]['attempt_id']==1
    assert client.get(base+'profile/pin/evidence',headers={'Authorization':'Bearer two'}).json()['items'][0]['attempt_id']==2
    assert client.get(base+'export?format=csv&skill_id=pin').text.startswith('\ufeffmodel_version')
    assert client.get(base+'export?format=json&skill_id=pin').status_code==200

def test_SP11_reset_and_untracked(db):
    with runtime.permanent_connect(db) as c:
        add(c,1);c.execute('DELETE FROM task_attempts WHERE user_id=1');c.execute('DELETE FROM user_task_exposures WHERE user_id=1')
        assert c.execute('SELECT count(*) FROM attempt_skill_snapshots').fetchone()[0]==0
        marker=runtime.workspace.set(object())
        try:assert runtime.begin(c,'free-session') is None
        finally:runtime.workspace.reset(marker)
    assert cell(report(db,1,f(skill_id='pin',scope='first_move',difficulty='2')))['raw_count']==0

def test_SP08_atomic_begin(db):
    from adaptive.telemetry import atomic
    with runtime.permanent_connect(db) as c:
        migrate(c)
        c.execute("INSERT INTO exercise_sessions VALUES('start1',1,1,'VERIFIED')")
        c.execute("INSERT INTO exercise_sessions VALUES('start2',1,2,'VERIFIED')")
    with atomic(lambda:runtime.permanent_connect(db)) as c:
        aid=runtime.begin(c,'start1')
        r=c.execute('SELECT * FROM task_attempts WHERE id=?',(aid,)).fetchone()
        assert r['task_fingerprint_snapshot']=='fp1' and r['taxonomy_version_snapshot']=='1'
        assert c.execute('SELECT skill_id,weight,mapping_source FROM attempt_skill_snapshots WHERE attempt_id=?',(aid,)).fetchone()[:]==('pin',1,'exact_topic')
        assert c.execute('SELECT event_type FROM task_attempt_events WHERE attempt_id=?',(aid,)).fetchone()[0]=='task_started'
    with runtime.permanent_connect(db) as c:
        c.execute("CREATE TRIGGER reject_skill_snapshot BEFORE INSERT ON attempt_skill_snapshots BEGIN SELECT RAISE(ABORT,'test rollback'); END")
    with pytest.raises(sqlite3.IntegrityError):
        with atomic(lambda:runtime.permanent_connect(db)) as c:runtime.begin(c,'start2')
    with runtime.permanent_connect(db) as c:
        assert not c.execute("SELECT 1 FROM task_attempts WHERE session_id='start2'").fetchone()
        assert not c.execute("SELECT 1 FROM user_task_exposures WHERE task_fingerprint='fp2'").fetchone()
        from adaptive.statistics_ui import export_personal
        assert len(export_personal(c,1,include_skills=True)['skill_snapshots'])==1 and not export_personal(c,2,include_skills=True)['skill_snapshots']
