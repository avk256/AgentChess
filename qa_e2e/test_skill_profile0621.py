"""Real exercise #243; fresh browser user for each outcome."""
import json
import pytest
from playwright.sync_api import expect
from .pages.trainer import rows

@pytest.mark.parametrize('assisted',[False,True])
def test_real_mate_243_profile(trainer,assisted):
    t=trainer
    task=rows(t.db,'''SELECT e.*,r.mainline_json FROM cdb_exercises e JOIN cdb_records r ON r.id=e.record_id WHERE e.id=243''')[0]
    assert task['readiness']=='REVIEW_REQUIRED' and task['mate_in']==1
    task['line']=json.loads(task['mainline_json']);assert task['line']==['a1a3']
    assert t.start(task=task)['mode']=='SOURCE_LINE'
    if assisted:t.hint()
    assert t.solve()['is_checkmate']
    t.attempt(status='solved_assisted' if assisted else 'solved_clean',telemetry_complete=1,first_exposure=1)
    def check():
        a=t.api('/adaptive/skills/profile?skill_id=mate_1&scope=full_line&difficulty=1')['profile'][0]
        assert a['raw_count']==1 and a['weighted_count']==1 and a['weighted_successes']==(0 if assisted else 1)
        assert a['mastery_score']==pytest.approx(.4 if assisted else .6) and a['confidence_score']==pytest.approx(1/11)
        assert a['weakness_score'] is None
    check();t.start(task=task);t.solve();check()
    t.open_section('Мій прогрес');t.btn('Мої навички').click()
    expect(t.loc('spBody')).to_contain_text('Діагностика профілю')
    t.loc('spSkill').select_option('mate_1');t.loc('spScope').select_option('full_line');t.loc('spDiff').select_option('1')
    t.loc('sp062Filters').get_by_role('button',name='Оновити').click()
    expect(t.loc('spBody').locator('.sp-cell')).to_have_count(1)
    expect(t.loc('spBody').locator('.sp-cell')).to_contain_text('40.0%' if assisted else '60.0%')
    t.loc('spBody').locator('.sp-cell').click()
    expect(t.loc('spDetail')).to_contain_text('Достатність даних (C) 9.1%')
    expect(t.loc('spDetail')).to_contain_text('Повторна задача')
    t.loc('spBody').get_by_role('button',name='Переглянути спроби').click()
    expect(t.loc('spBody')).to_contain_text('задача 243')
