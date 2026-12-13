from playwright.sync_api import expect

def test_SP12_live_profile(trainer):
    t=trainer;t.open_section('Мій прогрес');t.btn('Мої навички').click()
    expect(t.loc('spBody')).to_contain_text('Поки немає достатніх даних')
    t.loc('sp062Dialog').get_by_role('button',name='Закрити ✕').click()
    t.start();t.solve();t.open_section('Мій прогрес');t.btn('Мої навички').click()
    t.loc('spSkill').select_option('mate_1');t.loc('spScope').select_option('first_move');t.loc('sp062Filters').get_by_role('button',name='Оновити').click()
    expect(t.loc('spError')).to_have_text('')
    expect(t.loc('spBody')).to_contain_text('60.0%')
    t.p.set_viewport_size({'width':390,'height':844});assert t.loc('sp062Dialog').bounding_box()['width']<=390
    with t.p.expect_download() as d:t.loc('sp062Dialog').get_by_role('button',name='CSV',exact=True).click()
    assert d.value.suggested_filename.endswith('.csv')
