# 0.6.2.1 — integration of validated QA package
- Integrate 52 skill-profile E2E cases, independent reference calculations and 22 harness unit cases and 10 additional QA safety cases.
- Add persistent demo scenario and isolated main-code regression runner.
- No backend/frontend/config/schema or production database replacement.
- Prior QA snapshot: 52 passed, 0 failed, 0 skipped; demonstration: 1 passed. Retest after installation.

# 0.6.2.1 candidate — Chess skill profile fix
- Outcome-independent exact mate-in-one eligibility for REVIEW_REQUIRED author lines with matching attempt snapshots; verify actual mating move on solved outcomes.
- Owner-scoped paginated diagnostic API and localized diagnostics, separate all-scope sections, rated-only filter, formula help.
- Repair version-dependent offline browser test asset loading; targeted regression on real exercise 243 (API and Playwright).
- No schema or formula changes. Earlier ambiguous records and unverified longer lines remain excluded.

# 0.6.2 candidate — Chess skill profile
- Versioned hierarchy (49 nodes), exact catalogue mapping and reviewed multi-label import.
- Additive SQLite migration and atomic attempt skill snapshots.
- Read-only owner-scoped profile, weighted evidence, deduplication, novelty, mastery, confidence, trend and separate evaluation scopes.
- Skill tree, heat map, evidence drill-down, JSON/CSV, local dates and existing history links.
- pytest and Playwright tests; see UPDATE_MVP_062_UA.md and TEST_REPORT_062.md. No recommendation engine yet.

# 0.6.1 candidate — Learning statistics
- Read-only personal statistics, versioned metrics A/Afirst/As/I/H/E/Tmedian/ΔA/Etraining, data quality, scope/topic/difficulty/date/exposure filters.
- Analytics dashboard, comparable trend windows, activity, JSON/CSV and history linkage.
- No schema migration; existing collector and untracked workspace retained.
- pytest unit/router/browser tests and full application acceptance scenarios. See UPDATE_MVP_061_UA.md and TEST_REPORT_061.md.

# 0.6.0 candidate — disk-storage revision
- Minimal shared SQLite on disk (or RAM), read-only attached catalog, no full database cloning.
- TTL cleanup, logout, mode-switch cleanup, disposable file lifecycle, single-process lock and regression tests.
- See UPDATE_MVP_060_DISK_UA.md. Full API/Stockfish/browser acceptance pending.

# 0.6.0 candidate
Initial learning collection implementation; see update instructions.

## 0.6.0-telemetry2
- Атомарний запис ходів і подій, request_id, журнал повторних запитів.
- Stockfish, CDB exposure, heartbeat/timeout, деталізація допомоги та повторів, верифікація телеметрії, fingerprints v2.
- Збережено спільну мінімальну тимчасову SQLite з актуального архіву.
- Див. UPDATE_MVP_060_TELEMETRY_UA.md та TEST_REPORT_060_TELEMETRY.md.

## 0.6.0 Statistics UI Update
- Personal learning-attempt dashboard, paginated/filterable history, attempt/event details, progress and exposure views, JSON/CSV export.
- Display browser-local timestamps and clock while preserving UTC records.
- Handle stale/closed hint requests explicitly and record active hints atomically; educational hints after reveal do not change scores.
- Stop frontend heartbeat for closed attempts, suppress new terminal heartbeat records, pause while history is open; POST FEN status and redact standard Uvicorn query logs.
- No additional database migration beyond Telemetry Update. See UPDATE_MVP_060_STATISTICS_UI_UA.md and TEST_REPORT_060_STATISTICS_UI.md.
