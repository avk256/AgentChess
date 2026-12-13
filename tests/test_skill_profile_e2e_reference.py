from qa_e2e.skill_profile.helpers.reference_model import Evidence,profile,auxiliary
import pytest

@pytest.mark.parametrize('n,s,m,c',[(0,0,None,0),(1,1,.6,1/11),(2,2,4/6,2/12),(3,2,4/7,3/13),(4,3,5/8,4/14),(5,3,5/9,5/15),(6,4,.6,6/16),(10,8,10/14,.5),(40,27,29/44,.8)])
def test_reference_formula(n,s,m,c):
    r=profile([Evidence(str(i),int(i<s)) for i in range(n)]);assert r['mastery_score']==pytest.approx(m) if m is not None else r['mastery_score'] is None
    assert r['confidence_score']==pytest.approx(c);assert r['weighted_successes']==s;assert r['weighted_count']==n

def test_reference_dedup_and_weight():
    r=profile([Evidence('a',0),Evidence('a',1),Evidence('b',1,.5)]);assert r['raw_count']==2;assert r['weighted_count']==1.5;assert r['weighted_successes']==.5;assert r['weakness_score'] is None

def test_reference_trend():
    r=profile([Evidence(str(i),int(i<12 or 20<=i<35)) for i in range(40)]);assert r['windows']==[.6,.75];assert r['trend']==pytest.approx(15);assert r['weakness_score']==pytest.approx(15/44)

def test_reference_aux():
    a=[dict(status='solved_with_errors',active_seconds=10,mistakes_count=1,user_moves_count=2),dict(status='solved_assisted',active_seconds=20,mistakes_count=0,user_moves_count=1)]
    assert auxiliary(a)=={'I':.5,'H':.5,'E':1/3,'Tmedian':10}
