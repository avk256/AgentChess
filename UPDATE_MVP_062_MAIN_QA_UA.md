# AgentChess 0.6.2.1 — інтеграція перевіреного пакета QA до основного проєкту

## 1. Призначення

Пакет підготовлено шляхом порівняння `AgentChess_MVP_062.tar(1).gz` та `AgentChess_MVP_062_SkillProfileQA_20261211_232214.tar(1).gz`. Основний проєкт уже має версію застосунку 0.6.2.1. Серверна частина, інтерфейс, конфігурація, схема SQLite 0.6.2, формули та каталог не змінюються. Переносяться останні версії тестів і допоміжних модулів; додаються захист старих E2E-тестів, єдиний сценарій регресії, документація та правила ігнорування артефактів Git.

Не копіюйте `qa_skill_data/` із старого QA-проєкту, його `.qa.json`, звіти, кеші, `runtime/`, `.git/` або будь-які бази SQLite. У старій QA-базі є контрольні дублікати і штучні мітки. Підсумкові попередні результати наведені у `TEST_REPORT_062_MAIN_QA.md`; вони не є результатом нового запуску. Старі інструкції `UPDATE_MVP_062_SKILL_PROFILE_E2E*.md` та історичні звіти збережено для довідки, але використовувати потрібно саме цей документ і новий `MANIFEST_062_MAIN_QA.sha256`. Старий маніфест базового E2E-пакета не придатний після накладання fix, оскільки три файли були замінені. Маніфести 0.6.2/0.6.2.1 теж відображають стан відповідних історичних пакетів, а не сукупний стан після інтеграції документації.

## 2. Резервна копія перед застосуванням

Зупиніть основний локальний AgentChess і будь-який тестовий сервер (Ctrl+C у їхніх терміналах). Не запускайте під час регресії інші екземпляри застосунку, які можуть змінювати основну БД. У новому терміналі:

```bash
cd ~/AgentChess_MVP_062  # замініть шлях фактичним
conda activate agentchess
pwd
ss -ltnp | grep ':8000' || true
```

Порт 8000 має бути вільним. Створіть резервну копію коду та узгоджену копію SQLite (для архіву основного проєкту БД розташована в `data/agentchess.sqlite3`):

```bash
export BACKUP="$HOME/AgentChess_backup_mainqa_$(date +%Y%m%d_%H%M%S)"
mkdir -m 700 "$BACKUP"
tar -czf "$BACKUP/code.tar.gz" backend frontend config scripts tests qa_e2e \
    README.md README_QA_UA.md CHANGELOG.md .gitignore run.sh requirements*.txt
chmod 600 "$BACKUP/code.tar.gz"
python - <<'PY'
import os, sqlite3
from pathlib import Path
src = Path('data/agentchess.sqlite3').resolve(strict=True)
dst = Path(os.environ['BACKUP']) / 'agentchess.sqlite3'
with sqlite3.connect(src.as_uri()+'?mode=ro', uri=True) as a, sqlite3.connect(dst) as b:
    a.backup(b)
    assert b.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
dst.chmod(0o600)
print(dst)
PY
```

Якщо фактична БД зовнішня, відповідно змініть `src`. Автоматичний сценарій нижче розрахований на структуру завантаженого основного архіву (`data/agentchess.sqlite3`); для нестандартного розташування використовуйте ручний сценарій з явно заданим `SOURCE_DB` і врахуйте, що старі модульні тести читають `data/agentchess.sqlite3`.

## 3. Накладання патча

```bash
tar -tzf ~/Downloads/AgentChess_MVP_062_Main_QA_integration.tar.gz
tar -xzf ~/Downloads/AgentChess_MVP_062_Main_QA_integration.tar.gz -C "$PWD"
sha256sum -c MANIFEST_062_MAIN_QA.sha256
```

