"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

def test_SP_E2E_14_difficulty(sp):
    t,c,q=sp;x=tactical(c,'подвійний удар',1);y=next(y for y in c.pool(topic='подвійний удар',mate=None,difficulty=2,scope='first_move') if y['position_hash']!=x['position_hash']);play(t,x,first=1);play(t,y,'hint',first=1);q.check([ev(x)],skill='fork',difficulty=1);q.check([ev(y,0)],skill='fork',difficulty=2)


