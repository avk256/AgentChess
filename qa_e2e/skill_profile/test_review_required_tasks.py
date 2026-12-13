"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

@pytest.mark.parametrize('action',['clean','hint'])
def test_SP_E2E_04_review_243(sp,action):
    t,c,q=sp;x=c.by_id[243];baseline=fixture('reference_tasks.json')['groups']['J'][0];assert x['task_fingerprint']==baseline['task_fingerprint'];assert x['readiness']=='REVIEW_REQUIRED' and x['eligible'] and x['line']==['a1a3']
    play(t,x,action,first=1);e=[ev(x,int(action=='clean'))];q.check(e,scope='full_line');play(t,x,first=0);q.check(e,scope='full_line');check_diag(t,2,1,repeat=1)


def test_SP_E2E_04_other_valid_review(sp):
    t,c,q=sp;x=next(x for x in c.pool(scope='full_line',readiness='REVIEW_REQUIRED') if x['id']!=243)
    play(t,x,first=1);q.check([ev(x)],scope='full_line');check_diag(t,1,1)


@pytest.mark.parametrize('kind',[1,2,3])
def test_SP_E2E_04_review_excluded(sp,kind):
    t,c,q=sp;xs=[x for x in c.pool(mate=kind,difficulty=None,scope='full_line',eligible=False,readiness='REVIEW_REQUIRED') if kind==1 or x['ends_in_mate']]
    assert xs,f'No negative control mate {kind}'
    x=xs[0];play(t,x,'clean',first=1);q.check([],skill=f'mate_{kind}',scope=x['scope'],difficulty=x['difficulty']);check_diag(t,1,0,**{('mate_unverified_line' if kind==1 else 'mate_validation_not_supported'):1})


