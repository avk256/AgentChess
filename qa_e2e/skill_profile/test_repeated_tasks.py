"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

def test_SP_E2E_10_repeat(sp):
    t,c,q=sp;x=c.cohort()[0];play(t,x,'hint',first=1);q.check([ev(x,0)]);play(t,x,first=0);q.check([ev(x,0)],attempts=attempts(t));check_diag(t,2,1,repeat=1)


