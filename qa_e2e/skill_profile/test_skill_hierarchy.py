"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

@pytest.mark.parametrize('topic,skill', [('подвійний удар','fork'),('зв’язка','pin'),('відкритий напад','discovered'),('ендшпіль','endgame')])
def test_SP_E2E_13_skills(sp,topic,skill):
    t,c,q=sp;x=c.cohort()[0];y=next(y for y in c.pool(topic=topic,mate=None,difficulty=None,scope=None,eligible=True) if y['position_hash']!=x['position_hash']);play(t,x,first=1);play(t,y,first=1);q.check([ev(x)]);q.check([ev(y)],skill=skill,scope=y['scope'],difficulty=y['difficulty']);check_diag(t,2,2)


def test_SP_E2E_17_hierarchy(sp):
    t,c,q=sp;x,y=c.cohort()[:2];play(t,x,first=1);play(t,y,first=1)
    for s in ('mate_1','mate_basic','mates'):q.check([ev(x),ev(y)],skill=s)
    q.check([],skill='tactics')


def test_SP_E2E_13_multiple_author_variations(sp):
    t,c,q=sp;xs=[x for x in c.tasks if c.standard(x) and x['eligible'] and x['source_variations']>=2 and x['scope']=='full_line']
    if not xs:pytest.skip('No eligible, legally replayable multiple-variation exercise')
    x=xs[0];a=play(t,x,first=1);assert t.started['source_variations']==x['source_variations']
    skill=c.labels[x['id']][0]['skill_id'];q.check([ev(x)],skill=skill,scope=x['scope'],difficulty=x['difficulty'],attempts=[a])
