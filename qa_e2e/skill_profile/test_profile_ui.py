"""Scenario checks against the actual AgentChess UI and database."""
from .scenario_common import *

def test_SP_E2E_23_dates(sp):
    t,c,q=sp;x=c.cohort()[0];a=play(t,x,first=1);dt=datetime.fromisoformat(a['finished_at']);before=(dt-timedelta(seconds=1)).isoformat();after=(dt+timedelta(seconds=1)).isoformat();q.check([ev(x)],ui=False,date_from=before,date_to=after);q.check([],ui=False,date_from=after)
    p=ProfilePage(t).open();t.loc('spFrom').fill('2000-01-01');t.loc('spTo').fill('2000-01-02');p.refresh();expect(p.cell()).to_contain_text('Не оцінено');p.close()


@pytest.mark.parametrize('surface',['heatmap','tree','detail'],ids=['SP_E2E_24_heatmap','SP_E2E_25_tree','SP_E2E_26_detail'])
def test_SP_E2E_24_26_ui(sp,surface):
    t,c,q=sp;x=c.cohort()[0];a=play(t,x,first=1);q.check([ev(x)],attempts=[a]);p=ProfilePage(t).open()
    if surface=='heatmap':expect(p.cell()).to_have_attribute('title','1 задач · Достатність 9.1%')
    elif surface=='tree':
        for summary in t.loc('spBody').locator('summary').all():
            if summary.inner_text().startswith(('Матові задачі','Базові мати')) and not summary.is_visible():continue
            if summary.inner_text().startswith(('Матові задачі','Базові мати')) and not summary.evaluate('(e)=>e.parentElement.open'):summary.click()
        expect(t.loc('spBody').get_by_text('Мат в один хід · Засвоєння 60.0% / достатність 9.1% · 1 задач · Попередня',exact=True)).to_be_visible()
    else:expect(p.detail()).to_contain_text(f'задача {x["id"]}')
    p.close()
    if surface=='tree':
        p=ProfilePage(t).open(None,'first_move',1);t.loc('spOnlyRated').check();expect(t.loc('spError')).to_have_text('');expect(t.loc('spBody')).to_contain_text('Мат в один хід');expect(t.loc('spBody')).not_to_contain_text('Подвійний удар');t.loc('spOnlyRated').uncheck();p.close()


def test_SP_E2E_31_theme(sp):
    t,c,q=sp;x=c.cohort()[0];play(t,x,first=1)
    for theme in ('light','dark'):
        t.drawer();t.loc('uiTheme').select_option(theme);expect(t.p.locator('html')).to_have_attribute('data-ui-theme',theme);t.drawer(False);q.check([ev(x)],step=theme)


def test_SP_E2E_32_mobile(sp):
    t,c,q=sp;x=c.cohort()[0];play(t,x,first=1);t.p.set_viewport_size({'width':390,'height':844});q.check([ev(x)]);p=ProfilePage(t).open();assert t.loc('sp062Dialog').bounding_box()['width']<=390;expect(p.cell()).to_be_visible();p.close()


