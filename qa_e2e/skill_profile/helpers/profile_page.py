from playwright.sync_api import expect

class ProfilePage:
    def __init__(self,t):self.t=t
    def close(self):
        if self.t.loc('sp062Dialog').is_visible():self.t.loc('sp062Dialog').get_by_role('button',name='Закрити ✕').click()
    def open(self,skill='mate_1',scope='first_move',difficulty=1,period='all',window=20):
        t=self.t
        if not t.loc('sp062Dialog').is_visible():
            t.open_section('Мій прогрес');t.btn('Мої навички').click()
            expect(t.loc('spBody')).to_contain_text('Діагностика профілю')
        t.loc('spSkill').select_option(skill or '');t.loc('spScope').select_option(scope or '');t.loc('spDiff').select_option(str(difficulty) if difficulty else '')
        t.loc('spPeriod').select_option(period);t.loc('spWindow').fill(str(window));self.refresh()
        return self
    def refresh(self):
        t=self.t
        t.response('/api/adaptive/skills/profile$',lambda:t.loc('sp062Filters').get_by_role('button',name='Оновити').click(),'GET')
        expect(t.loc('spError')).to_have_text('');expect(t.loc('spBody')).to_contain_text('Діагностика профілю')
    def cell(self):
        c=self.t.loc('spBody').locator('.sp-cell');expect(c).to_have_count(1);return c
    def detail(self):
        self.cell().click();expect(self.t.loc('spDetail')).to_contain_text('Докази (');return self.t.loc('spDetail')
    def diagnostic(self):
        self.t.loc('spBody').get_by_role('button',name='Переглянути спроби').click();return self.t.loc('spBody')
