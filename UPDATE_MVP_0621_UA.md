# AgentChess MVP 0.6.2.1 — Chess skill profile fix

## Призначення

Патч накладається **лише на встановлену версію 0.6.2**. Виправляє ситуацію, коли історія та допоміжна статистика містять розв'язані матові задачі, але їх основна оцінка порожня через REVIEW_REQUIRED. Математичні формули та пороги, версія таксономії 1 і схема SQLite 0.6.2 не змінюються. Рекомендаційна система та повний окремий комплекс з 33 наскрізних сценаріїв не входять до цього пакета.

## Правила відбору

Наявні правила READY/GUIDED залишені без змін. Для REVIEW_REQUIRED застосовується вузьке доповнення: тема «мат», mate_in=1, author_line/full_line, первинні знімки міток та ідентичності, збіг з поточним каталогом, повторне обчислення цифрового відбитка v2, коректна нетермінальна початкова позиція, один легальний авторський хід, який дає мат. Перевірка задачі не залежить від результату учня; для успішно завершеної спроби додатково перевіряється, що зафіксований правильний хід справді дає мат. Для відкриття рішення такого ходу не потрібно. Якщо історична телеметрія суперечить підтвердженій меті, результат виключається як недостовірний. Невалідні, непідтверджені багатоходові вправи та старі спроби без первинного знімка ідентичності залишаються виключеними за консервативними правилами. Нові й повторні задачі відокремлюються як у 0.6.2. Перевірка здійснюється на запит, без Stockfish і записів у SQLite.

Нова діагностика: GET /api/adaptive/skills/diagnostics з тими самими фільтрами, offset/limit (до 100), тільки для власника облікового запису. Загальні лічильники рахують спроби, а не суму по предках дерева. У профілі доступні дві області окремо, фільтр оцінених навичок, українські пояснення та перехід у журнал. Дата деталізації форматується uk-UA у часовій зоні браузера. Нативний формат полів вибору дати залежить від браузера.

## 1. Підготовка

Зупиніть AgentChess (Ctrl+C у терміналі запуску). У терміналі відкрийте корінь проєкту 0.6.2:

```bash
conda activate agentchess
pwd
ls run.sh backend/app.py frontend/index.html data/agentchess.sqlite3
```

Перевірте, що база є саме вашою актуальною робочою копією. Якщо використовуєте зовнішню базу, замініть шлях `AGENTCHESS_DATA` відповідно до конфігурації. Не використовуйте робочий сервер для наскрізних тестів.

## 2. Резервна копія та ізольована копія

```bash
export SRC="$PWD"
export BACKUP="$HOME/AgentChess_backup_0621_$(date +%Y%m%d_%H%M%S)"
mkdir -m 700 "$BACKUP"
tar -czf "$BACKUP/code.tar.gz" backend frontend config scripts tests qa_e2e README.md CHANGELOG.md
export AGENTCHESS_DATA="${AGENTCHESS_DATA:-$PWD/data}"
python - <<'PY'
import os, sqlite3
from pathlib import Path
src=Path(os.environ['AGENTCHESS_DATA'])/'agentchess.sqlite3'
dst=Path(os.environ['BACKUP'])/'agentchess.sqlite3'
assert src.is_file() and not dst.exists()
with sqlite3.connect(src.resolve().as_uri()+'?mode=ro',uri=True) as a, sqlite3.connect(dst) as b:
    a.backup(b)
    assert b.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
print(dst)
PY
chmod 600 "$BACKUP/agentchess.sqlite3"
export QA_ROOT="$HOME/AgentChess_QA_0621"
test ! -e "$QA_ROOT" && cp -a "$SRC" "$QA_ROOT"
```

Якщо QA_ROOT уже існує, не продовжуйте з ним без перевірки; виберіть новий каталог. Далі:

```bash
cd "$QA_ROOT"
ls -ld data runtime data/agentchess.sqlite3
realpath data/agentchess.sqlite3
```

Переконайтеся, що `data` і `runtime` — незалежні каталоги копії, а файл SQLite не є посиланням на робочу БД. Якщо використовуються символічні посилання, створіть незалежні каталоги, скопіюйте в QA файл із BACKUP (не слідуйте за посиланням). Для узгодженості замініть лише незалежну QA-базу резервною копією, попередньо видаливши її власні старі `-wal` / `-shm` при зупиненому сервері.

## 3. Накладання патча

```bash
cd "$QA_ROOT"
export PATCH="$HOME/Downloads/AgentChess_MVP_0621_Chess_skill_profile_fix.tar.gz"
tar -tzf "$PATCH"
tar -xzf "$PATCH" -C "$PWD"
sha256sum -c MANIFEST_0621.sha256
```

Нових залежностей немає. Якщо змінювали власні налаштування `config/adaptive_learning.json`, перенесіть їх зі старої копії, зберігши `skill_profile.model_version` = `0.6.2.1` (schema_version залишається 0.6.2). Не змінюйте версію таксономії.

