# AgentChess MVP 0.6.2 — Chess skill profile

## 1. Призначення

Патч до наданого `AgentChess_MVP_061.tar(1).gz`, згідно з `AgentChess_MVP_062_Chess_skill_profile_design(2).docx`. Розпаковувати в корінь існуючого AgentChess 0.6.1, не в `data/`. Містить лише нові й змінені файли, без робочої БД, CDB, облікових даних, `.git`, тимчасових БД, логів і тестових результатів користувачів. Нових залежностей застосунку немає. `run.sh` не змінено. Міграція адитивна, версія 0.6.2. Модуль статистики 0.6.1 не замінюється.

- `backend/adaptive/skill_taxonomy.py`: дерево, зіставлення тем, міграція та незмінна розмітка спроб.
- `skill_repository.py`: узгоджене читання історії, міток і знайомств, транзитивні відповідності ідентифікаторів, перевірка циклів і розгалужень, знайомі позиції.
- `skill_profiler.py`, `skill_models.py`, `skill_api.py`: формули, відбір, динаміка, фільтри, API, експорт.
- `schema.py`, `runtime.py`, `statistics_repository.py`, `statistics_ui.py`, `app.py`: інтеграція з наявною схемою, авторизацією, подіями, каталогом, експортом журналу.
- `frontend/index.html`, `frontend/adaptive/skill_profile.js`, `.css`, `statistics.js`: дерево, теплова карта, фільтри, деталі та історія.
- `config/adaptive_learning.json`: параметри моделі; `scripts/migrate_adaptive.py`, `scripts/audit_skill_mapping.py`, `scripts/import_reviewed_skills.py`: міграція, аудит, перевірена ручна розмітка.
- `tests/test_skill_profile062*.py`, `qa_e2e/test_skill_profile062.py`: контрольні, API, браузерні та навантажувальні тести.

## 2. Підготовка Xubuntu

Приклад: проєкт `~/AgentChess`, середовище `agentchess`, архів у `~/Downloads`. Підставте фактичні шляхи. Зупиніть `./run.sh` через Ctrl+C. Переконайтесь, що старий сервер не працює.

```bash
cd ~/AgentChess
conda activate agentchess
pwd
ls -ld backend frontend config data
ss -ltnp | grep ':8000' || true
# Якщо є Git:
git status --short
export PROJECT="$PWD"
export PATCH="$HOME/Downloads/AgentChess_MVP_062_Chess_skill_profile_update.tar.gz"
export BACKUP="$HOME/AgentChess_backup_062_$(date +%Y%m%d_%H%M%S)"
export QA="$HOME/AgentChess_QA_062_$(date +%Y%m%d_%H%M%S)"
test -f "$PATCH"
mkdir -m 700 "$BACKUP"
```

Не продовжуйте, якщо архів відсутній, середовище неактивне або в коді є незбережені локальні зміни. Збережіть фактичне значення `AGENTCHESS_DATA` до переходу в QA. Якщо конфігурація відрізняється від типової, збережіть і її (`AGENTCHESS_ADAPTIVE_CONFIG`).

## 3. Резервування та окрема QA-копія

У робочому каталозі після зупинки сервера:

```bash
python - <<'PY'
import os, sqlite3
from pathlib import Path
src = Path(os.environ.get('AGENTCHESS_DATA', 'data')) / 'agentchess.sqlite3'
dst = Path(os.environ['BACKUP']) / 'agentchess.sqlite3'
assert src.is_file(), src
with sqlite3.connect(src.resolve().as_uri()+'?mode=ro', uri=True) as a, sqlite3.connect(dst) as b:
    a.backup(b)
    assert b.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    assert not b.execute('PRAGMA foreign_key_check').fetchall()
print('Backup:',dst)
PY
chmod 600 "$BACKUP/agentchess.sqlite3"
tar -czf "$BACKUP/code_before_062.tar.gz" backend frontend config scripts tests qa_e2e README.md CHANGELOG.md
# Окрема копія, не використовувати symlink на робочі data/runtime.
test ! -e "$QA" && cp -a "$PROJECT" "$QA"
cd "$QA"
ls -ld data runtime data/agentchess.sqlite3
realpath data/agentchess.sqlite3
realpath runtime
```

