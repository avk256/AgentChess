"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

def test_SP_E2E_15_scope(sp):
    t,c,q=sp;y=c.by_id[243];x=next(x for x in c.cohort() if x['position_hash']!=y['position_hash']);play(t,x,first=1);play(t,y,'hint',first=1);q.check([ev(x)]);q.check([ev(y,0)],scope='full_line');p=ProfilePage(t).open('mate_1',None,1);sections=t.loc('spBody').locator('.sp-scope-section');expect(sections).to_have_count(2);expect(sections.nth(0)).to_contain_text('60.0%');expect(sections.nth(1)).to_contain_text('40.0%');p.close()