Усі позиції мають бути `OK`. Міграцію виконувати не потрібно. База, каталог і конфігурація до архіву не включені. Якщо застосовували власні зміни до README, CHANGELOG, `.gitignore` або `qa_e2e/conftest.py`, порівняйте їх із резервною копією. Не видаляйте старі тести. Папка `qa_e2e/skill_profile` є доповненням. Історичні тести у `tests/e2e/` залишені без змін, але виключаються з актуального запуску, як у попередніх приймальних тестах.

## 4. Залежності та швидка перевірка

```bash
python -m pip install -r requirements.txt -r requirements-qa.txt
python -m playwright install chromium firefox
ls -l /usr/games/stockfish
python -m pytest tests/test_skill_profile_e2e_reference.py \
    tests/test_skill_profile_e2e_isolation.py tests/test_skill_profile_e2e_fix.py \
    tests/test_main_qa_integration.py -v -rs
python -m pytest qa_e2e/ --collect-only -q
python -m pytest qa_e2e/skill_profile/demo_profile.py --collect-only -q
```

Очікування: 32 модульні випадки, 113 звичайних наскрізних випадків для одного браузера (61 старий + 52 профілю), 1 окремий демонстраційний сценарій. `--collect-only` не підтверджує проходження тестів. Якщо відсутні системні бібліотеки браузера, встановіть їх відповідно до повідомлення Playwright. Шлях Stockfish має відповідати конфігурації вашого застосунку. Для стандартної регресії не запускайте pytest-xdist, не додавайте `--headed` або `PWDEBUG`.

## 5. Рекомендований автоматичний запуск на коді основного проєкту

Використовується **саме каталог основного проєкту**. Копіювати весь проєкт повторно не потрібно: копіюється лише SQLite, причому окремо від `data/`. Не запускайте цей сценарій при працюючому основному сервері.

```bash
unset AGENTCHESS_DATA AGENTCHESS_TEMP_DB QA_DB QA_TEMP_DB QA_CONFIRM
./scripts/retest_main_skill_profile.sh
```

Сценарій:

1. Перевіряє наявність основної БД, відсутність контрольних джерел/міток `qa_fixture:` і вільний порт 8000.
2. Створює свіжий каталог `qa_skill_data/run_XXXXXXXX/` (права доступу обмежені). За допомогою SQLite Backup API готує копію й новий маркер, прив'язаний до фактичного шляху та inode. Копіювання старого маркера не допускається.
3. Обчислює контрольну суму основної БД (і наявних WAL/journal файлів), виконує аудит та незалежний відбір задач із QA-копії.
4. Запускає `tests/` із виключенням `tests/e2e/`; старі модульні тести, які читають еталонний каталог із `data/`, залишаються без змін, а їхні записи виконуються в тимчасових копіях.
5. Запускає штатний `./run.sh` через `scripts/run_skill_profile_qa.sh` із шляхами QA-бази та окремої тимчасової БД. Перевіряє `/api/health` (0.6.2.1, python_chess і stockfish).
6. Виконує спочатку старі E2E, потім 52 нові E2E. Контрольні дублікати й мітки створюються лише в QA-копії. Використовує Chromium headless. Перевіряє XML-звіт: рівно 52/52 успішних випадки, інакше ненульовий код завершення.
7. Зупиняє лише запущений ним QA-сервер, повторює аудит і перевіряє контрольні суми основної БД. Звіти й QA-база залишаються для аналізу. Навіть при невдачі після запису початкової суми виконується фінальна перевірка й прибирання власного серверного процесу.

Довгі опційні тести тайм-ауту, активного часу та продуктивності цей сценарій навмисно не вмикає. Їх перевіряйте окремо. Код 0 означає успішність запущених етапів і виконання цілі 52/52; старі тести можуть мати явно позначені opt-in пропуски. Сервер та БД не запускаються у фоні після завершення штатного сценарію.

### Звіти

```text
reports/main_qa/run_XXXXXXXX/
  unit.html, unit.xml
  e2e_legacy.html, e2e_legacy.xml
  e2e_profile.html, e2e_profile.xml
  server.log, audit_before.json, audit_after.json, mapping_after.json
  source_before.sha256, source_after_check.txt, qa_copy.json
  catalogue/reference_tasks.json, catalogue/catalogue_coverage.json
  skill_profile/<id>/comparisons.html, comparisons.jsonl, controlled_catalogue.jsonl
  artifacts_legacy/, artifacts_profile/
```

