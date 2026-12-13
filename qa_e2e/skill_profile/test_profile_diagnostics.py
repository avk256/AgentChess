"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

def test_SP_E2E_27_diagnostics(sp):
    t,c,q=sp;x=c.cohort()[0];play(t,x,first=1);play(t,x,first=0);check_diag(t,2,1,repeat=1);p=ProfilePage(t).open();expect(t.loc('spBody')).to_contain_text('Спроб у вибраному зрізі: 2 · врахованих: 1 · виключених: 1.');expect(p.diagnostic()).to_contain_text('Повторна задача');expect(t.loc('spBody')).to_contain_text(f'задача {x["id"]}');p.close()


