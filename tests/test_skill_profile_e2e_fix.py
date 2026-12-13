"""Tests of the test harness, not claims about live E2E execution."""
import json
import sqlite3
from pathlib import Path
import pytest
from qa_e2e.skill_profile.helpers.controlled_tasks import clone_task
from qa_e2e.skill_profile.helpers.reference_model import Evidence, profile

@pytest.fixture
def qa_clone_db(tmp_path,monkeypatch):
    p=tmp_path/'agentchess.sqlite3'
    with sqlite3.connect(p) as c:
        c.executescript('''
        CREATE TABLE cdb_sources(id INTEGER PRIMARY KEY, filename TEXT NOT NULL, origin_path TEXT NOT NULL, sha256 TEXT UNIQUE NOT NULL, title TEXT, metadata_json TEXT NOT NULL, games_count INTEGER, chapters_count INTEGER, report_json TEXT);
        CREATE TABLE cdb_records(id INTEGER PRIMARY KEY, source_id INTEGER REFERENCES cdb_sources(id), origin_index INTEGER, original_id INTEGER, mainline_json TEXT, UNIQUE(source_id,origin_index));
        CREATE TABLE cdb_exercises(id INTEGER PRIMARY KEY, record_id INTEGER UNIQUE REFERENCES cdb_records(id), topic TEXT, starting_fen TEXT);
        CREATE TABLE exercise_fingerprints(exercise_id INTEGER PRIMARY KEY REFERENCES cdb_exercises(id), task_fingerprint TEXT, position_hash TEXT, fingerprint_version TEXT);
        CREATE TABLE skills(id TEXT PRIMARY KEY);
        CREATE TABLE task_skills(exercise_id INTEGER REFERENCES cdb_exercises(id), skill_id TEXT REFERENCES skills(id), is_primary INTEGER, weight REAL, mapping_source TEXT, status TEXT, taxonomy_version TEXT, activity_type TEXT, UNIQUE(exercise_id,skill_id,taxonomy_version));
        INSERT INTO cdb_sources VALUES(1,'original.cdb','original.cdb','original','Original','{}',1,0,NULL);
        INSERT INTO cdb_records VALUES(1,1,0,1,'["a1a3"]');
        INSERT INTO cdb_exercises VALUES(1,1,'мат','position');
        INSERT INTO exercise_fingerprints VALUES(1,'fp','pos','v2');
        INSERT INTO skills VALUES('mate_1'),('back_rank'),('smothered');
        INSERT INTO task_skills VALUES(1,'mate_1',1,1,'exact_topic','mapped','1',NULL);
        ''')
    p.with_suffix('.qa.json').write_text(json.dumps(dict(purpose='AgentChess skill profile E2E',target=str(p),source=str(tmp_path/'source.sqlite3'),device=p.stat().st_dev,inode=p.stat().st_ino)))
    monkeypatch.setenv('QA_DB',str(p));monkeypatch.setenv('QA_CONFIRM','isolated-copy')
    return p,dict(id=1,record_id=1,task_fingerprint='fp',position_hash='pos')

def test_clone_identity_and_labels(qa_clone_db):
    p,x=qa_clone_db;y=clone_task(p,x,('back_rank','smothered'));z=clone_task(p,x)
    assert len({x['id'],y['id'],z['id']})==3 and len({x['record_id'],y['record_id'],z['record_id']})==3
    with sqlite3.connect(p) as c:
        assert c.execute('SELECT count(DISTINCT source_id) FROM cdb_records').fetchone()[0]==3
        assert c.execute('SELECT DISTINCT task_fingerprint,position_hash FROM exercise_fingerprints').fetchall()==[('fp','pos')]
        assert dict(c.execute('SELECT skill_id,weight FROM task_skills WHERE exercise_id=?',(y['id'],)))=={'mate_1':1,'back_rank':.5,'smothered':.5}
        assert c.execute('SELECT mapping_source FROM task_skills WHERE exercise_id=1').fetchall()==[('exact_topic',)]
        assert c.execute('PRAGMA foreign_key_check').fetchall()==[]

def test_clone_rollback(qa_clone_db):
    p,x=qa_clone_db
    with pytest.raises(sqlite3.IntegrityError):clone_task(p,x,('missing',))
    with sqlite3.connect(p) as c:
        assert c.execute('SELECT count(*) FROM cdb_sources').fetchone()[0]==1
        assert c.execute('SELECT count(*) FROM cdb_records').fetchone()[0]==1
        assert c.execute('SELECT count(*) FROM cdb_exercises').fetchone()[0]==1

def test_unmarked_db_rejected(qa_clone_db):
    p,x=qa_clone_db;p.with_suffix('.qa.json').unlink()
    with pytest.raises(AssertionError):clone_task(p,x)

def test_wrong_target_rejected(qa_clone_db,monkeypatch):
    p,x=qa_clone_db;monkeypatch.setenv('QA_DB',str(p.parent/'other.sqlite3'))
    with pytest.raises(AssertionError):clone_task(p,x)

@pytest.mark.parametrize('first,second',[(1,0),(0,1)])
def test_duplicate_reference(first,second):
    r=profile([Evidence('a',first),Evidence('a',second)])
    assert r['raw_count']==r['weighted_count']==1 and r['weighted_successes']==first
    assert r['mastery_score']==pytest.approx((first+2)/5)

def test_fractional_reference():
    r=profile([Evidence('a',1,.5),Evidence('b',0,.5)])
    assert r['raw_count']==2 and r['weighted_count']==1 and r['weighted_successes']==.5
    assert r['mastery_score']==.5 and r['confidence_score']==pytest.approx(1/11)


def test_demo_plan_disjoint_and_varied():
    from qa_e2e.skill_profile.demo_profile import make_plan
    from qa_e2e.skill_profile.helpers.task_selector import Catalogue
    def task(i,scope='first_move',difficulty=1):
        return dict(id=i,task_fingerprint=f'f{i}',position_hash=f'p{i}',scope=scope,difficulty=difficulty)
    class FakeCatalogue:
        unique=staticmethod(Catalogue.unique)
        def cohort(self,n):return [task(i) for i in range(n)]
        def pool(self,topic='мат',mate=1,scope='first_move',difficulty=1):
            if topic=='мат' and mate==1:return [task(i,'full_line') for i in range(40,50)]
            start={'подвійний удар':70,'зв’язка':80,'відкритий напад':90,'ендшпіль':100}.get(topic,50 if mate==2 else 60)
            return [task(i,'full_line',2) for i in range(start,start+10)]
    p=make_plan(FakeCatalogue());assert len(p)==8
    all_tasks=[x for _,_,xs,_ in p for x in xs];assert len(all_tasks)==len({x['task_fingerprint'] for x in all_tasks})==len({x['position_hash'] for x in all_tasks})==110
    a=p[0][3];success=lambda x:x in ('clean','wrong')
    assert sum(map(success,a[:20]))==12 and sum(map(success,a[20:]))==15
    assert {'wrong','hint','clean','reveal','engine'}<=set(a)
    assert 'engine' not in make_plan(FakeCatalogue(),False)[0][3]
