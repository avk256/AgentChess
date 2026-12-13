from playwright.sync_api import expect

def test_NAV_three_plies(trainer):
    t = trainer
    t.start(mate=2)
    t.solve()
    expect(t.loc('historyCounter')).to_have_text('3 / 3')
    before = t.attempt()
    for i in (2, 1, 0):
        t.loc('historyPrev').click()
        expect(t.loc('historyCounter')).to_have_text(f'{i} / 3')
    expect(t.loc('historyPrev')).to_be_disabled()
    for i in (1, 2, 3):
        t.loc('historyNext').click()
        expect(t.loc('historyCounter')).to_have_text(f'{i} / 3')
    expect(t.loc('historyNext')).to_be_disabled()
    assert before == t.attempt()
