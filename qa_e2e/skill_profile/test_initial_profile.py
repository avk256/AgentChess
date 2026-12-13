"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

def test_SP_E2E_01_empty(sp):
    t,c,q=sp;assert attempts(t)==[];q.check([],step='registration');check_diag(t,0,0)
    p=ProfilePage(t).open(None,None,None);expect(t.loc('spBody')).to_contain_text('Поки немає достатніх даних');p.close()


