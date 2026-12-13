"""SP_14: opt-in reproducible benchmark, synthetic 10k tasks and 50k events.
Run on target host: AGENTCHESS_SKILL_BENCHMARK=1 python -m pytest -s tests/test_skill_profile062_benchmark.py
Set AGENTCHESS_SKILL_ENFORCE_P95=1 to enforce the target-server 2 s gate.
"""
import os,sqlite3,time,json,math
from datetime import timedelta
import pytest
from test_skill_profile062 import db,BASE,f,cell
from adaptive.skill_taxonomy import seed_mapping
from adaptive.skill_api import create_router
from fastapi import FastAPI
from fastapi.testclient import TestClient

@pytest.mark.skipif(os.getenv('AGENTCHESS_SKILL_BENCHMARK')!='1',reason='Opt in: 10k attempts / 50k events benchmark')
def test_SP14_benchmark(db):
    with sqlite3.connect(db) as c:
        c.execute('PRAGMA foreign_keys=ON')
        c.executemany("INSERT INTO cdb_exercises VALUES(?,'зв’язка',NULL,'READY','verified','8/8/8/8/8/8/8/8 w - - 0 1',2)",[(i,) for i in range(61,10001)])
        c.executemany("INSERT INTO exercise_fingerprints VALUES(?,?,?,'v2')",[(i,f'pos{i}',f'fp{i}') for i in range(61,10001)])
        seed_mapping(c)
        a=[];events=[];exposures=[];snaps=[]
        for i in range(1,10001):
            start=(BASE+timedelta(minutes=i)).isoformat();end=(BASE+timedelta(minutes=i,seconds=30)).isoformat();topic='мат' if 45<=i<=60 else 'зв’язка';skill='mate_2' if topic=='мат' else 'pin'
            a.append((i,i,f's{i}',start,end,topic,f'fp{i}',f'pos{i}',2 if topic=='мат' else None));exposures.append((f'fp{i}',start,start));snaps.append((i,skill))
            events.extend((i,f'{i}-{j}',j,k,correct,start,meta) for j,(k,correct,meta) in enumerate([('task_started',None,'{}'),('move_played',1,'{}'),('correct_move',1,'{}'),('activity_interval',None,'{"credited_seconds": 30}'),('task_solved',None,'{}')],1))
        c.executemany('''INSERT INTO task_attempts(id,user_id,exercise_id,session_id,attempt_number,started_at,finished_at,status,first_exposure,first_move_correct,independent_success,mistakes_count,user_moves_count,illegal_moves_count,hints_count,solution_viewed,stockfish_used,duration_seconds,active_seconds,assessment_type,evaluation_scope,topic_snapshot,difficulty_snapshot,readiness_snapshot,validation_method_snapshot,data_origin,telemetry_complete,telemetry_version,task_fingerprint_snapshot,position_hash_snapshot,mate_in_snapshot,fingerprint_version_snapshot,taxonomy_version_snapshot) VALUES(?,1,?,?,1,?,?,'solved_clean',1,1,1,0,1,0,0,0,0,30,30,'verified','first_move',?,2,'READY','verified','native',1,2,?,?,?,'v2','1')''',a)
        c.executemany('INSERT INTO task_attempt_events(attempt_id,event_uuid,sequence_number,event_type,is_correct,created_at,metadata_json) VALUES(?,?,?,?,?,?,?)',events)
        c.executemany("INSERT INTO user_task_exposures VALUES(1,?,?,?,NULL,1,'exercise')",exposures)
        c.executemany("INSERT INTO attempt_skill_snapshots(attempt_id,skill_id,weight,taxonomy_version,mapping_status,mapping_source) VALUES(?,?,1,'1','mapped','exact_topic')",snaps)
    app=FastAPI();app.include_router(create_router(db,lambda auth:{'id':1}));client=TestClient(app)
    url='/api/adaptive/skills/profile';timings=[]
    for _ in range(5):
        t=time.perf_counter();response=client.get(url);timings.append(time.perf_counter()-t);assert response.status_code==200
        assert cell(response.json())['raw_count']==9984
    p95=sorted(timings)[math.ceil(.95*len(timings))-1]
    print(json.dumps({'attempts':10000,'events':50000,'runs':len(timings),'seconds':timings,'p95_seconds':p95,'target_seconds':2,'environment':'local synthetic FastAPI TestClient'}))
    if os.getenv('AGENTCHESS_SKILL_ENFORCE_P95')=='1':assert p95<=2
