"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

from .helpers.controlled_tasks import clone_task, record_fixtures

@pytest.mark.parametrize('index',range(5))
def test_SP_E2E_11_duplicates(sp,index):
    t,c,q=sp
    pairs=c.duplicate_pairs()
    if index<len(pairs):
        x,y=pairs[index];origin='natural'
    else:
        x=c.cohort()[index];y=clone_task(t.db,x);origin='QA-only clone'
    assert x['id']!=y['id'] and x['record_id']!=y['record_id']
    if origin=='QA-only clone':assert x['source_id']!=y['source_id']
    assert x['task_fingerprint']==y['task_fingerprint'] and x['position_hash']==y['position_hash']
    # Test both orders and opposite outcomes; the repeat cannot replace first evidence.
    if index in (2,3):x,y=y,x
    first_action='hint' if index in (1,3) else 'clean'
    second_action='clean' if first_action=='hint' else 'hint'
    success=int(first_action=='clean')
    mapping=rows(t.db,"SELECT skill_id FROM task_skills WHERE exercise_id=? AND is_primary=1 AND status='mapped'",(x['id'],));assert len(mapping)==1
    skill=mapping[0]['skill_id'];e=[ev(x,success)]
    record_fixtures(q,origin,[x,y])
    q.write(dict(step=f'{origin}: {x["id"]} / {y["id"]}',records=[]))
    a=play(t,x,first_action,first=1);q.check(e,skill=skill,scope=x['scope'],difficulty=x['difficulty'],step='first')
    b=play(t,y,second_action,first=0);assert a['exercise_id']!=b['exercise_id'] and b['attempt_number']==1
    q.check(e,skill=skill,scope=x['scope'],difficulty=x['difficulty'],step='duplicate');d=check_diag(t,2,1,repeat=1)
    assert {i['attempt_id']:i['reason'] for i in d['items']}=={a['id']:None,b['id']:'repeat'}
    evidence=t.api(BASE+'/profile/'+skill+'/evidence?'+query(skill,x['scope'],x['difficulty']))
    assert evidence['total']==1 and evidence['items'][0]['attempt_id']==a['id']


def test_SP_E2E_12_catalogue_exposure(sp):
    t,c,q=sp;x=c.cohort()[0];t.catalog_topic('мат');r=t.response('/api/exercises/catalog$',lambda:t.loc('catSource').select_option(str(x['source_id'])),'GET',query={'source_id':x['source_id']});t.wait_catalog(r);t.loc('catNumberInput').fill(str(x['original_id']))
    r=t.response('/api/exercises/catalog$',lambda:t.btn('Знайти').click(),'GET',query={'original_id':x['original_id']});t.wait_catalog(r);assert any(i['id']==x['record_id'] for i in r['items'])
    assert t.api('/adaptive/exposures');play(t,x,first=0);q.check([]);check_diag(t,1,0,repeat=1)


