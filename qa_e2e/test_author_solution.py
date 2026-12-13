from playwright.sync_api import expect

def test_AUTHOR_tree(trainer):
    t = trainer
    t.start(mate=2)
    t.reveal()
    t.attempt(status='solution_revealed')
    expect(t.loc('solNext')).to_be_enabled()
    t.loc('solNext').click()
    t.loc('solPrev').click()
    t.btn('Повернутися до вправи').click()
    expect(t.loc('solutionPanel')).to_be_hidden()
    t.restart()
    t.solve()
    t.reveal()
    t.attempt(status='solved_clean', independent_success=1)
