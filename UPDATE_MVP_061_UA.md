# AgentChess MVP 0.6.1 — Learning statistics

## 1. Призначення і склад патча

Патч розроблено для актуального архіву `AgentChess.tar(6).gz` із 0.6.0, telemetry2, дисковим тимчасовим сховищем, Statistics UI та QA Fix 01. Основа вимог — `AgentChess_MVP_061_Learning_statistics_design(1).docx`.

Архів розпаковується **у корінь наявного проєкту**, де є `backend/`, `frontend/`, `config/`, `data/`, `run.sh`. Він містить лише оновлені й нові файли, документацію та тести. Робочої SQLite, резервних БД, `.git`, токенів, логів, тимчасової БД і QA-артефактів немає. Нової міграції схеми немає; `schema_version` у `config/adaptive_learning.json` залишається `0.6.0`, версія формул і застосунку — `0.6.1`.

Нові компоненти:

- `backend/adaptive/statistics_repository.py` — узгоджений read-only snapshot SQLite, відбір історії лише власника, події, fingerprints/aliases, новизна до фільтрації періоду;
- `statistics_models.py` — Pydantic-контракт фільтрів;
- `statistics_service.py` — правила якості, формули, групування, динаміка, активність;
- `statistics_api.py` — REST API, Bearer через наявний resolver користувача, JSON/CSV;
- `frontend/adaptive/learning_statistics.js` і `.css` — окреме аналітичне вікно у «Мій прогрес», із фільтрами, картками, графіками, таблицями, експортом і переходом до журналу;
- оновлені `backend/app.py`, `frontend/index.html`, `frontend/adaptive/statistics.js`, `config/adaptive_learning.json`, `README.md`, `CHANGELOG.md`; pytest і Playwright-тести. Попередній браузерний тест Statistics UI змінено лише для підключення актуальних локальних скриптів у його автономному HTML.

## 2. Перевірка базової версії і підготовка

Приклад для Xubuntu, проєкт `~/AgentChess`, архів завантажено у `~/Downloads`. Замініть шляхи, якщо у вас інші. Команди нижче виконуються послідовно. Не розпаковуйте патч у каталог `data/` або в його батьківський каталог, якщо він не є коренем проєкту.

Зупиніть локальний AgentChess у терміналі, де виконується `./run.sh`, натиснувши Ctrl+C. Перевірте, що на порті 8000 немає старого процесу.

```bash
cd ~/AgentChess
conda activate agentchess
pwd
ls -ld backend frontend config data
ls -lh data/agentchess.sqlite3
ss -ltnp | grep ':8000' || true
git status --short
```

Якщо каталог не є Git-репозиторієм, останню команду пропустіть. Якщо є локальні зміни в файлах, що замінюються, збережіть їх окремо та узгодьте вручну. Не застосовуйте патч до давнішої 0.5.x.

## 3. Резервування та ізольована копія

Зупинений сервер потрібен для узгодженого копіювання каталогу. Створіть окрему QA-копію і резервну копію БД за штатним SQLite backup API. Якщо `AGENTCHESS_DATA` вказує інший шлях, спочатку використайте саме фактичну БД. Переконайтесь, що у QA-копії БД, `data/` і `runtime/` не є посиланнями на робочу копію.

```bash
cd ~/AgentChess
STAMP=$(date +%Y%m%d_%H%M%S)
BACKUP="$HOME/AgentChess_backup_061_$STAMP"
mkdir -p "$BACKUP"
chmod 700 "$BACKUP"
export BACKUP
python - <<'PY'
import os, sqlite3
from pathlib import Path
src = Path(os.environ.get('AGENTCHESS_DATA', 'data')) / 'agentchess.sqlite3'
assert src.is_file(), src
dst = Path(os.environ['BACKUP']) / 'agentchess.sqlite3'
with sqlite3.connect(src.resolve().as_uri()+'?mode=ro', uri=True) as a, sqlite3.connect(dst) as b:
    a.backup(b)
    assert b.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
print(dst)
PY
# Зберегти попередні вихідні файли та конфігурацію для відкату.
tar -czf "$BACKUP/code_before_061.tar.gz" backend frontend config tests qa_e2e README.md CHANGELOG.md
# Створити окрему QA-копію. Виберіть інше ім’я, якщо цей каталог уже існує.
cd ~
test ! -e AgentChess_QA_061 && cp -a AgentChess AgentChess_QA_061
cd AgentChess_QA_061
# Перевірити незалежність шляхів; якщо є посилання, не продовжувати.
ls -ld data runtime data/agentchess.sqlite3
realpath data/agentchess.sqlite3
realpath runtime
```

