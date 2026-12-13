"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

@pytest.mark.parametrize('fmt',['JSON','CSV'],ids=['SP_E2E_28_JSON','SP_E2E_29_CSV'])
def test_SP_E2E_28_29_export(sp,fmt):
    t,c,q=sp;x=c.cohort()[0];play(t,x,first=1);p=ProfilePage(t).open();raw=t.export(fmt)
    if fmt=='JSON':r=json.loads(raw)['profile'][0]
    else:r=next(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    for k,v in profile([ev(x)]).items():
        if k=='windows' or k not in r:continue
        val=r[k];val=(None if val=='' else float(val)) if fmt=='CSV' and (v is None or isinstance(v,(int,float))) else val;assert equal(val,v),(k,val,v)
    p.close()


