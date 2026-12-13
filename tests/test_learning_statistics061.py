"""Independent control examples and a disposable SQLite repository (LS01–LS07)."""
import sys, sqlite3, json
from pathlib import Path
from datetime import datetime, timedelta, timezone
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from adaptive.statistics_service import calculate, trends, select, report
from adaptive.statistics_models import Filters
from adaptive.schema import SCHEMA

BASE=datetime(2026,12,1,tzinfo=timezone.utc)

def attempt(i,status='solved_clean',seconds=30,wrong=0,moves=1,scope='full_line',topic='мат',difficulty=2):
    helped=status=='solved_assisted'; revealed=status=='solution_revealed'; success=status.startswith('solved_')
    kinds=[('task_started',{},None)]+[('move_played',{},int(j>=wrong)) for j in range(moves)] + [('incorrect_move',{},None)]*wrong + [('correct_move',{},None)]*(moves-wrong)
    if helped:kinds.append(('hint_requested',{},None))
    if seconds is not None:kinds.append(('activity_interval',{'credited_seconds':seconds},None))
    terminal={'solution_revealed':'solution_opened','abandoned':'task_abandoned','interrupted':'task_interrupted'}.get(status,'task_solved')
    kinds.append((terminal,{},None))
    start=BASE+timedelta(minutes=i*3); end=start+timedelta(seconds=100)
    return dict(id=i,exercise_id=i,task_fingerprint=f'fp{i}',fingerprint_version='v2',mate_in=2,started_at=start.isoformat(),finished_at=end.isoformat(),status=status,data_origin='native',telemetry_version=2,telemetry_complete=1,evaluation_scope=scope,topic_snapshot=topic,difficulty_snapshot=difficulty,exposure='new',first_exposure=1,attempt_number=1,first_move_correct=int(wrong==0) if moves else None,independent_success=int(success and not helped) if success or revealed else None,hints_count=int(helped),solution_viewed=int(revealed),stockfish_used=0,user_moves_count=moves,mistakes_count=wrong,illegal_moves_count=0,active_seconds=seconds,duration_seconds=100,events=[{'event_type':k,'meta':m,'is_correct':v,'sequence_number':j+1} for j,(k,m,v) in enumerate(kinds)])


def value(r,k):return r['metrics'][k]['value']

def test_LS01_control():
    rows=[attempt(1),attempt(2,'solved_with_errors',wrong=1,moves=2),attempt(3,'solved_assisted'),attempt(4,'solution_revealed'),attempt(5,'solution_revealed')]
    r=calculate(rows)
    for k,v in {'A':.6,'Afirst':.4,'As':4/9,'I':.4,'H':.6,'clean_first':.2}.items():assert value(r,k)==pytest.approx(v),k
    assert r['metrics']['Afirst']['denominator']==5
    assert r['small_sample']


def test_LS02_errors_and_time():
    rows=[attempt(1,'solved_with_errors',10,2,4),attempt(2,seconds=30,moves=3),attempt(3,seconds=90,moves=3)]
    rows[0]['illegal_moves_count']=3
    for typ in ['illegal_move']*3+['opponent_reply']*4:
        rows[0]['events'].append({'event_type':typ,'meta':{},'sequence_number':len(rows[0]['events'])+1})
    r=calculate(rows);assert value(r,'E')==.2;assert value(r,'Tmedian')==30
    assert r['counts']['illegal_moves']==3


def test_LS03_trend_and_productivity():
    rows=[attempt(i,'solved_clean' if (i%20)<(12 if i<20 else 15) else 'solution_revealed') for i in range(40)]
    assert trends(rows,20,'Europe/Kyiv')['series'][0]['delta']['value']==pytest.approx(15)
    assert trends(rows[:39],20,'UTC')['series'][0]['delta']['value'] is None
    rows=[attempt(i,seconds=100) for i in range(12)]+[attempt(i,'abandoned',100) for i in range(12,18)]
    assert value(calculate(rows),'Etraining')==24


def test_LS04_empty_and_quality():
    rows=[attempt(1,status='started'),attempt(2),attempt(3,scope='study'),attempt(4),attempt(5)]
    rows[1]['data_origin']='legacy_migration';rows[3]['telemetry_complete']=0;rows[4]['events']=[]
    r=calculate(rows);assert r['coverage']=={'started':1,'legacy':1,'study':1,'incomplete':1,'inconsistent_events':1}
    assert all(m['value'] is None for m in r['metrics'].values());assert value(calculate([]),'As') is None


def test_LS05_post_completion_and_contradictions():
    r=attempt(1);r['events'].append({'event_type':'hint_requested','meta':{'phase':'post_completion'},'sequence_number':len(r['events'])+1})
    assert value(calculate([r]),'Afirst')==1
    r['stockfish_used']=1
    result=calculate([r]);assert value(result,'A')==1 and value(result,'I') is None and value(result,'H') is None
    assert result['counts']['assistance_conflicts']==1


def test_LS06_scope_and_filters():
    rows=[attempt(1,scope='first_move'),attempt(2,'solution_revealed'),attempt(3,difficulty=None)]
    assert len(select(rows,Filters(scope='first_move').check()))==1
    assert len(select(rows,Filters(difficulty='unknown').check()))==1
    assert value(calculate(rows),'A')==pytest.approx(2/3)

@pytest.mark.parametrize('params',[{'window_size':4},{'date_from':'2026-12-01'},{'timezone':'Invalid/Zone'},{'date_from':'2026-12-02T00:00:00Z','date_to':'2026-12-01T00:00:00Z'},{'difficulty':'6'},{'scope':'study'}])
def test_LS07_invalid_filters(params):
    with pytest.raises(ValueError):Filters(**params).check()