Якщо `AgentChess_QA_061` уже існує, не використовуйте її без перевірки: створіть нову незалежну копію. Якщо в робочому проєкті застосовувалась зовнішня БД, скопіюйте узгоджений backup у `AgentChess_QA_061/data/agentchess.sqlite3` (QA-сервер зупинений, старі `-wal`/`-shm` у цій копії відсутні). Змінні оточення QA встановлюються нижче.

## 4. Застосування патча до QA-копії

```bash
cd ~/AgentChess_QA_061
PATCH="$HOME/Downloads/AgentChess_MVP_061_update.tar.gz"
tar -tzf "$PATCH"
tar -xzf "$PATCH" -C "$PWD"
sha256sum -c MANIFEST_061.sha256
conda activate agentchess
python -m pip install -r requirements.txt -r requirements-qa.txt
```

Нових зовнішніх бібліотек застосунку немає: використовуються стандартний Python, наявні FastAPI/Pydantic та SQLite; графіки побудовані без CDN. Для автоматизованих браузерних тестів, якщо ще не встановлено:

```bash
python -m playwright install chromium firefox
```

За потреби `python -m playwright install-deps chromium firefox`. Для інтеграційних тестів перевірте Stockfish: `test -x /usr/games/stockfish || echo 'Перевірте STOCKFISH_PATH'`. За потреби встановіть штатний пакет `sudo apt install stockfish`.

Якщо використовується власний `AGENTCHESS_ADAPTIVE_CONFIG`, не замінюйте його не перевіривши. У ньому треба додати секцію `learning_statistics` з параметрами з нового `config/adaptive_learning.json`: `version: 0.6.1`, `window_size: 20`, `alpha: 2`, `beta: 2`. Залиште власні параметри тимчасового сховища й телеметрії. Валідація виконується при старті. Якщо зберігається локальний власний конфіг у стандартному місці, перенесіть його попередні налаштування після розпакування; manifest тоді закономірно покаже зміну цього файлу.

## 5. Запуск QA-сервера

Термінал 1:

```bash
cd ~/AgentChess_QA_061
conda activate agentchess
export AGENTCHESS_DATA="$PWD/data"
export AGENTCHESS_TEMP_DB="$PWD/runtime/untracked.sqlite3"
export AGENTCHESS_ADAPTIVE_CONFIG="$PWD/config/adaptive_learning.json"
./run.sh
```

Термінал 2:

```bash
cd ~/AgentChess_QA_061
conda activate agentchess
export AGENTCHESS_DATA="$PWD/data"
export AGENTCHESS_TEMP_DB="$PWD/runtime/untracked.sqlite3"
export AGENTCHESS_ADAPTIVE_CONFIG="$PWD/config/adaptive_learning.json"
export QA_CONFIRM=isolated-copy
export QA_URL=http://127.0.0.1:8000
export QA_DB="$PWD/data/agentchess.sqlite3"
export QA_TEMP_DB="$PWD/runtime/untracked.sqlite3"
curl -f "$QA_URL/api/health"
python scripts/audit_learning_data.py --verify
```

Очікувано: `status=ok`, `version=0.6.1`, `python_chess=true`, `stockfish=true`. В аудиті `integrity=ok`, `foreign_key_errors=[]`, `flag_mismatch_attempt_ids=[]`. Фоновий механізм 0.6.0 може штатно завершити старі `started`-спроби після запуску; це не міграція 0.6.1. Для тестів із порівнянням snapshot бажано, щоб у QA не було сторонніх активних спроб.

## 6. Автоматизоване тестування

У терміналі 2 зі змінними вище:

