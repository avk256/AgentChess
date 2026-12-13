from .pages.trainer import snapshot

def test_FREE_DB_no_persistence(trainer):
    t = trainer
    t.tracking(False)
    before = snapshot(t.db)
    r = t.start()
    assert r['attempt_id'] is None
    t.move(t.task['wrong'][0], False)
    t.hint()
    t.solve()
    t.restart()
    t.reveal()
    t.engine()
    t.play_from()
    assert snapshot(t.db) == before
    t.tracking(True)
    t.start()
    t.attempt(status='started')

def test_MODE_interrupt_and_persist(trainer):
    t = trainer
    t.start()
    old = t.aid
    t.tracking(False)
    t.attempt(old, status='interrupted')
    t.start()
    assert t.aid is None
    t.tracking(True)
    t.start()
    assert t.aid != old
    t.attempt(status='started')

def test_TEMP_workspace_lifecycle(trainer):
    import os
    from pathlib import Path
    from .pages.trainer import rows
    t = trainer
    t.tracking(False)
    t.start()
    path = Path(os.environ.get('QA_TEMP_DB', 'runtime/untracked.sqlite3')).resolve()
    assert path.is_file(), f'Expected disk temporary store: {path}'
    assert rows(path, 'SELECT id FROM exercise_sessions WHERE user_id=?', (t.uid,)) == [{'id': t.sid}]
    t.move(t.task['wrong'][0], False)
    assert len(rows(path, 'SELECT * FROM attempts WHERE user_id=?', (t.uid,))) == 1
    old = t.sid
    t.restart()
    assert old != t.sid
    assert rows(path, 'SELECT id FROM exercise_sessions WHERE user_id=?', (t.uid,)) == [{'id': t.sid}]
    t.start(mate=2)
    assert rows(path, 'SELECT id FROM exercise_sessions WHERE user_id=?', (t.uid,)) == [{'id': t.sid}]
    t.tracking(True)
    for table in ('exercise_sessions', 'attempts', 'games', 'stockfish_solutions'):
        assert not rows(path, f'SELECT * FROM {table} WHERE user_id=?', (t.uid,))

def test_FREE_export_and_catalog(trainer):
    import json
    from playwright.sync_api import expect
    t = trainer
    t.history()
    before = json.loads(t.export('JSON: повна історія'))
    t.close_history()
    t.tracking(False)
    t.start()
    t.move(t.task['wrong'][0], False)
    t.hint()
    t.solve()
    r = t.catalog_topic('мат')
    assert r['items']
    expect(t.loc('catalog').locator('.sourceCard').first).to_be_visible()
    t.response(f"/api/catalog/{r['items'][0]['id']}/solution$", lambda: t.loc('catalog').get_by_role(
        'button', name='Показати авторську відповідь').first.click(), 'GET')
    expect(t.loc('catalog').locator('pre').first).to_be_visible()
    expect(t.loc('catalog').locator('pre').first).to_contain_text('Головна лінія')
    t.drawer(False)
    t.history()
    after = json.loads(t.export('JSON: повна історія'))
    assert all((before[k] == after[k] for k in ('attempts', 'events', 'progress', 'exposures')))

def test_MODE_stale_tab(trainer):
    t = trainer
    t.start()
    old = t.aid
    sid = t.sid
    other = t.p.context.new_page()
    try:
        from .pages.trainer import Trainer
        b = Trainer(other, t.url, t.db)
        b.username = t.username
        b.uid = t.uid
        b.open()
        from playwright.sync_api import expect
        expect(b.loc('authStatus')).to_have_text('Увійшли: ' + t.username)
        expect(b.loc('trackingToggle')).to_have_attribute('data-enabled', 'true')
        b.tracking(False)
        t.attempt(old, status='interrupted')
        before = snapshot(t.db)
        payload = {'session_id': sid, 'request_id': __import__('uuid').uuid4().hex}
        token = t.p.evaluate("localStorage.getItem('agentchess_token')")
        r = t.p.request.post(t.url + '/api/exercises/hint', data=payload, headers={'Authorization': 'Bearer ' + token})
        assert r.status in (404, 409)
        assert snapshot(t.db) == before
    finally:
        other.close()
