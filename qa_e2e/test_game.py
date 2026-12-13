import pytest
from playwright.sync_api import expect

@pytest.mark.parametrize('color', ['white', 'black'])
def test_GAME_start(trainer, color):
    t = trainer
    t.drawer()
    t.loc('mode').select_option('game')
    t.loc('color').select_option(color)
    t.loc('skill').fill('2')
    t.drawer(False)
    r = t.response('/api/games$', lambda: t.btn('▶ Почати / Наступна').click(), 'POST')
    assert r['player_color'] == color
    expect(t.loc('stateLabel')).to_have_text('Партія')
    expect(t.loc('board').locator('[data-square]').first).to_have_attribute('data-square', 'a8' if color == 'white' else 'h1')

def test_GAME_legal_illegal_flip(trainer):
    import chess
    t = trainer
    t.drawer()
    t.loc('mode').select_option('game')
    t.loc('color').select_option('white')
    t.loc('animationSpeed').select_option('0')
    t.drawer(False)
    r = t.response('/api/games$', lambda: t.btn('▶ Почати / Наступна').click(), 'POST')
    gid = r['id']
    expect(t.loc('stateLabel')).to_have_text('Партія')

    def move(m):
        t.square(m[:2]).click()
        t.square(m[2:]).click()
    t.response(f'/api/games/{gid}/moves$', lambda: move('e2e5'), 'POST', 422)
    t.p.wait_for_function('!moveBusy')
    r = t.response(f'/api/games/{gid}/moves$', lambda: move('e2e4'), 'POST')
    t.p.wait_for_function('!moveBusy')
    b = chess.Board()
    b.push_uci('e2e4')
    assert r['reply']
    b.push_uci(r['reply'])
    assert b.fen() == r['fen']
    t.loc('historyBtn').click()
    expect(t.loc('historyReturn')).to_be_visible()
    t.loc('historyReturn').click()
    f = t.response(f'/api/games/{gid}/flip$', lambda: t.loc('flipGameBtn').click(), 'POST')
    assert f['player_color'] == 'black'
    expect(t.loc('board').locator('[data-square]').first).to_have_attribute('data-square', 'h1')
