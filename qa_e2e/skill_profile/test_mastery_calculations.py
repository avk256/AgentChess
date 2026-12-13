"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

def test_SP_E2E_02_first(sp):
    t,c,q=sp;x=c.cohort()[0];a=play(t,x,first=1);q.check([ev(x)],attempts=[a]);check_diag(t,1,1)


def test_SP_E2E_03_sequence(sp):
    t,c,q=sp;xs=c.cohort();e=[];a=[];q.check(e,step='0')
    for i,step in enumerate(fixture('reference_scenarios.json')['SP_E2E_03'],1):
        idx,action=step['task_index'],step['action'];x=xs[idx]
        if action=='free':
            before=attempts(t);t.tracking(False);assert t.start(x)['attempt_id'] is None;t.solve();t.tracking(True);assert attempts(t)==before
        else:
            a.append(play(t,x,action,first=0 if i==4 else 1))
            if i!=4:e.append(ev(x,int(action=='clean')))
        r=q.check(e,step=str(i),attempts=a);expected=fixture('expected_results.json')['SP_E2E_03'][i];assert (r['weighted_count'],r['weighted_successes'])==(expected['N'],expected['S'])


