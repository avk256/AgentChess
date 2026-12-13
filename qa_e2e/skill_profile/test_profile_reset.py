"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

def test_SP_E2E_30_reset(sp):
    t,c,q=sp;x=c.cohort()[0];play(t,x,first=1);s=t.open_section('Мій прогрес');b=s.get_by_role('button',name='Скинути статистику та розв’язані задачі',exact=True)
    def confirm(d):d.accept('СКИНУТИ') if d.type=='prompt' else d.accept()
    t.p.on('dialog',confirm)
    try:t.response('/api/progress/reset$',b.click,'POST')
    finally:t.p.remove_listener('dialog',confirm)
    assert attempts(t)==[];q.check([]);check_diag(t,0,0)


