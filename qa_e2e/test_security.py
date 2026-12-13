from .pages.trainer import Trainer

def test_SEC_isolation(trainer, browser):
    a = trainer
    a.start()
    a.solve()
    ctx = browser.new_context()
    b = Trainer(ctx.new_page(), a.url, a.db)
    try:
        b.open()
        b.register()
        assert b.api('/adaptive/attempts') == []
        b.api(f'/adaptive/attempts/{a.aid}', code=404)
        b.api(f'/adaptive/attempts/{a.aid}/events', code=404)
        b.start()
        b.solve()
        assert {r['id'] for r in b.api('/adaptive/history/export')['attempts']} == {b.aid}
        b.tracking(False)
        assert a.api('/settings/training')['statistics_enabled'] is True
    finally:
        ctx.close()