```bash
# Модульні формули, репозиторій, API-роутер і API повного застосунку
python -m pytest tests/test_learning_statistics061.py \
  tests/test_learning_statistics061_api.py \
  tests/test_learning_statistics061_browser.py -v -rs
# Окремий браузерний сценарій повного застосунку
python -m pytest qa_e2e/test_learning_statistics061.py --headed -v -s
# Повна регресія за попередньою процедурою
python -m pytest tests/ qa_e2e/ --ignore=tests/e2e -v -rs
# Перевірка цілісності після тестів
python scripts/audit_learning_data.py --verify
```

Для Firefox: `python -m pytest qa_e2e/test_learning_statistics061.py --browser firefox --headed -v`. Для HTML-звіту і трас:

```bash
mkdir -p reports
python -m pytest qa_e2e/ -v -rs \
  --tracing retain-on-failure --screenshot only-on-failure \
  --output qa_artifacts --html=reports/agentchess_061.html --self-contained-html
firefox reports/agentchess_061.html
```

Довгі сценарії `QA_LONG=1` і `QA_TIMEOUT=1` запускаються окремо згідно `README_QA_UA.md`. Не запускайте тести на робочому сервері або робочій БД. Два автономні браузерні тести використовують системний Chromium; якщо його немає, буде skip, а реальні E2E працюють через браузери Playwright. Попередні відомі 12 failed до QA Fix 01 не вважаються автоматично усуненими цим патчем.

## 7. Ручна перевірка

Відкрийте `http://127.0.0.1:8000`. Увійдіть тестовим акаунтом, розгорніть «Мій прогрес» → «Статистика навчання». Для нового акаунта перевірте порожню вибірку: не повинно бути фіктивного 0% або 50%. Потім:

1. Самостійно розв'яжіть нову задачу без помилок. Перевірте `A`, `Afirst`, `I`, чистий успіх, розмір вибірки.
2. На іншій новій задачі зробіть помилковий легальний хід і знайдіть правильний. Переконайтеся, що самостійний успіх враховано, а чистий — ні. `E` має відобразити помилковий хід.
3. Для нової задачі скористайтеся підказкою, перегляньте розв’язок; на інших завданнях перевірте Stockfish. Підказки після завершення не повинні заднім числом змінювати оцінку.
4. Повторно відкрийте вже відому задачу; перевірте фільтри «Нові»/«Повторні». Перегляд у CDB до старту також виключає новизну.
5. Перевірте фільтрацію за періодом, темою, складністю, видом оцінювання. Періоди локального календаря конвертуються в UTC, дата завершення включається від нижньої межі та виключається від верхньої. Для динаміки потрібні два повні вікна зіставних нових задач, типово 40.
6. Відкрийте «Історія навчання» із панелі аналітики — журнал показує спроби з останньої отриманої вибірки. «Показати всю історію» знімає цей додатковий фільтр. Перевірте експорт JSON/CSV, мобільний екран, світлу/темну тему.
7. Перейдіть у вільне тренування, виконайте задачу, поверніться до аналітики. Раніше накопичені метрики залишаються доступними; нові результати вільного тренування не повинні додаватися.
8. На окремому QA-акаунті перевірте скидання історії. Аналітика стає порожньою без ручного очищення кешу.

## 8. API та семантика показників

Усі маршрути GET, префікс `/api/adaptive/statistics/`: `summary`, `breakdown?group=topic+difficulty`, `trend`, `export?format=json|csv`. `group` допускає `topic`, `difficulty`, `scope`, `topic+difficulty`; всі групи додатково розділені за видом оцінювання. Фільтри: `date_from`, `date_to` (ISO 8601 з часовим зміщенням), `timezone` (IANA), `topic`, `difficulty` (1–5 або unknown), `scope` (first_move/full_line), `exposure` (all/new/repeat), `window_size` (5–100). Bearer-токен чинного акаунта обов'язковий. Зовнішній `user_id` не застосовується для відбору. Аналітичні маршрути не записують SQLite. Відкриття діалогу під час незавершеної вправи може, як і журнал 0.6.0, створити штатну heartbeat-подію паузи в телеметрії — це не запис статистичного API.

Контракт відповіді: `metric_version`, `parameters`, `filters`, `generated_at`, `source_watermark`, `summary`, `by_scope`, `breakdown`, `time_breakdown`, `trend`, `matched_attempt_ids`, `warnings`, `topics`. Усі три аналітичні маршрути повертають один узгоджений звіт, а не три несумісні вибірки. JSON повний; CSV — плоска таблиця коефіцієнтів за зрізами та динаміки.

