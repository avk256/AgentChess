from playwright.sync_api import expect

def test_STAT_current_and_detail(trainer):
    t = trainer
    t.start()
    t.move(t.task['wrong'][0], False)
    t.hint()
    t.attempt(mistakes_count=1, hints_count=1)
    expect(t.loc('learningCurrentGrid')).to_contain_text('Підказки')
    t.solve()
    t.details()
    expect(t.loc('lsFields')).to_contain_text('Версія телеметрії')
    expect(t.loc('lsEvents')).to_contain_text('Підказка')

def test_HIST_history_details(trainer):
    t = trainer
    t.start()
    t.solve()
    t.restart()
    t.reveal()
    t.history()
    expect(t.loc('lsTable').locator('tbody tr')).to_have_count(2)
    t.loc('lsTable').get_by_role('button', name='Відкрити').first.click()
    expect(t.loc('lsDetailError')).to_have_text('')
    expect(t.loc('lsRepeats').locator('tbody tr')).to_have_count(2)

def test_HIST_pagination(trainer):
    t = trainer
    t.start()
    t.reveal()
    for _ in range(25):
        t.restart()
        t.reveal()
    t.history()
    expect(t.loc('lsTable').locator('tbody tr')).to_have_count(25)
    expect(t.loc('lsNext')).to_be_enabled()
    t.loc('lsNext').click()
    expect(t.loc('lsTable').locator('tbody tr')).to_have_count(1)
    expect(t.loc('lsNext')).to_be_disabled()
    t.loc('lsPrev').click()
    expect(t.loc('lsTable').locator('tbody tr')).to_have_count(25)
