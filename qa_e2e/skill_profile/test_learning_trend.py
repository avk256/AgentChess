"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

def test_SP_E2E_20_trend(sp):
    t,c,q=sp;e=[]
    for i,x in enumerate(c.cohort()[:40]):
        y=int(i<12 or 20<=i<35);play(t,x,'clean' if y else 'hint',first=1);e.append(ev(x,y))
        if len(e) in (20,30,40):r=q.check(e,step=f'N={len(e)}')
    expected=fixture('expected_results.json')['SP_E2E_20'];assert r['weighted_count']==expected['N'] and r['weighted_successes']==expected['S']
    for k in ('Afirst','mastery_score','confidence_score','weakness_score','trend'):assert r[k]==pytest.approx(expected[k])
    p=ProfilePage(t).open();d=p.detail();expect(d).to_contain_text('динаміка: 15.0 в.п.');bars=d.locator('progress');expect(bars).to_have_count(2);assert [bars.nth(i).evaluate('(el)=>el.value') for i in range(2)]==pytest.approx([.6,.75]);p.close()