Перевірте незалежність шляхів. Якщо `data`, `runtime` або `agentchess.sqlite3` посилаються на робочий каталог, не запускайте наступні команди, поки не створите незалежні каталоги. Скопіюйте узгоджений backup у QA (перевірка нижче також забороняє hardlink та symlink для файлів SQLite):

```bash
python - <<'PY'
import os, shutil
from pathlib import Path
qa=Path(os.environ['QA']).resolve()
assert Path.cwd().resolve()==qa
for name in ('data','runtime'):
    p=qa/name
    assert not p.is_symlink() and p.resolve()==p, p
    p.mkdir(exist_ok=True)
for name in ('agentchess.sqlite3','agentchess.sqlite3-wal','agentchess.sqlite3-shm','agentchess.sqlite3-journal'):
    p=qa/'data'/name
    assert not p.is_symlink(), p
    if p.exists():
        assert p.stat().st_nlink==1, p
        p.unlink()
shutil.copy2(Path(os.environ['BACKUP'])/'agentchess.sqlite3',qa/'data/agentchess.sqlite3')
PY
```

## 4. Накладання патча та міграція у QA

```bash
cd "$QA"
tar -tzf "$PATCH"
tar -xzf "$PATCH" -C "$PWD"
sha256sum -c MANIFEST_062.sha256
conda activate agentchess
python -m pip install -r requirements.txt -r requirements-qa.txt
python -m playwright install chromium firefox
```

За потреби встановіть `sudo apt install stockfish chromium` або використовуйте наявні шляхи `STOCKFISH_PATH`. Для автономного браузерного тесту потрібен системний Chromium (інакше skip), для повних E2E — браузери Playwright. На Xubuntu встановлення залежностей браузерів за потреби: `python -m playwright install-deps chromium firefox`.

Якщо є власний конфіг, перенесіть його попередні налаштування й додайте секцію `skill_profile` із патча; не втрачайте налаштування тимчасового сховища, телеметрії та 0.6.1. Для QA використовувати власну копію конфігурації.

```bash
export AGENTCHESS_DATA="$PWD/data"
export AGENTCHESS_TEMP_DB="$PWD/runtime/untracked.sqlite3"
export AGENTCHESS_ADAPTIVE_CONFIG="$PWD/config/adaptive_learning.json"
python scripts/migrate_adaptive.py --db data/agentchess.sqlite3 --dry-run
python scripts/migrate_adaptive.py --db data/agentchess.sqlite3
python scripts/audit_skill_mapping.py --db data/agentchess.sqlite3
python scripts/audit_learning_data.py --verify
```

Очікувано: `skill_profile_migration_complete: true`, `skills: 49`, `integrity: ok`, `foreign_key_errors: 0`. Для наданої БД: 14 331 запис mapped, 12 excluded; фактичні числа у вашій БД можуть відрізнятися. Повторний запуск міграції не дублює мітки і не перезаписує ручні мітки. Скрипт реальної міграції автоматично створює ще одну узгоджену резервну копію `.bak` поруч із БД. Старі спроби не доповнюються вигаданими первинними мітками.

## 5. Запуск та тести

Термінал 1 (QA):

```bash
cd ~/AgentChess_QA_062_YYYYMMDD_HHMMSS # фактичний каталог $QA
conda activate agentchess
export AGENTCHESS_DATA="$PWD/data"
export AGENTCHESS_TEMP_DB="$PWD/runtime/untracked.sqlite3"
export AGENTCHESS_ADAPTIVE_CONFIG="$PWD/config/adaptive_learning.json"
./run.sh
```

Термінал 2 (той самий QA-каталог):

