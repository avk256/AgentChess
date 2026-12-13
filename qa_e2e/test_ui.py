from playwright.sync_api import expect

def test_UI_appearance(trainer):
    t = trainer
    t.drawer()
    t.loc('uiTheme').select_option('dark')
    expect(t.p.locator('html')).to_have_attribute('data-ui-theme', 'dark')
    t.loc('boardTheme').select_option('green')
    expect(t.loc('board')).to_have_attribute('data-theme', 'green')
    t.loc('pieceStyle').select_option('letters')
    expect(t.loc('board')).to_have_attribute('data-pieces', 'letters')
    t.loc('animationSpeed').select_option('200')
    t.loc('showAttacks').select_option('on')
    t.loc('coords').select_option('off')
    expect(t.loc('board').locator('.coordinate')).to_have_count(0)
    t.p.reload()
    t.drawer()
    expect(t.loc('uiTheme')).to_have_value('dark')
    expect(t.loc('boardTheme')).to_have_value('green')
    expect(t.loc('animationSpeed')).to_have_value('200')
    expect(t.loc('showAttacks')).to_have_value('on')
    t.loc('coords').select_option('on')
    expect(t.loc('board').locator('.coordinate')).to_have_count(16)
    t.drawer(False)
