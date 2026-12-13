# AgentChess MVP 0.6.0 — Playwright + pytest, Page Object Model

## Актуальний пакет 0.6.2.1

Для повної регресії та перевірки профілю застосовуйте [UPDATE_MVP_062_MAIN_QA_UA.md](UPDATE_MVP_062_MAIN_QA_UA.md). Нові модулі `qa_e2e/skill_profile/` додаються до попередніх тестів, а не замінюють їх. Контрольні дублікати й штучні мітки дозволені лише в ізольованій базі. Стара інструкція вище збережена для історії; для цієї версії використовуйте нову.

---


Розроблено за архівом AgentChess.tar(3).gz і журналом ручного тестування (3).docx. Це заміна попередньої папки qa_e2e, а не доповнення до JSON-runner. Backend, frontend і база не змінюються. Тести працюють із реальним HTTP-сервером та GUI; для частини сценаріїв лише додається exercise_id до фактичного GET /api/exercises/next для детермінованої вправи. Є також тест випадкового вибору без перехоплення. Python-chess використано як незалежний еталон легальності. SQLite відкривається тільки для читання; облікові записи та спроби створюються реальним API через браузер. Кожен тест реєструє новий qa_* акаунт (не очищується автоматично). RESET діє лише на нові тестові акаунти. Не запускайте паралельно з іншими користувачами або xdist.

## 1. Ізоляція та встановлення

Зупиніть робочий сервер; зробіть резервну копію. З кореня батьківського каталогу, що містить AgentChess:

```bash
cp -a AgentChess AgentChess_QA
cd AgentChess_QA
# Переконайтесь, що файли data/agentchess.sqlite3 і runtime не є symlink на робочий каталог.
# Збережіть попередній каркас поза каталогом тестів:
if [ -d qa_e2e ]; then mv qa_e2e ../qa_e2e_previous_$(date +%s); fi
unzip /path/to/AgentChess_Playwright_POM_060.zip -d .
conda activate agentchess
python -m pip install -r requirements.txt -r requirements-qa.txt
python -m playwright install chromium firefox
```

За відсутності системних залежностей `python -m playwright install-deps chromium firefox` (може вимагати sudo). Stockfish має бути доступний на /usr/games/stockfish або встановіть STOCKFISH_PATH. Не запускайте на реальній базі. У разі потреби використовуйте чисту QA-копію з каталогом, але без активних чужих спроб; інакше фонове завершення старих спроб може змінити глобальний snapshot.

## 2. Запуск

Термінал 1 (у корені AgentChess_QA):

```bash
conda activate agentchess
export AGENTCHESS_DATA="$PWD/data"
export AGENTCHESS_TEMP_DB="$PWD/runtime/untracked.sqlite3"
./run.sh
```

Термінал 2 (той самий каталог):

```bash
conda activate agentchess
export QA_CONFIRM=isolated-copy
export QA_URL=http://127.0.0.1:8000
export QA_DB="$PWD/data/agentchess.sqlite3"
export QA_TEMP_DB="$PWD/runtime/untracked.sqlite3"
curl "$QA_URL/api/health"
python scripts/audit_learning_data.py --verify
python -m pytest qa_e2e --collect-only -q
python -m pytest qa_e2e/test_learning_collection.py -k LC_01 --headed -v -s
python -m pytest qa_e2e -v -rs
```

Почніть з LC-01, потім HINT і NAV. Для роботи тестів з рушієм поле stockfish у /api/health повинне бути true. За помилки тесту не змінюйте очікування, поки не встановлена причина. Під час збору тестів вебсервер не потрібний. Два довгі тести за замовчуванням пропускаються: `QA_LONG=1 python -m pytest qa_e2e/test_time_tracking.py -k active_vs_history --headed -v`; `QA_TIMEOUT=1 python -m pytest qa_e2e/test_integration.py -k abandoned_tab_timeout --headed -v` (понад 30 хв, не запускайте з timeout меншим за 1900 с). Усі інші тести не мають навмисного skip для відсутніх сценаріїв. Після завершення виконайте `python scripts/audit_learning_data.py --verify` та `python -m pytest tests/ --ignore=tests/e2e -q -rs`.

## 3. Графічні інструменти

```bash
# Headed mode, повільні дії
python -m pytest qa_e2e/test_navigation.py --headed --slowmo 400 -v -s
# Playwright Inspector (покроково)
PWDEBUG=1 python -m pytest qa_e2e/test_hints.py -v -s
# Для breakpoint можна додати t.p.pause() у потрібному тесті
# Python debugger
python -m pytest qa_e2e/test_learning_collection.py -k LC_08 --pdb -x -v
# Trace Viewer
python -m pytest qa_e2e/test_learning_collection.py -k LC_01 --tracing on --output qa_artifacts -v
find qa_artifacts -name trace.zip
python -m playwright show-trace "$(find qa_artifacts -name trace.zip -print -quit)"
# Звіти, траси, скриншоти і відео при збоях
mkdir -p reports
python -m pytest qa_e2e -v -rs --tracing retain-on-failure --video retain-on-failure --screenshot only-on-failure --output qa_artifacts --html=reports/agentchess_e2e.html --self-contained-html
firefox reports/agentchess_e2e.html
# Firefox
python -m pytest qa_e2e/test_hints.py --browser firefox --headed -v
# Codegen для запису нових сценаріїв
mkdir -p recordings
python -m playwright codegen --target python-pytest -o recordings/test_recorded.py http://127.0.0.1:8000
```

У Trace Viewer перевіряйте Actions, DOM snapshots, Network, Console, Source. Траси можуть містити тестові паролі/токени: перед передаванням стороннім видаліть або замаскуйте їх; не використовуйте реальні облікові дані. Автоматичні артефакти pytest-playwright стосуються його стандартного контексту `page`; додаткові ізольовані контексти в SEC/RESET/MOBILE створені напряму через `browser.new_context()` і не мають гарантованого автоматичного запису трас.

## 4. Покриття та обмеження

Див. COVERAGE.md. До патча Fix 01 локальний запуск дав 180 passed, 12 failed, 2 skipped, 30 warnings для `python -m pytest tests/ qa_e2e/ --ignore=tests/e2e -v -rs`. Патч виправляє POM, синхронізацію після reload, розгортання каталогу/прогресу і тест LC-08. Повторний повний запуск на реальному QA-сервері потрібен для підтвердження результату. Довгі тести залишаються opt-in. Див. `QA_PATCH_060_FIX01.md` для роз'яснення семантики `first_attempt_success` та команд перевірки.
