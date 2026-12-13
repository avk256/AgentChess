from playwright.sync_api import expect

def test_MOBILE_viewport(trainer):
    t = trainer
    t.p.set_viewport_size({'width': 390, 'height': 844})
    t.drawer()
    expect(t.loc('drawerBackdrop')).to_be_visible()
    t.drawer(False)
    t.drawer()  # Verify the menu can be reopened through the normal UI.
    t.start()
    expect(t.loc('drawerToggle')).to_have_attribute('aria-expanded', 'false')
    assert t.loc('board').bounding_box()['width'] <= 390
    t.hint()
    t.solve()
    t.history()
    assert t.loc('learningHistory').bounding_box()['width'] <= 390
    t.close_history()
    t.p.set_viewport_size({'width': 844, 'height': 390})
    assert t.loc('board').bounding_box()['width'] <= 844

def test_MOBILE_touch(browser, qa_url, qa_db):
    from .pages.trainer import Trainer
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, device_scale_factor=2)
    try:
        t = Trainer(ctx.new_page(), qa_url, qa_db)
        t.open()
        t.register()
        t.start()
        expect(t.loc('drawerToggle')).to_have_attribute('aria-expanded', 'false')
        expect(t.loc('drawerBackdrop')).to_be_hidden()
        m = t.task['line'][0]
        r = t.response('/api/exercises/attempt$', lambda: (t.square(m[:2]).tap(), t.square(m[2:4]).tap()), 'POST')
        assert r['finished'] and r['correct']
        t.attempt(status='solved_clean')
        t.history()
        assert t.loc('learningHistory').bounding_box()['width'] <= 390
    finally:
        ctx.close()
