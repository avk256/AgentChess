"""Real application API regression; requires normal AgentChess dependencies."""
import json
from test_adaptive_disk_api import client, checked, snapshot
from test_adaptive_telemetry2_api import fixture_task


def test_LS08_api_read_only_isolation_reset(client):
    c,db,app=client; eid,fen,answers,rid=fixture_task(db)
    base='/api/adaptive/statistics/'
    assert c.get(base+'summary',headers={'Authorization':''}).status_code==401
    assert checked(c.get(base+'summary'))['summary']['metrics']['A']['value'] is None
    task=checked(c.post('/api/exercises/start',json={'exercise_id':eid}))
    checked(c.post('/api/exercises/attempt',json={'session_id':task['session_id'],'move':json.loads(answers)[0]}))
    before=snapshot(db)
    r=checked(c.get(base+'summary'));assert r['summary']['metrics']['Afirst']['value']==1
    assert r['summary']['counts']['attempts']==1
    for route in ['breakdown?group=scope','trend','export?format=json','export?format=csv']:
        assert c.get(base+route).status_code==200
    for query in ['?timezone=No/Such','?scope=study','?window_size=101','?date_from=2026-01-01','?difficulty=8','?topic=unknownTopic']:
        assert c.get(base+'summary'+query).status_code==422
    assert snapshot(db)==before
    other=checked(c.post('/api/auth/register',json={'username':'ls061-other','password':'testPassword123'}))
    assert checked(c.get(base+'summary?user_id='+str(task['attempt_id']),headers={'Authorization':'Bearer '+other['token']}))['summary']['counts']['attempts']==0
    checked(c.patch('/api/settings/training',json={'statistics_enabled':False}));before=snapshot(db)
    free=checked(c.post('/api/exercises/start',json={'exercise_id':eid}));assert free['attempt_id'] is None
    assert checked(c.get(base+'summary'))['summary']['metrics']['Afirst']['value']==1
    assert snapshot(db)==before
    checked(c.patch('/api/settings/training',json={'statistics_enabled':True}))
    checked(c.post('/api/progress/reset',json={'confirmation':'СКИНУТИ','include_games':True}))
    assert checked(c.get(base+'summary'))['summary']['counts']['attempts']==0
