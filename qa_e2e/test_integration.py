import uuid

def test_INT_idempotent_hint(trainer):
    t = trainer
    t.start()
    payload = {'session_id': t.sid, 'request_id': str(uuid.uuid4())}
    a = t.api('/exercises/hint', 'POST', payload)
    b = t.api('/exercises/hint', 'POST', payload)
    assert a == b
    t.attempt(hints_count=1)
    assert t.event_types().count('hint_requested') == 1

def test_INT_network_recovery(trainer):
    from playwright.sync_api import expect
    t = trainer
    t.start()
    t.p.context.set_offline(True)
    try:
        t.loc('hintBtn').click()
        t.p.wait_for_function('!learningBusy')
        t.attempt(hints_count=0)
    finally:
        t.p.context.set_offline(False)
    expect(t.loc('hintBtn')).to_be_enabled()
    t.hint()
    t.attempt(hints_count=1)
    t.solve()
    t.attempt(status='solved_assisted')
import os, pytest

@pytest.mark.skipif(os.environ.get('QA_TIMEOUT') != '1', reason='Opt in: actual 1800-second server timeout')
def test_INT_abandoned_tab_timeout(trainer, browser):
    from .pages.trainer import rows
    import time
    t = trainer
    t.start()
    aid = t.aid
    t.p.close()
    deadline = time.monotonic() + 1900
    while time.monotonic() < deadline:
        r = rows(t.db, 'SELECT status FROM task_attempts WHERE id=?', (aid,))[0]
        if r['status'] == 'interrupted':
            break
        time.sleep(10)
    assert r['status'] == 'interrupted', r