```bash
export AGENTCHESS_DATA="$PWD/data"
export AGENTCHESS_TEMP_DB="$PWD/runtime/untracked.sqlite3"
export AGENTCHESS_ADAPTIVE_CONFIG="$PWD/config/adaptive_learning.json"
python -c 'import chess,passlib,fastapi; print(chess.__version__)'
```

Нова міграція не потрібна. За бажанням перевірте наявну схему 0.6.2 без змін:

```bash
python scripts/migrate_adaptive.py --db "$AGENTCHESS_DATA/agentchess.sqlite3" --dry-run
```

Очікується integrity=ok, foreign_key_errors=0, skill_profile_migration_complete=true.

## 4. Модульні, інтеграційні й автономні браузерні тести

```bash
python -m pytest tests/test_skill_profile062.py tests/test_skill_profile0621.py \
  tests/test_skill_profile062_api.py tests/test_skill_profile0621_api.py \
  tests/test_skill_profile062_browser.py tests/test_statistics_ui060_browser.py \
  tests/test_learning_statistics061.py tests/test_learning_statistics061_browser.py -v -rs
```

Для автономних браузерних тестів потрібний локальний Chromium, для повного застосунку — залежності AgentChess. Якщо немає відповідних бібліотек, встановіть їх штатно з requirements.txt та requirements-qa.txt у чинному середовищі conda. Перевірка швидкодії окремо:

```bash
AGENTCHESS_SKILL_BENCHMARK=1 AGENTCHESS_SKILL_ENFORCE_P95=1 \
python -m pytest tests/test_skill_profile062_benchmark.py -v -s
```

## 5. Запуск та наскрізні тести

```bash
./run.sh
```

У другому терміналі, у корені тієї самої QA-копії:

```bash
conda activate agentchess
export AGENTCHESS_DATA="$PWD/data"
export AGENTCHESS_TEMP_DB="$PWD/runtime/untracked.sqlite3"
export AGENTCHESS_ADAPTIVE_CONFIG="$PWD/config/adaptive_learning.json"
export QA_CONFIRM=isolated-copy
export QA_URL=http://127.0.0.1:8000
export QA_DB="$PWD/data/agentchess.sqlite3"
export QA_TEMP_DB="$PWD/runtime/untracked.sqlite3"
curl "$QA_URL/api/health"
python -m pytest qa_e2e/test_skill_profile0621.py --browser chromium --headed -v -s
```

Health має повідомити version 0.6.2.1. Нові Playwright-тести використовують штатну реєстрацію окремого користувача, фіксують ID 243 у штатному запиті наступної задачі без перегляду CDB, виконують ходи та підказку через браузер, порівнюють SQLite, API і відображення профілю. Очікування: нова самостійна спроба M=60%, C=9.09%; нова спроба з підказкою M=40%, C=9.09%; повторення не змінює M/N. Тестові облікові записи залишаються лише у QA-базі. Для Firefox: замініть --browser chromium на --browser firefox. Якщо браузер Playwright не встановлено, `python -m playwright install chromium firefox`.

## 6. Повна регресія

```bash
mkdir -p reports
python -m pytest tests/ qa_e2e/ --ignore=tests/e2e -v -rs \
  --tracing retain-on-failure --screenshot only-on-failure \
  --output qa_artifacts_0621 --html=reports/agentchess_0621_full.html --self-contained-html
```

## 7. Ручний контроль попередньої статистики

Увійдіть під test4, відкрийте «Мій прогрес → Мої навички», встановіть «Весь час», «Усі області (окремо)» або «Повна лінія», «Мат в один хід», складність 1 або всі. Перевірте діагностику та перейдіть до деталей. Якщо первинна спроба №243 справді нова, самостійна і її знімки збігаються з каталогом, N=1, S=1, M=60%, C=9.1% (округлено), W не визначено. Повторна спроба не враховується в M, незавершена теж не враховується. Якщо є інші придатні унікальні задачі, показники будуть іншими. Якщо результату немає, відкрийте «Переглянути спроби» та конкретну причину виключення; не скидайте статистику для усунення проблеми. Старі записи без достатніх знімків не перекласифіковуються довільно.

## 8. Робоче розгортання та відкат

Після успішних тестів зупиніть QA та робочий сервер. Зробіть актуальну резервну копію. Накладіть той самий архів у корінь робочої 0.6.2, перевірте SHA256, збережіть налаштування шляхів і виконайте штатний `./run.sh`. Оновіть сторінку Ctrl+Shift+R. На сервері Nginx/systemd: після накладання файлів перезапустіть наявну службу та перевірте /api/health. Міграція схеми 0.6.2.1 не потрібна; не замінюйте робочу SQLite архівною.

Для відкату зупиніть застосунок, відновіть файли з code.tar.gz (у корені відповідного проєкту), видаліть тільки додані 0.6.2.1 файли `backend/adaptive/skill_mate_validation.py`, `tests/test_skill_profile0621.py`, `tests/test_skill_profile0621_api.py`, `qa_e2e/test_skill_profile0621.py`, `UPDATE_MVP_0621_UA.md`, `TEST_REPORT_0621.md`, `MANIFEST_0621.sha256`. Базу не відновлюйте автоматично: схема не змінилася, і нові навчальні записи треба зберегти.
