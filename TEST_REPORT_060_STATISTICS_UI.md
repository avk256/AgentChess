# Звіт про тестування 0.6.0 Statistics UI

База: вихідний `AgentChess.tar(1).gz` (19 таблиць, 195 спроб, 14 343 вправи), на яку накладено `AgentChess_MVP_06_0_telemetry_update.tar.gz` та цей патч. Робоча БД не включена до оновлення.

## Фактичні результати

- `python -m compileall -q backend scripts` — успішно.
- Синтаксична перевірка обох JS-файлів (вбудований скрипт index.html і statistics.js) через `node --check` — успішно; це не Node.js test runner.
- `python -m pytest tests/ -q -rs` — **97 passed, 11 skipped**. Попередній набір: 86 passed, 10 skipped. Додано 10 SQLite/unit-тестів, 1 offline Chromium-тест, 3 API-сценарії (модуль пропущено через відсутність chess).
- Read-only аналіз актуальної БД через копію в RAM: 195 спроб, 14 343 вправи; перевірено експорт та доступ до власних даних для кожного наявного користувача. `integrity_check` = ok. SHA-256 вихідної БД збігається з файлом в оригінальному архіві.

| Перевірка | Результат |
|---|---|
| Політика підказок для started, solution_revealed, abandoned, interrupted і finished | PASS (unit) |
| Політика вільної підказки без читання нової статистики | PASS (unit) |
| Власні exposures, aliases, експорт | PASS (SQLite) |
| Незмінність завершеної спроби при activity/heartbeat на рівні колектора | PASS (unit) |
| Фільтрація query string у стандартному uvicorn.access | PASS (unit) |
| Відображення UTC у локальному Europe/Kyiv, таблиця, фільтри | PASS (offline Chromium) |
| Деталі, події, повтори, знайомства | PASS (offline Chromium) |
| Формування JSON/CSV | PASS (offline Chromium; перевірено вміст Blob, не файловий діалог ОС) |
| Підказка і зупинка heartbeat після переривання | PASS (offline Chromium, mock HTTP) |
| Модальне вікно на ширині 390 px | PASS (offline Chromium, геометрія вікна) |
| Реальний FastAPI: два лічильники підказок, ідемпотентність, post_completion, restart, відсутність записів heartbeat після завершення, untracked | Додано тести; НЕ виконано через відсутність python-chess |
| Реальний Stockfish та Firefox/смартфон | НЕ виконано |
| Налаштування Nginx на віддаленому сервері | НЕ перевірено |

Пропущені тести потребують python-chess; також відсутній passlib. `pip install` не знайшов доступних пакетів у середовищі. Повторити тестування у наявному Conda-середовищі AgentChess.