def test_LS07_boundaries_and_time_quality():
    r=attempt(1); f=Filters(date_from=r['finished_at'],date_to=(datetime.fromisoformat(r['finished_at'])+timedelta(seconds=1)).isoformat()).check()
    assert select([r],f)==[r]
    assert not select([r],Filters(date_to=r['finished_at']).check())
    r['active_seconds']=None; result=calculate([r]);assert value(result,'Tmedian') is None and value(result,'Etraining') is None


@pytest.fixture
def db(tmp_path):
    path=tmp_path/'fixture.sqlite3'
    with sqlite3.connect(path) as c:
        c.executescript('CREATE TABLE users(id INTEGER PRIMARY KEY); CREATE TABLE cdb_exercises(id INTEGER PRIMARY KEY,topic TEXT,mate_in INTEGER);'+SCHEMA+'''ALTER TABLE task_attempts ADD COLUMN telemetry_version INTEGER DEFAULT 2;
        CREATE TABLE exercise_fingerprint_aliases(old_fingerprint TEXT,new_fingerprint TEXT);''')
        c.executemany('INSERT INTO users VALUES(?)',[(1,),(2,)])
        for i in range(1,6):
            c.execute('INSERT INTO cdb_exercises VALUES(?,?,?)',(i,'мат',2));c.execute('INSERT INTO exercise_fingerprints VALUES(?,?,?,?)',(i,'pos','fp1' if i==2 else f'fp{i}','v2'))
        for i in range(1,6):
            r=attempt(i); uid=2 if i==5 else 1
            cols=[k for k in r if k in {x[1] for x in c.execute('pragma table_info(task_attempts)')}]
            c.execute('INSERT INTO task_attempts(user_id,session_id,'+','.join(cols)+') VALUES('+','.join('?' for _ in range(len(cols)+2))+')',[uid,f's{i}']+[r[k] for k in cols])
            for e in r['events']:
                c.execute('INSERT INTO task_attempt_events(attempt_id,event_uuid,sequence_number,event_type,is_correct,created_at,metadata_json) VALUES(?,?,?,?,?,?,?)',(i,f'{i}-{e["sequence_number"]}',e['sequence_number'],e['event_type'],e['is_correct'],r['started_at'],json.dumps(e['meta'])))
            if i!=2:c.execute('INSERT INTO user_task_exposures VALUES(?,?,?,?,?,?,?)',(uid,f'fp{i}',r['started_at'],r['started_at'],None,1,'exercise'))
        c.execute('INSERT INTO exercise_fingerprint_aliases VALUES(?,?)',('old','fp3'))
        c.execute('INSERT INTO user_task_exposures VALUES(?,?,?,?,?,?,?)',(1,'old',BASE.isoformat(),BASE.isoformat(),None,1,'catalog'))
        # prior exposure without a training attempt
        c.execute('UPDATE user_task_exposures SET first_seen_at=? WHERE task_fingerprint=?',(BASE.isoformat(),'fp4'))
    return path


def test_LS05_repository_history_before_period_alias_and_user(db):
    before=db.read_bytes(); all_report=report(db,1,Filters().check());assert all_report['summary']['counts']['new']==1
    assert all_report['summary']['counts']['repeat']==3
    selected=report(db,1,Filters(date_from=(BASE+timedelta(minutes=5)).isoformat()).check())
    assert selected['summary']['counts']['new']==0 and selected['matched_attempt_ids']==[2,3,4]
    assert report(db,2,Filters().check())['matched_attempt_ids']==[5]
    assert db.read_bytes()==before


def test_LS06_repository_snapshots(db):
    with sqlite3.connect(db) as c:c.execute("UPDATE cdb_exercises SET topic='changed' WHERE id=1")
    r=report(db,1,Filters(topic='мат').check());assert r['summary']['counts']['attempts']==4
    assert all(x['topic']=='мат' for x in r['breakdown'])


def test_LS08_router_owner_export_and_validation(db):
    from fastapi import FastAPI, HTTPException
    from fastapi.testclient import TestClient
    from adaptive.statistics_api import create_router
    import csv, io
    def owner(auth):
        if auth not in ('Bearer owner1','Bearer owner2'):raise HTTPException(401,'Unauthorized')
        return {'id':int(auth[-1])}
    app=FastAPI();app.include_router(create_router(db,owner));c=TestClient(app)
    base='/api/adaptive/statistics/';headers={'Authorization':'Bearer owner1'};before=db.read_bytes()
    assert c.get(base+'summary').status_code==401
    res=c.get(base+'summary?user_id=2',headers=headers);assert res.status_code==200,res.text
    assert res.json()['matched_attempt_ids']==[1,2,3,4] and res.headers['cache-control']=='no-store'
    assert c.get(base+'summary',headers={'Authorization':'Bearer owner2'}).json()['matched_attempt_ids']==[5]
    for query in ('date_from=1','date_from=2026-12-01','timezone=Unknown/TZ','window_size=101','difficulty=9','topic=absent'):
        assert c.get(base+'summary?'+query,headers=headers).status_code==422
    assert c.get(base+'breakdown?group=bad',headers=headers).status_code==422
    assert c.get(base+'trend',headers=headers).json()['metric_version']=='0.6.1'
    assert c.get(base+'export?format=json',headers=headers).json()['summary']['counts']['attempts']==4
    csv_response=c.get(base+'export?format=csv',headers=headers);assert csv_response.status_code==200
    records=list(csv.DictReader(io.StringIO(csv_response.text.lstrip('\ufeff'))));assert records and records[0]['metric_version']=='0.6.1'
    assert db.read_bytes()==before
