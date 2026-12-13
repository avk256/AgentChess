from .pages.trainer import Trainer

def test_RESET_cancel_confirm(trainer, browser):
    t = trainer
    t.start()
    t.solve()
    ctx = browser.new_context()
    b = Trainer(ctx.new_page(), t.url, t.db)
    try:
        b.open()
        b.register()
        b.start()
        b.solve()
        section = t.open_section('Мій прогрес')
        button = section.get_by_role('button', name='Скинути статистику та розв’язані задачі', exact=True)
        t.p.once('dialog', lambda d: d.dismiss())
        button.click()
        assert len(t.api('/adaptive/attempts')) == 1

        def confirm(d):
            d.accept('СКИНУТИ') if d.type == 'prompt' else d.accept()
        t.p.on('dialog', confirm)
        try:
            t.response('/api/progress/reset$', button.click, 'POST')
        finally:
            t.p.remove_listener('dialog', confirm)
        from playwright.sync_api import expect
        expect(t.loc('resetNotice')).to_contain_text('Скинуто:')
        data = t.api('/adaptive/history/export')
        assert all((not data[k] for k in ('attempts', 'events', 'progress', 'exposures')))
        assert len(b.api('/adaptive/attempts')) == 1
        t.start()
        t.attempt(attempt_number=1)
    finally:
        ctx.close()
