"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

def test_SP_E2E_21_free(sp):
    t,c,q=sp;x,y=c.cohort()[:2];play(t,x,first=1);before=attempts(t);t.tracking(False);assert t.start(y)['attempt_id'] is None;t.solve();assert attempts(t)==before;t.tracking(True);q.check([ev(x)]);check_diag(t,1,1)


