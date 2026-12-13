from playwright.sync_api import expect

def test_AUTH_registration_login_logout(trainer):
    t = trainer
    t.auth('register', code=409)
    t.auth('login', 'incorrect-password', 401)
    t.auth('login')
    t.p.reload()
    expect(t.loc('authStatus')).to_have_text('Увійшли: ' + t.username)
    t.drawer()
    old_token = t.p.evaluate("localStorage.getItem('agentchess_token')")
    assert old_token
    t.response('/api/auth/logout$', lambda: t.btn('Вийти').click(), 'POST', reloads=True)
    expect(t.loc('authStatus')).not_to_contain_text(t.username)
    assert t.p.evaluate("localStorage.getItem('agentchess_token')") is None
    r = t.p.request.get(t.url + '/api/users/me', headers={'Authorization': 'Bearer ' + old_token})
    assert r.status == 401
    t.auth('login')