| Метрика | Правило |
|---|---|
| A | Успіхи (clean, with_errors, assisted) / оцінені завершення C, у т.ч. revealed |
| Afirst | Самостійні успіхи / нові оцінені перші спроби з відомою допомогою |
| As | (S+α)/(N+α+β), типово (S+2)/(N+4); за N=0 — null |
| I | Самостійні успіхи / C з відомою допомогою |
| H | Хоча б один вид допомоги / C з відомою допомогою |
| E | Сума шахових помилок / сума змістовних легальних ходів, без нелегальних ходів і автоматичних відповідей |
| Tmedian | Медіана додатного активного часу самостійних успіхів |
| ΔA | Різниця Afirst у двох останніх повних вікнах однієї теми, складності та scope, у відсоткових пунктах |
| Etraining | Унікальні нові самостійні успіхи / сумарні активні години валідних термінальних спроб |

Основна вибірка — native telemetry v2, `telemetry_complete=1`, відомий термінальний оцінюваний статус і валідні необхідні дані. Перервані та abandoned враховуються в E, продуктивності та завершуваності, але не в A/I/H. Мігровані, started, study, неповні та суперечливі записи позначаються окремо. Порожній знаменник — `null`. `first_attempt_success` не змінюється: Afirst додатково включає самостійний успіх після помилок. Для малих вибірок (<10 нових оцінених задач) відображається попередження. Динаміка і медіана за незрівнянними scope не трактуються як оцінка шахової навички.

## 9. Перенесення в робочий проєкт

Тільки після успішних контрольних, інтеграційних і регресійних тестів у QA. Зупиніть QA-сервер (Ctrl+C). Переконайтесь, що робочий сервер зупинено, а резервна копія актуальна. За необхідності повторіть резервування з п. 3.

```bash
cd ~/AgentChess
conda activate agentchess
tar -xzf "$HOME/Downloads/AgentChess_MVP_061_update.tar.gz" -C "$PWD"
sha256sum -c MANIFEST_061.sha256
# Якщо потрібні — повернути власні налаштування config / AGENTCHESS_ADAPTIVE_CONFIG.
./run.sh
```

У браузері натисніть Ctrl+Shift+R для оновлення локальних JS/CSS. Перевірте `/api/health`, журнал та аналітику. Не переносіть `AgentChess_QA_061/data/agentchess.sqlite3` у робочий каталог.

На DigitalOcean — дотримуйтеся раніше налаштованого systemd/Nginx. Застосуйте лише файли патча (або коміт із цими файлами), зупинивши відповідний unit перед оновленням і зробивши backup фактичної БД. Після перевірки шляхів і конфігурації запустіть `sudo systemctl restart agentchess` (якщо unit називається саме так) та `sudo systemctl status agentchess --no-pager`. Nginx і порт не змінюються. Якщо БД відстежується Git, не допускайте її перезапису при pull/checkout. Перевірте `git diff --name-only`, `git status` перед комітом; додавайте лише перелічені файли патча, не всю робочу директорію.

## 10. Відкат

Зупиніть застосунок. Розпакуйте збережений `code_before_061.tar.gz` у корінь робочого проєкту. При відкаті можна видалити нові `statistics_service.py`, `statistics_repository.py`, `statistics_models.py`, `statistics_api.py`, `learning_statistics.js`, `learning_statistics.css`, нові 061-тести й документацію. Старий код їх не імпортує; відновіть старий `config`. Запустіть `./run.sh` або штатний systemd. БД не потребує відкату схеми. **Не відновлюйте старий backup БД без необхідності**, оскільки це втратить результати після оновлення. Якщо треба відновити БД, робіть це лише на зупиненому сервері після додаткового резервування поточної БД та врахування WAL/SHM.

## 11. Перевірені сценарії та обмеження

Див. `TEST_REPORT_061.md`. Це кандидат оновлення до приймання на вашому Xubuntu. Новий модуль не реалізує профіль навичок, рекомендації, адаптивне навчання чи ML — це 0.6.2 і наступні версії.
