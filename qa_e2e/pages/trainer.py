import json, sqlite3, uuid, hashlib, re
from contextlib import closing
from urllib.parse import urlsplit, parse_qsl, urlencode, urlunsplit
from playwright.sync_api import expect
TABLES = ('attempts', 'exercise_sessions', 'games', 'stockfish_solutions', 'task_attempts', 'task_attempt_events', 'user_task_progress', 'user_task_exposures', 'learning_requests')

def rows(db, sql, args=()):
    with closing(sqlite3.connect(db.as_uri() + '?mode=ro', uri=True, timeout=15)) as c:
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute(sql, args)]

def snapshot(db):
    with closing(sqlite3.connect(db.as_uri() + '?mode=ro', uri=True, timeout=15)) as c:
        c.execute('BEGIN')
        return {t: hashlib.sha256(repr(c.execute(f'SELECT * FROM "{t}" ORDER BY rowid').fetchall()).encode()).hexdigest() for t in TABLES}

class Trainer:
    password = 'QA-only-060!'

    def __init__(self, page, url, db):
        self.p = page
        self.url = url
        self.db = db
        self.username = 'qa_' + uuid.uuid4().hex[:16]
        self.task = None
        page.set_default_timeout(15000)

    def loc(self, id):
        return self.p.locator('#' + id)

    def btn(self, name):
        return self.p.get_by_role('button', name=name, exact=True)

    def open(self):
        self.p.goto(self.url)
        expect(self.loc('board').locator('[data-square]')).to_have_count(64)

    def drawer(self, opened=True):
        if (self.loc('drawerToggle').get_attribute('aria-expanded') == 'true') != opened:
            if opened:
                self.loc('drawerToggle').click()
            else:
                # The mobile drawer covers the menu toggle; use its own close button.
                self.loc('settingsDrawer').get_by_role(
                    'button', name='Закрити налаштування', exact=True
                ).click()
        expect(self.loc('drawerToggle')).to_have_attribute('aria-expanded', str(opened).lower())
        if opened:
            expect(self.loc('settingsDrawer')).to_be_visible()
        else:
            expect(self.loc('drawerBackdrop')).to_be_hidden()
            expect(self.loc('settingsDrawer')).to_be_hidden()

    def open_section(self, title):
        # CDB and progress are below the board, not inside settingsDrawer.
        self.drawer(False)
        summary = self.p.locator('summary').filter(has_text=re.compile('^' + re.escape(title) + '$'))
        section = self.p.locator('details').filter(has=summary)
        expect(section).to_have_count(1)
        if section.get_attribute('open') is None:
            summary.click()
        expect(section).to_have_js_property('open', True)
        return section

    def response(self, path, action, method=None, code=200, *, reloads=False, query=None):
        def matches(r):
            u = urlsplit(r.url)
            return (re.search(path, u.path) and
                    (method is None or r.request.method == method) and
                    (query is None or all(dict(parse_qsl(u.query)).get(k) == str(v)
                                          for k, v in query.items())))

        if reloads:
            # Register both listeners before the action; reload may keep the same URL.
            # Response bodies can disappear on navigation. Status is still available.
            with self.p.expect_navigation(wait_until='domcontentloaded', timeout=60000):
                with self.p.expect_response(matches, timeout=60000) as pending:
                    action()
                r = pending.value
                assert r.status == code, f'{path}: HTTP {r.status}, expected {code}'
            expect(self.loc('board').locator('[data-square]')).to_have_count(64)
            return r.status

        with self.p.expect_response(matches, timeout=60000) as pending:
            action()
        r = pending.value
        assert r.status == code, f'{urlsplit(r.url).path}: {r.status} {r.text()[:500]}'
        return r.json()

    def wait_ready(self):
        expect(self.loc('authStatus')).to_have_text('Увійшли: ' + self.username)
        expect(self.loc('trackingToggle')).to_have_attribute('data-enabled', re.compile('true|false'))
        self.p.wait_for_function("document.querySelector('#mode option[value=мат]').dataset.topicValue === 'мат' && !document.getElementById('catSource').disabled")

    def catalog_topic(self, topic='мат'):
        self.open_section('Каталог CDB')
        if self.loc('catTopic').input_value() != topic:
            r = self.response('/api/exercises/catalog$',
                              lambda: self.loc('catTopic').select_option(topic),
                              'GET', query={'topic': topic})
        else:
            r = self.response('/api/exercises/catalog$',
                              lambda: self.btn('Знайти').click(),
                              'GET', query={'topic': topic})
        self.wait_catalog(r)
        return r

    def wait_catalog(self, result):
        # Wait for actual rendering, not just arrival of HTTP response headers.
        cards = self.loc('catalog').locator('.sourceCard')
        expect(cards).to_have_count(len(result['items']))
        offset, total = result['offset'], result['total']
        expected = (f'{offset+1}–{min(offset+20,total)} із {total} записів'
                    if total else '0 записів для вибраних фільтрів')
        expect(self.loc('catCount')).to_have_text(expected)
        for i, item in enumerate(result['items']):
            expect(cards.nth(i).locator('strong')).to_have_text(
                f"{item['filename'] or 'CDB'} · запис №{item['original_id'] if item['original_id'] is not None else item['id']} · {item['topic']}"
            )

    def auth(self, kind, password=None, code=200):
        self.drawer()
        self.loc('username').fill(self.username)
        self.loc('password').fill(password or self.password)
        result = self.response('/api/auth/' + kind + '$', lambda: self.btn('Реєстрація' if kind == 'register' else 'Увійти').click(), 'POST', code)
        if code == 200:
            self.wait_ready()
            self.uid = rows(self.db, 'SELECT id FROM users WHERE username=?', (self.username,))[0]['id']
        return result

    def register(self):
        return self.auth('register')

    def api(self, path, method='GET', data=None, code=200):
        token = self.p.evaluate("localStorage.getItem('agentchess_token')")
        r = self.p.request.fetch(self.url + '/api' + path, method=method, data=data, headers={'Authorization': 'Bearer ' + str(token)})
        assert r.status == code, f'{path}: {r.status} {r.text()[:500]}'
        return r.json()

    def pick(self, topic='мат', mate=1):
        import chess
        candidates = rows(self.db, 'SELECT e.*,r.mainline_json,r.original_id,r.source_id FROM cdb_exercises e JOIN cdb_records r ON r.id=e.record_id WHERE e.topic=? ORDER BY e.id', (topic,))
        for x in candidates:
            try:
                b = chess.Board(x['starting_fen'])
                line = json.loads(x['mainline_json'] or '[]')
                answers = json.loads(x['answer_uci'] or '[]')
                if not b.is_valid() or b.is_game_over() or (not line):
                    continue
                if mate == 1 and (x['validation_method'] != 'EXACT_MATE_IN_ONE' or len(line) != 1 or len(answers) != 1):
                    continue
                if mate == 2 and (x['mate_in'] != 2 or len(line) != 3):
                    continue
                if mate is None and x['validation_method'] in ('EXACT_MATE_IN_ONE', 'STOCKFISH_TOP1_GAP') and (len(line) == 1) and (line[0] not in answers):
                    continue
                if len(line) > 13:
                    continue
                if mate is None and len(line) < 1:
                    continue
                replay = b.copy()
                for m in line:
                    replay.push_uci(m)
                if mate in (1, 2) and (not replay.is_checkmate()):
                    continue
                if any((len(m) != 4 for m in line)):
                    continue
                wrong = []
                for m in b.legal_moves:
                    if m.uci() in set(answers + line[:1]) or len(m.uci()) != 4:
                        continue
                    after = b.copy()
                    after.push(m)
                    if not after.is_checkmate():
                        wrong.append(m.uci())
                if len(wrong) < 2:
                    continue
                return {**x, 'line': line, 'wrong': wrong[:2]}
            except (ValueError, TypeError):
                continue
        raise AssertionError(f'No deterministic fixture for {topic}/{mate}')

    def start(self, task=None, topic='мат', mate=1):
        self.task = task or self.pick(topic, mate)
        t = self.task
        self.drawer()
        self.p.wait_for_function("document.querySelector('#mode option[value=мат]').dataset.topicValue === 'мат'")
        self.loc('mode').select_option(t['topic'])
        self.loc('difficulty').select_option('')
        if t['topic'] == 'мат':
            self.loc('mateIn').select_option(str(t['mate_in']) if t['mate_in'] in (1, 2, 3) else '')
        self.loc('animationSpeed').select_option('0')
        self.drawer(False)

        # Only constrain exercise_id. The browser still talks to the real backend.
        def pin(route):
            u = urlsplit(route.request.url)
            q = dict(parse_qsl(u.query))
            q['exercise_id'] = str(t['id'])
            route.continue_(url=urlunsplit(u._replace(query=urlencode(q))))
        self.p.route('**/api/exercises/next?*', pin)
        try:
            r = self.response('/api/exercises/next$', lambda: self.btn('▶ Почати / Наступна').click())
        finally:
            self.p.unroute('**/api/exercises/next?*', pin)
        assert r['id'] == t['id']
        self.started = r
        self.aid = r.get('attempt_id')
        self.sid = r['session_id']
        expect(self.loc('hintBtn')).to_be_enabled()
        self.p.wait_for_function('!learningBusy && !moveBusy')
        return r

    def square(self, s):
        return self.loc('board').locator(f'[data-square="{s}"]')

    def move(self, uci, correct=True, drag=False, code=200):

        def action():
            a, b = (self.square(uci[:2]), self.square(uci[2:4]))
            if drag:
                x, y = (a.bounding_box(), b.bounding_box())
                m = self.p.mouse
                m.move(x['x'] + x['width'] / 2, x['y'] + x['height'] / 2)
                m.down()
                m.move(y['x'] + y['width'] / 2, y['y'] + y['height'] / 2, steps=12)
                m.up()
            else:
                a.click()
                b.click()
        r = self.response('/api/exercises/attempt$', action, 'POST', code)
        self.p.wait_for_function('!moveBusy && !learningBusy')
        if code == 200:
            assert r['correct'] is correct, r
        return r

    def solve(self):
        for uci in self.task['line'][::2]:
            r = self.move(uci)
        assert r['finished']
        return r

    def hint(self):
        r = self.response('/api/exercises/hint$', lambda: self.loc('hintBtn').click(), 'POST')
        self.p.wait_for_function('!learningBusy')
        return r

    def reveal(self):
        self.response('/api/exercises/[^/]+/tree$', lambda: self.loc('solutionBtn').click())
        expect(self.loc('solutionPanel')).to_be_visible()

    def restart(self):
        self.p.once('dialog', lambda d: d.accept())
        r = self.response('/api/exercises/reset-current$', lambda: self.loc('resetCurrentBtn').click(), 'POST')
        self.aid = r.get('attempt_id')
        self.sid = r['session_id']
        expect(self.loc('hintBtn')).to_be_enabled()
        self.p.wait_for_function('!learningBusy && !moveBusy')
        return r

    def tracking(self, enabled):
        if self.loc('trackingToggle').get_attribute('data-enabled') != str(enabled).lower():
            self.p.once('dialog', lambda d: d.accept())
            # Header is inaccessible while the mobile overlay is open.
            self.drawer(False)
            self.response('/api/settings/training$', lambda: self.loc('trackingToggle').click(), 'PATCH', reloads=True)
            self.wait_ready()
            expect(self.loc('trackingToggle')).to_have_attribute('data-enabled', str(enabled).lower(), timeout=20000)
            assert self.api('/settings/training')['statistics_enabled'] is enabled

    def attempt(self, aid=None, **expected):
        r = rows(self.db, 'SELECT * FROM task_attempts WHERE id=? AND user_id=?', (aid or self.aid, self.uid))[0]
        for k, v in expected.items():
            assert r[k] == v, f'{k}: {r[k]!r} != {v!r}'
        return r

    def events(self, aid=None):
        return rows(self.db, 'SELECT * FROM task_attempt_events WHERE attempt_id=? ORDER BY sequence_number', (aid or self.aid,))

    def event_types(self, aid=None):
        return [e['event_type'] for e in self.events(aid)]

    def history(self):
        self.btn('Історія спроб').click()
        expect(self.loc('lsError')).to_have_text('')
        expect(self.loc('learningHistory')).to_be_visible()

    def close_history(self):
        self.btn('Закрити ✕').click()

    def details(self):
        self.loc('learningCurrentDetails').click()
        expect(self.loc('lsDetailTitle')).to_have_text(f'Спроба #{self.aid}')
        expect(self.loc('lsDetailError')).to_have_text('')
        expect(self.loc('lsFields').locator('dl')).to_be_visible()

    def engine(self):
        self.loc('enginePlies').fill('4')
        r = self.response('/api/stockfish/solve$', lambda: self.loc('engineSolveBtn').click(), 'POST')
        self.p.wait_for_function('!learningBusy && !document.getElementById("engineSolveBtn").disabled')
        assert len(r['moves']) <= 4
        return r

    def play_from(self):
        return self.response('/api/games/from-exercise$', lambda: self.loc('playFromBtn').click(), 'POST')

    def export(self, name):
        with self.p.expect_download() as d:
            self.btn(name).click()
        return d.value.path().read_bytes()
