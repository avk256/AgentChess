import os, time, pytest
from playwright.sync_api import expect

def test_TIME_local_clock(trainer):
    t = trainer
    expect(t.loc('learningClock')).to_contain_text('Europe/Kyiv')
    local = t.p.evaluate("new Date().toLocaleDateString('uk-UA')")
    expect(t.loc('learningClock')).to_contain_text(local)
    t.start()
    t.solve()
    t.history()
    r = t.attempt()
    stamp = t.p.evaluate("v=>new Date(v).toLocaleString('uk-UA',{year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false})", r['started_at'])
    expect(t.loc('lsTable')).to_contain_text(stamp)

@pytest.mark.skipif(os.environ.get('QA_LONG') != '1', reason='Opt in: real-time 150-second timing experiment')
def test_TIME_active_vs_history(trainer):
    t = trainer
    t.start()
    t.p.wait_for_timeout(60000)
    t.history()
    t.p.wait_for_timeout(60000)
    t.close_history()
    t.p.wait_for_timeout(30000)
    t.solve()
    r = t.attempt()
    assert 135 <= r['duration_seconds'] <= 180
    assert 65 <= r['active_seconds'] <= 115
    before = r['active_seconds']
    t.p.wait_for_timeout(30000)
    t.attempt(active_seconds=before)