Відкрийте фактичний каталог, виведений скриптом. Приклад вибору останнього запуску:

```bash
REPORT="$(ls -dt reports/main_qa/run_* | head -n1)"
firefox "$REPORT/e2e_profile.html"
cat "$REPORT/source_after_check.txt"
```

Ціль: 52 passed, 0 failed, 0 skipped; у старих E2E за замовчуванням можливі 2 opt-in пропуски. Окремий тест продуктивності також opt-in. Не ігноруйте нові несподівані skips. Звіти про минулий запуск із QA-архіву не копіюються; генеруються свіжі. Не переносьте на сервер QA-базу та звіти з персональними даними.

## 6. Ручне виконання / налагодження

Для окремих сценаріїв або Firefox зупиніть основний сервер, відкрийте два термінали в корені **основного** проєкту. Не використовуйте порт 8000 одночасно для робочого і QA-сервера.

Термінал 1:

```bash
conda activate agentchess
export SOURCE_DB="$PWD/data/agentchess.sqlite3"
export RUN="$PWD/qa_skill_data/manual_$(date +%Y%m%d_%H%M%S)"
export QA_DB="$RUN/agentchess.sqlite3"
export QA_CONFIRM=isolated-copy
python scripts/prepare_skill_profile_qa.py --source "$SOURCE_DB" --target "$QA_DB"
printf 'QA_DB=%s\n' "$QA_DB"
./scripts/run_skill_profile_qa.sh
```

Термінал 2:

```bash
conda activate agentchess
export QA_DB="/абсолютний/шлях/з/першого/термінала/agentchess.sqlite3"
export QA_CONFIRM=isolated-copy
export QA_URL=http://127.0.0.1:8000
export AGENTCHESS_DATA="$(dirname "$QA_DB")"
export QA_TEMP_DB="$AGENTCHESS_DATA/untracked.sqlite3"
export AGENTCHESS_TEMP_DB="$QA_TEMP_DB"
export AGENTCHESS_ADAPTIVE_CONFIG="$PWD/config/adaptive_learning.json"
curl "$QA_URL/api/health"
```

Застереження: спільний `qa_e2e/conftest.py` тепер перевіряє підготовлений маркер для старих і нових тестів. Самого `QA_CONFIRM=isolated-copy` недостатньо. Маркер не є доказом того, що сторонній сервер на цьому порту справді працює з цією БД; саме тому рекомендовано автоматичний сценарій, який сам запускає сервер. Перед ручним запуском переконайтеся, що в терміналі 1 працює саме QA-сервер із виведеним шляхом, а основний зупинено.

```bash
python -m pytest qa_e2e/skill_profile/test_duplicate_tasks.py \
  qa_e2e/skill_profile/test_multilabel_weights.py --browser chromium -v -rs
python -m pytest qa_e2e/skill_profile/ --browser firefox -v -rs \
  --html=reports/skill_profile_firefox.html --self-contained-html
```

Графічний режим окремого сценарію:

```bash
python -m pytest qa_e2e/skill_profile/test_mastery_calculations.py \
  --browser chromium --headed --slowmo 500 -v -s
```

Продуктивність (можна без запущеного сервера):

```bash
AGENTCHESS_SKILL_BENCHMARK=1 AGENTCHESS_SKILL_ENFORCE_P95=1 \
python -m pytest tests/test_skill_profile062_benchmark.py -v -s
```

Довгі тести лише з ізольованим сервером і свіжою QA-копією за потреби:

```bash
QA_LONG=1 python -m pytest qa_e2e/test_time_tracking.py -k active_vs_history -v -s
QA_TIMEOUT=1 python -m pytest qa_e2e/test_integration.py -k abandoned_tab_timeout -v -s
```