```bash
conda activate agentchess
export AGENTCHESS_DATA="$PWD/data"
export AGENTCHESS_TEMP_DB="$PWD/runtime/untracked.sqlite3"
export AGENTCHESS_ADAPTIVE_CONFIG="$PWD/config/adaptive_learning.json"
export QA_CONFIRM=isolated-copy
export QA_URL=http://127.0.0.1:8000
export QA_DB="$PWD/data/agentchess.sqlite3"
export QA_TEMP_DB="$PWD/runtime/untracked.sqlite3"
curl -f "$QA_URL/api/health"
python -m pytest tests/test_skill_profile062.py tests/test_skill_profile062_api.py tests/test_skill_profile062_browser.py -v -rs
python -m pytest qa_e2e/test_skill_profile062.py --browser chromium --headed -v -s
mkdir -p reports
python -m pytest tests/ qa_e2e/ --ignore=tests/e2e -v -rs \
  --tracing retain-on-failure --screenshot only-on-failure \
  --output qa_artifacts --html=reports/agentchess_062_full.html --self-contained-html
```

Очікуваний health: `version=0.6.2`, `python_chess=true`, `stockfish=true`. Для Firefox повторити E2E з `--browser firefox`. Для довгих реальних часових сценаріїв використовуйте `QA_LONG=1` і `QA_TIMEOUT=1` відповідно до `README_QA_UA.md`. Звіт: `firefox reports/agentchess_062_full.html`. QA має бути ізольований, не тестуйте робочий сервер. Перевірка продуктивності (на цільовому сервері або окремій копії):

```bash
AGENTCHESS_SKILL_BENCHMARK=1 AGENTCHESS_SKILL_ENFORCE_P95=1 \
  python -m pytest tests/test_skill_profile062_benchmark.py -v -s
```

Тест створює синтетичні 10 тис. спроб і 50 тис. подій, використовує 5 вимірювань повної відповіді API через TestClient; це короткий контроль продуктивності, не повноцінне багатокористувацьке навантажувальне дослідження. Без `AGENTCHESS_SKILL_ENFORCE_P95=1` час лише повідомляється. Перевірка реального HTTP, паралельних клієнтів і довгого навантаження на production окрема.

## 6. Ручна перевірка

Відкрити `http://127.0.0.1:8000`, зареєструвати QA-акаунт. «Мій прогрес» → «Мої навички».

1. Новий акаунт: M, Afirst, W не визначено, C=0; навички без розмітки — «Не класифіковано», не червоні нульові оцінки.
2. Самостійно розв'язати одну нову оцінювану задачу з основною міткою, не відкриваючи її заздалегідь у CDB. У відповідній навичці/складності/виді оцінювання: raw_count=1, N=1, S=1, Afirst=100%, M=60%, C=9,09%, W не визначено; оцінка попередня. Якщо до задачі був доступ через CDB, вона може бути відома, перевірити причину виключення.
3. Розв'язати іншу нову задачу із підказкою (або відкрити розв'язок). Для того самого зрізу N=2, S=1, M=50%, C=16,67%. Розв'язування з помилками без допомоги за семантикою 0.6.1 залишається самостійним, а показник чистого успіху відрізняється.
4. Повторити вже розв'язану задачу: M і N не змінюються; окрема статистика повторень змінюється. Перервана, неповна чи суперечлива спроба не додається до M.
5. Перемкнути «Перший хід»/«Повна лінія», складність, період, навичку. Зрізи окремі, загальна складність описова. Вікно типово 20, динаміка — два повні вікна. Для невідомої/змішаної складності динаміка не визначена.
6. Клікнути комірку карти: деталі, M/C/W, S/N, I/H/E, час, причини виключення, графік, список доказів. Перейти зі спроби до журналу. Перевірити експорт JSON/CSV, локальні дати, темну/світлу тему, мобільну ширину.
7. Вільне тренування: виконати задачу, знову відкрити профіль. Старі оцінки доступні; нові не враховані. Перевірити зміну акаунта та скидання історії на QA-акаунті.
8. Перевірити «Статистика навчання» 0.6.1, журнал, каталог, авторські варіанти, ходи, підказки, Stockfish та навігацію. Усі попередні режими мають залишитися доступними.

## 7. Формули і межі інтерпретації

