"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

def test_SP_E2E_18_and_SP_E2E_19_thresholds(sp):
    t,c,q=sp;e=[]
    for i,x in enumerate(c.cohort()[:10],1):
        play(t,x,'clean' if i<=8 else 'hint',first=1);e.append(ev(x,int(i<=8)))
        if i in (1,9,10):q.check(e,step=f'N={i}')
    assert get(t)['weakness_score']==pytest.approx(1-10/14)