Тест тайм-ауту потребує фактичних 1800 секунд, активного часу — 150 секунд. Не змішуйте довгі сценарії з базовим приймальним запуском, якщо глобальні записи можуть змінюватися через фонове завершення старих спроб.

## 7. Демонстраційний користувач `test_profile` (окремо від регресії)

У завантаженій основній БД цей користувач відсутній; у старій QA-БД він має 98 спроб. Перенесення всього файла QA-БД не є прийнятним. Відтворіть демонстраційний профіль штатним сценарієм на реальних задачах.

Для тестової системи достатньо при запущеному ручному QA-сервері (розділ 6):

```bash
unset QA_SP_DEMO_LOCAL_DB
./scripts/run_skill_profile_demo.sh
```

Для основної локальної БД виконуйте лише після успішної регресії і з резервною копією. Зупиніть QA-сервер. Термінал 1:

```bash
conda activate agentchess
export AGENTCHESS_DATA="$PWD/data"
export AGENTCHESS_TEMP_DB="$PWD/runtime/untracked.sqlite3"
export AGENTCHESS_ADAPTIVE_CONFIG="$PWD/config/adaptive_learning.json"
./run.sh
```

Термінал 2:

```bash
conda activate agentchess
export QA_URL=http://127.0.0.1:8000
export AGENTCHESS_DATA="$PWD/data"
export QA_DB="$AGENTCHESS_DATA/agentchess.sqlite3"
export QA_SP_DEMO_LOCAL_DB=1
./scripts/run_skill_profile_demo.sh
unset QA_SP_DEMO_LOCAL_DB
```

Введіть попередньо обраний пароль `test_profile` на запит скрипта. Пароль не записується в нових файлах. Цей єдиний сценарій свідомо дозволяє накопичення даних у робочій локальній БД; звичайні 113 E2E-кейсів на ній запускати не можна. Демонстраційний сценарій не змінює каталог і не скидає статистику. Він блокує повторний запуск за наявності вже накопиченої статистики; автоматичне продовження після переривання не реалізовано. Кількість задач залежить від наявних придатних вправ (у попередньому експерименті 90 врахованих, 98 спроб). Не використовуйте демонстраційні облікові записи для наукового оцінювання реального навчання та не публікуйте слабкий тестовий пароль на відкритому сервері.

## 8. Повернення до звичайної роботи й Git

Після автоматичного сценарію QA-сервер зупинений. Якщо запускали вручну, натисніть Ctrl+C в його терміналі. У новому терміналі основного проєкту:

```bash
conda activate agentchess
export AGENTCHESS_DATA="$PWD/data"
export AGENTCHESS_TEMP_DB="$PWD/runtime/untracked.sqlite3"
export AGENTCHESS_ADAPTIVE_CONFIG="$PWD/config/adaptive_learning.json"
unset QA_CONFIRM QA_DB QA_TEMP_DB QA_SP_DEMO_LOCAL_DB
./run.sh
```

Не переносити QA-каталоги на DigitalOcean. Для Git перевірте `git status --short`; додавайте лише потрібні файли коду, тестів і документації. `.gitignore` доповнений для `qa_skill_data`, `reports`, `qa_artifacts*`, маркерів і lock-файлів. Він **не знімає з обліку вже відстежувані файли**. Якщо база раніше відстежувалась Git, не додавайте її до коміту; вилучення з індексу потребує окремого рішення. Не видаляйте QA-копії, доки потрібні їхні звіти; після аналізу можна вручну видалити конкретний каталог QA, перевіривши шлях. Основну БД не видаляти.

## 9. Обмеження

Новий сценарій автоматизації та спільний захист тестів є додатковими рішеннями інтеграції. На реконструйованому основному проєкті перевірені модульні тести, збирання сценаріїв, синтаксис скриптів та підготовка копії реальної БД. Повний новий прогін у цільовому Xubuntu ще не виконано в середовищі підготовки патча через відсутність `python-chess`, `passlib`, Stockfish, pytest-playwright і pytest-html. Попередні 52/52 підтверджено саме звітом з архіву QA. Не трактувати ці результати як новий повний регресійний прогін після інтеграції.