Для кожного користувача, навички, складності й виду оцінювання: `N=Σw`, `S=Σwy`, `Afirst=S/N`, `M=(S+2)/(N+4)`, `C=N/(N+10)`. `W=1−M` лише якщо N≥10 і raw_count≥10. При N=0 M/Afirst/W не визначені. Ваги: основна мітка 1, допоміжна 0,5. У батьківському вузлі одна задача має максимальну, а не сумарну вагу. Рівні достатності: попередня <10, базова 10–29, підвищена ≥30 за зваженою кількістю. Межі M 0,60 і 0,80 застосовуються лише за достатніх даних. Параметри змінюються в `skill_profile`.

Профіль зберігає фактичну і зважену кількість окремо. Незалежні задачі визначаються за канонічним цифровим відбитком. Цикл або розгалуження відповідностей, неповні дані про ідентичність — консервативне виключення. Підтверджене попереднє знайомство має перевагу над оптимістичним прапорцем першої спроби. Однакова позиція з іншою метою не об'єднується як задача, але доведене попереднє знайомство виключає її з оцінювання новизни. Дубльовані перші спроби не замінюються пізнішим успіхом. Усі ці правила додаткові до 0.6.1; її формули не змінено. Ваги та пороги — емпіричні припущення, не статистично підтверджені параметри.

Старі спроби реконструюються за історичною темою; сучасні відбиток і mate_in використовуються консервативно за збігу теми, readiness, validation_method та версії v2. Повної історичної ідентичності довести неможливо, бо 0.6.1 не зберігала ці поля в момент старту. Розмітка таких спроб позначена `reconstructed`. Нові спроби отримують первинні мітки, відбиток, позицію, довжину мату й версію в одній транзакції. Динаміка, час і повторення не є частиною M; C не є довірчою ймовірністю.

## 8. API, дані та перевірена розмітка

Усі запити GET, авторизація Bearer власника, префікс `/api/adaptive/skills/`:

| Маршрут | Результат |
|---|---|
| `taxonomy` | дерево та покриття каталогу |
| `profile` | профіль за навичкою, складністю, видом оцінювання |
| `profile/{skill_id}` | показники конкретної навички |
| `profile/{skill_id}/evidence?offset=0&limit=25` | власні відібрані спроби, їх ваги і походження міток |
| `export?format=json` або `format=csv` | профіль із параметрами, версіями і фільтрами |

Фільтри: `skill_id`, `difficulty=1..5/unknown`, `scope=first_move/full_line`, `activity_type`, `date_from/date_to` ISO 8601 із часовим зміщенням (нижня межа включно, верхня виключно), `timezone`, `window_size=5..100`. Без scope — окремі групи; без difficulty — окремі групи і описовий `all`. `user_id` заборонено; 401 без авторизації, 404 для невідомої навички, 422 для некоректних параметрів. Дані не кешуються; профіль read-only, обчислюється при запиті, без збереження похідних агрегатів. Старий JSON-експорт історії за замовчуванням зберігає контракт; `/api/adaptive/history/export?include_skills=true` додатково включає первинні мітки. У новому інтерфейсі журналу повний JSON використовує цей параметр.

Детальні шахові мотиви, яких немає в явних темах каталогу, не призначено автоматично. Для підтвердженої експертом розмітки підготуйте JSON (номери нижче лише умовний приклад):

```json
[
  {"exercise_id": 101, "reference": "Перевірений розділ CDB / ручна перевірка", "skills": [
    {"skill_id": "pin", "is_primary": true, "activity_type": "calculation"},
    {"skill_id": "fork", "is_primary": false}
  ]}
]
```

`reference` обов'язкове; має бути хоча б одна основна мітка. Допустимі типи діяльності: recognition, calculation, mating, conversion, defense; відсутнє значення не заповнюється припущенням. Перевірити відомі skill_id через taxonomy. Зупинити сервер, створити backup БД, виконати:

```bash
python scripts/import_reviewed_skills.py reviewed.json --db data/agentchess.sqlite3
python scripts/import_reviewed_skills.py reviewed.json --db data/agentchess.sqlite3 --apply
python scripts/audit_skill_mapping.py --db data/agentchess.sqlite3
```

