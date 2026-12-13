"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

@pytest.mark.parametrize('action,success,num', [('wrong',1,5),('hint',0,6),('reveal',0,7),('engine',0,8)],ids=['SP_E2E_05_wrong','SP_E2E_06_hint','SP_E2E_07_solution','SP_E2E_08_stockfish'])
def test_SP_E2E_05_08_assistance(sp,action,success,num):
    t,c,q=sp;x=c.cohort()[0];a=play(t,x,action,first=1);q.check([ev(x,success)],step=f'SP_E2E_{num:02}',attempts=[a]);check_diag(t,1,1)
    if action=='engine':assert a['stockfish_used']==1
    if action=='reveal':assert a['solution_viewed']==1


def test_SP_E2E_09_abandon(sp):
    t,c,q=sp;x,y=c.cohort()[:2];t.start(x);aid=t.aid;t.move(x['wrong'][0],False);play(t,y,first=1);t.attempt(aid,status='abandoned');q.check([ev(y)],attempts=attempts(t));check_diag(t,2,1,abandoned=1)


def test_SP_E2E_08_stockfish_play_from(sp):
    t,c,q=sp;x=c.cohort()[0];t.start(x);aid=t.aid;t.play_from()
    t.attempt(aid,status='abandoned',stockfish_used=1);assert 'stockfish_play_from' in t.event_types(aid)
    q.check([]);check_diag(t,1,0,abandoned=1)
