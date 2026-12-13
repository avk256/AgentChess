"""Live application regression on exercise #243 in disposable database copies."""
import pytest
from test_adaptive_disk_api import client,checked

@pytest.mark.parametrize('outcome',['independent','hint','revealed'])
def test_review_required_mate_243(client,outcome):
    c,db,app=client
    query='?skill_id=mate_1&scope=full_line&difficulty=1'
    def profile():return checked(c.get('/api/adaptive/skills/profile'+query))['profile'][0]
    assert profile()['raw_count']==0
    task=checked(c.post('/api/exercises/start',json={'exercise_id':243}))
    assert task['mode']=='SOURCE_LINE'
    sid=task['session_id']
    if outcome=='hint':checked(c.post('/api/exercises/hint',json={'session_id':sid}))
    if outcome=='revealed':checked(c.get(f'/api/exercises/{sid}/tree'))
    else:assert checked(c.post('/api/exercises/attempt',json={'session_id':sid,'move':'a1a3'}))['is_checkmate']
    r=profile();s=int(outcome=='independent')
    assert r['raw_count']==1 and r['weighted_successes']==s
    assert r['mastery_score']==pytest.approx((s+2)/5) and r['confidence_score']==pytest.approx(1/11)
    assert r['weakness_score'] is None
    task=checked(c.post('/api/exercises/start',json={'exercise_id':243}))
    checked(c.post('/api/exercises/attempt',json={'session_id':task['session_id'],'move':'a1a3'}))
    assert profile()['raw_count']==1 and profile()['weighted_successes']==s
    diag=checked(c.get('/api/adaptive/skills/diagnostics'+query))
    assert diag['included']==1 and diag['excluded']==1 and diag['reasons']=={'repeat':1}
