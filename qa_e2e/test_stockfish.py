from playwright.sync_api import expect

def test_SF_SOLVE_navigation(trainer):
    t = trainer
    t.start(mate=2)
    r = t.engine()
    n = len(r['timeline']) - 1
    assert n > 0
    expect(t.loc('historyCounter')).to_have_text(f'{n} / {n}')
    t.loc('historyPrev').click()
    expect(t.loc('historyCounter')).to_have_text(f'{n - 1} / {n}')
    t.attempt(stockfish_used=1, status='solution_revealed')
