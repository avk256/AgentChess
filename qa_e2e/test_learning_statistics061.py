from playwright.sync_api import expect


def test_LS09_dashboard(trainer):
    t=trainer
    t.open_section('Мій прогрес')
    t.btn('Статистика навчання').click()
    expect(t.loc('ls061Body')).to_contain_text('Немає зареєстрованих спроб')
    t.loc('ls061Dialog').get_by_role('button',name='Закрити ✕').click()
    t.start();t.solve();t.open_section('Мій прогрес');t.btn('Статистика навчання').click()
    expect(t.loc('ls061Body')).to_contain_text('100.0%')
    t.loc('ls061Scope').select_option('first_move')
    t.loc('ls061Dialog').get_by_role('button',name='Оновити',exact=True).click()
    expect(t.loc('ls061Error')).to_have_text('')
    with t.p.expect_download() as d:
        t.loc('ls061Dialog').get_by_role('button',name='CSV',exact=True).click()
    assert d.value.suggested_filename.endswith('.csv')
    t.p.set_viewport_size({'width':390,'height':844})
    assert t.loc('ls061Dialog').bounding_box()['width']<=390
    t.loc('ls061Dialog').get_by_role('button',name='Історія навчання').click()
    expect(t.loc('ls061HistoryNote')).to_be_visible()
    expect(t.loc('lsTable').locator('tbody tr')).to_have_count(1)
