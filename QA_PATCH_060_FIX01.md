# AgentChess MVP 0.6.0 — Playwright Fix 01

Базова версія: AgentChess.tar(4).gz. Патч для тестової системи, розроблений за журналом запуску з 12 FAILED, 180 PASSED, 2 SKIPPED (194 тести). Backend, frontend, каталог, база даних та версія застосунку не змінюються; міграція не потрібна. Збережено pytest і штатний ./run.sh.

## Зміни

- `qa_e2e/pages/trainer.py`: для logout і PATCH settings/training окремий режим `reloads=True`, який підписується на HTTP-відповідь і навігацію до кліку, перевіряє статус і чекає завантаження нового документа та шахівниці. JSON обов'язковий для звичайних запитів. Перевірка помилок не приховується. Для перемикання режиму додатково перевірено стан після reload у GUI та GET API. Відкриття меню штатною кнопкою, закриття штатною внутрішньою кнопкою, очікування приховування панелі та фону, без force=True. `open_section()` працює з реальними `<details>` у робочій області; `catalog_topic()` та `wait_catalog()` синхронізують вибір і рендер результату; HTTP-фільтр `query` відрізняє автоматичні запити каталогу.
- `qa_e2e/test_auth.py`: logout із reload, очищення локального токена та 401 для старого токена, повторний вхід.
- `qa_e2e/test_cdb.py`: відкриття каталогу, очікування результатів теми/джерела/номера, вибір саме потрібного запису і запиту дерева, збережено перевірки знайомства.
- `qa_e2e/test_free_mode.py`: використання нового методу каталогу, перевірка HTTP відповіді та відображеної авторської відповіді. Усі перевірки SQLite, lifecycle і ізоляції залишено.
- `qa_e2e/test_mobile.py`: закриття/повторне відкриття меню, перевірки приховування фону та aria-expanded. Виконання шахових дій залишено.
- `qa_e2e/test_reset.py`: розгортає «Мій прогрес», очікує повідомлення про успішне очищення; перевірки скасування, ізоляції та нової спроби залишено.
- `qa_e2e/test_learning_collection.py`: уточнення критерію LC-08; решта перевірок спроб, прогресу та подій залишено.

## Уточнення специфікації LC-08 (рішення для цього патча)

Поле `task_attempts.first_attempt_success` є nullable: 1 — перша спроба завершена чистим успіхом; 0 — перша спроба завершена з помилками, допомогою або відкриттям рішення; NULL — повторна спроба або перша, для якої ще немає оцінюваного завершення (started, abandoned, interrupted). Відповідає SQL CASE у backend/adaptive/runtime.py::finish. Це не індикатор успіху кожної спроби: для незалежного успіху використовується `independent_success`, для чистого успіху — статус `solved_clean`. Не заповнювати NULL нулями в даних. Для частки чистого успіху серед оцінених перших спроб: `SELECT AVG(first_attempt_success) FROM task_attempts WHERE attempt_number=1 AND first_attempt_success IS NOT NULL;`.

Заміна одного очікуваного результату картки LC-08: «first_attempt_success=0 для всіх» -> «first_attempt_success=0, NULL, NULL для трьох спроб». Решта критеріїв журналу без змін. Якщо потрібен саме бінарний прапорець усіх спроб, необхідно окремо погодити зміну backend/специфікації. Початковий DOCX не перезаписується.

## Застосування

Зупиніть QA-сервер і виконуйте команди в корені актуальної тестової копії. Збережіть резервну копію змінених файлів або commit; не включайте тестову БД до commit. Завантажте файл `AgentChess_MVP_060_Playwright_fix_01.patch`.

```bash
git apply --check ~/Downloads/AgentChess_MVP_060_Playwright_fix_01.patch
git apply ~/Downloads/AgentChess_MVP_060_Playwright_fix_01.patch
git diff --stat
python -m compileall -q qa_e2e
```

Якщо check не проходить, не застосовуйте з --reject або --3way автоматично. Відмінна версія файлів потребує ручного зіставлення. Git apply працює і в каталозі без .git (за потреби використайте `patch -p1 --dry-run < ...`, потім `patch -p1 < ...`). Патч не переписує БД. Відкат незміненого після патча коду: `git apply -R --check ~/Downloads/AgentChess_MVP_060_Playwright_fix_01.patch` і `git apply -R ~/Downloads/AgentChess_MVP_060_Playwright_fix_01.patch`.

Термінал 1:

```bash
conda activate agentchess
export AGENTCHESS_DATA="$PWD/data"
export AGENTCHESS_TEMP_DB="$PWD/runtime/untracked.sqlite3"
./run.sh
```

Термінал 2 (той самий корінь QA-копії):

```bash
conda activate agentchess
export QA_CONFIRM=isolated-copy
export QA_URL=http://127.0.0.1:8000
export QA_DB="$PWD/data/agentchess.sqlite3"
export QA_TEMP_DB="$PWD/runtime/untracked.sqlite3"
curl "$QA_URL/api/health"
python -m pytest qa_e2e/ --lf --lfnf=none -v -rs
```

Якщо .pytest_cache не збережений, використайте точний перелік 12 сценаріїв (не залежить від кешу):

```bash
python -m pytest qa_e2e/ -v -rs \
  -k 'AUTH_registration_login_logout or CDB_catalog_list_and_exposure or FREE_DB_no_persistence or MODE_interrupt_and_persist or TEMP_workspace_lifecycle or FREE_export_and_catalog or MODE_stale_tab or LC_08_repeats or MOBILE_viewport or MOBILE_touch or RESET_cancel_confirm or SEC_isolation'
```

Повний запуск із доказами:

```bash
mkdir -p reports
python -m pytest tests/ qa_e2e/ --ignore=tests/e2e -v -rs \
  --tracing retain-on-failure --screenshot only-on-failure \
  --video retain-on-failure --output qa_artifacts_fix01 \
  --html=reports/agentchess_fix01.html --self-contained-html
python scripts/audit_learning_data.py --verify
```

Для реальних таймінгів окремо: `QA_LONG=1 QA_TIMEOUT=1 python -m pytest qa_e2e/test_time_tracking.py qa_e2e/test_integration.py -v -rs`.

Критерій перевірки цього патча — повторний запуск усіх 12 сценаріїв, відсутність регресій у попередніх 180 успішних тестах, незмінні дев'ять таблиць FREE-DB, позитивний аудит. За незмінної кількості тестів і відсутності інших дефектів ціль стандартного запуску 192 passed, 2 skipped; це не підтверджений результат.

## Обмеження перевірки

Повний інтеграційний запуск не виконано: у середовищі підготовки відсутні python-chess, pytest-playwright і Stockfish; спроби браузерної перевірки через локальний HTTP завершилися ERR_BLOCKED_BY_ADMINISTRATOR. Тому патч потребує локальної верифікації на Xubuntu. Статус 30 warnings не змінено; їхній аналіз не входить до патча.
