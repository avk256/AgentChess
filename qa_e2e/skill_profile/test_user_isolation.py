"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

def test_SP_E2E_22_isolation(sp,browser):
    t,c,q=sp;x=c.cohort()[0];play(t,x,first=1)
    with new_user(browser,t.url,t.db) as b:
        assert get(b)['raw_count']==0;play(b,x,'hint',first=1);assert get(b)['mastery_score']==pytest.approx(.4);assert get(t)['mastery_score']==pytest.approx(.6)
        b.api(BASE+'/profile?user_id='+str(t.uid),code=422)
    q.check([ev(x)])


def test_SP_E2E_33_relogin(sp):
    t,c,q=sp;x=c.cohort()[0];play(t,x,first=1);t.drawer();t.response('/api/auth/logout$',lambda:t.btn('Вийти').click(),'POST',reloads=True);t.auth('login');q.check([ev(x)]);check_diag(t,1,1)


