"""Full application SP_10/11/13 regression, requires project dependencies."""
import json,sqlite3
from test_adaptive_disk_api import client,checked
from test_adaptive_telemetry2_api import fixture_task

def test_SP10_SP11_full_app(client):
    c,db,app=client;eid,fen,answers,rid=fixture_task(db);base='/api/adaptive/skills/'
    assert c.get(base+'profile',headers={'Authorization':''}).status_code==401
    query='?skill_id=mate_1&scope=first_move'
    def count():return next(x['raw_count'] for x in checked(c.get(base+'profile'+query))['profile'] if x['difficulty']=='all')
    assert count()==0
    t=checked(c.post('/api/exercises/start',json={'exercise_id':eid}));checked(c.post('/api/exercises/attempt',json={'session_id':t['session_id'],'move':json.loads(answers)[0]}))
    assert count()==1
    with sqlite3.connect(db) as d:
        assert d.execute('SELECT count(*) FROM attempt_skill_snapshots WHERE attempt_id=?',(t['attempt_id'],)).fetchone()[0]==1
    checked(c.patch('/api/settings/training',json={'statistics_enabled':False}))
    free=checked(c.post('/api/exercises/start',json={'exercise_id':eid}));assert free['attempt_id'] is None
    checked(c.post('/api/exercises/attempt',json={'session_id':free['session_id'],'move':json.loads(answers)[0]}));assert count()==1
    checked(c.patch('/api/settings/training',json={'statistics_enabled':True}))
    checked(c.post('/api/progress/reset',json={'confirmation':'СКИНУТИ','include_games':True}));assert count()==0
    with sqlite3.connect(db) as d:assert not d.execute('SELECT 1 FROM attempt_skill_snapshots WHERE attempt_id=?',(t['attempt_id'],)).fetchone()