Перший запуск лише перевіряє і відкочує транзакцію. Другий замінює поточні мітки тільки вказаних вправ, не змінюючи первинні мітки минулих спроб. Зберігайте перевірені файли розмітки окремо для відтворення. Для нових версій таксономії потрібна окрема міграція; конфігурація сама дерево не змінює.

## 9. Перенесення у робочий проєкт

Після успішної QA-перевірки зупиніть QA (Ctrl+C). У новому терміналі активуйте conda, перейдіть у робочий каталог. Важливо: НЕ залишайте змінні AGENTCHESS_DATA, AGENTCHESS_TEMP_DB, AGENTCHESS_ADAPTIVE_CONFIG від QA. Якщо були власні виробничі шляхи, встановіть саме їх. Повторіть резервування з кроку 3, якщо БД змінилася. Далі:

```bash
cd ~/AgentChess
conda activate agentchess
export AGENTCHESS_DATA="$PWD/data" # замінити, якщо робоча БД зовнішня
export AGENTCHESS_TEMP_DB="$PWD/runtime/untracked.sqlite3"
export AGENTCHESS_ADAPTIVE_CONFIG="$PWD/config/adaptive_learning.json"
tar -xzf "$HOME/Downloads/AgentChess_MVP_062_Chess_skill_profile_update.tar.gz" -C "$PWD"
sha256sum -c MANIFEST_062.sha256
# Повернути власні параметри конфігурації після перевірки контрольних сум.
python scripts/migrate_adaptive.py --db "$AGENTCHESS_DATA/agentchess.sqlite3" --dry-run
python scripts/migrate_adaptive.py --db "$AGENTCHESS_DATA/agentchess.sqlite3"
python scripts/audit_skill_mapping.py --db "$AGENTCHESS_DATA/agentchess.sqlite3"
./run.sh
```

У браузері Ctrl+Shift+R. Перевірити health і профіль. Не переносити QA-БД у робочий каталог.

DigitalOcean: залишити наявні Nginx та systemd; порт і зовнішній доступ не змінюються. Перевірити `sudo systemctl cat agentchess` (або фактичну назву unit), користувача служби, WorkingDirectory, шлях до Python і фактичної БД. Зупинити unit, створити SQLite backup, застосувати патч або контрольований Git-коміт, виконати обидва запуски `scripts/migrate_adaptive.py` (dry-run та реальний) з тим самим Python/користувачем/шляхами, що й сервіс, аудит, `sudo systemctl start agentchess`, `sudo systemctl status agentchess --no-pager`, `sudo journalctl -u agentchess -n 50 --no-pager`. У скрипті `agentchess-update` міграцію виконувати після pull і до старту сервісу. Не комітити робочу SQLite, `.bak`, runtime чи звіти з персональними даними; перевірити `git status` і додавати лише файли патча. Nginx переналаштовувати не потрібно. Не використовувати ручний запуск uvicorn замість штатної процедури.

## 10. Відкат

Зупинити застосунок, зберегти поточну БД за допомогою SQLite backup API (навіть якщо оновлення не пройшло приймання). Відновити `code_before_062.tar.gz` у корені проєкту, старий конфіг і штатний запуск. Додані файли 0.6.2 можна прибрати за переліком MANIFEST_062, якщо вони не були у попередній копії. Схема адитивна: не видаляти нові таблиці автоматично. Стару резервну БД відновлювати тільки за необхідності після збереження поточної, оскільки відкат БД втрачає нові навчальні результати. При відновленні старої БД сервер має бути зупинений; старі WAL/SHM не повинні залишатися поруч із відновленою копією. Після відкату перевірити `/api/health`, журнал, цілісність БД.

## 11. Статус приймання

Див. `TEST_REPORT_062.md`. Патч є кандидатом для приймання на Xubuntu. Реалізовані пороги й правила з документа проєкту; повна ручна класифікація CDB, калібрування ваг, тестування повного застосунку з реальним Stockfish і багатокористувацьке навантаження потребують наступної перевірки. Рекомендації, автоматичний підбір задач, інтервальний планувальник і ML не входять до 0.6.2.
