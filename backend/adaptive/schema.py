import sqlite3, hashlib, datetime, json

def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
SCHEMA='''
CREATE TABLE IF NOT EXISTS schema_migrations(version TEXT PRIMARY KEY,description TEXT,applied_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS exercise_fingerprints(exercise_id INTEGER PRIMARY KEY REFERENCES cdb_exercises(id) ON DELETE CASCADE,position_hash TEXT NOT NULL,task_fingerprint TEXT NOT NULL,fingerprint_version TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS task_attempts(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id),exercise_id INTEGER NOT NULL REFERENCES cdb_exercises(id),session_id TEXT UNIQUE NOT NULL,attempt_number INTEGER NOT NULL,started_at TEXT NOT NULL,finished_at TEXT,status TEXT NOT NULL,first_exposure INTEGER,first_move_correct INTEGER,first_attempt_success INTEGER,independent_success INTEGER,mistakes_count INTEGER DEFAULT 0,user_moves_count INTEGER,illegal_moves_count INTEGER,hints_count INTEGER DEFAULT 0,solution_viewed INTEGER,stockfish_used INTEGER,duration_seconds REAL,active_seconds REAL,assessment_type TEXT,evaluation_scope TEXT,topic_snapshot TEXT,difficulty_snapshot INTEGER,readiness_snapshot TEXT,validation_method_snapshot TEXT,data_origin TEXT NOT NULL,telemetry_complete INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS task_attempt_events(id INTEGER PRIMARY KEY,attempt_id INTEGER NOT NULL REFERENCES task_attempts(id) ON DELETE CASCADE,event_uuid TEXT UNIQUE NOT NULL,sequence_number INTEGER NOT NULL,event_type TEXT NOT NULL,move_uci TEXT,move_number INTEGER,is_correct INTEGER,created_at TEXT NOT NULL,metadata_json TEXT,UNIQUE(attempt_id,sequence_number));
CREATE TABLE IF NOT EXISTS user_task_progress(user_id INTEGER REFERENCES users(id),exercise_id INTEGER REFERENCES cdb_exercises(id),total_attempts INTEGER,completed_attempts INTEGER,first_attempt_success INTEGER,independent_successes INTEGER,assisted_successes INTEGER,clean_successes INTEGER,first_seen_at TEXT,last_attempt_at TEXT,last_result TEXT,PRIMARY KEY(user_id,exercise_id));
CREATE TABLE IF NOT EXISTS user_task_exposures(user_id INTEGER REFERENCES users(id),task_fingerprint TEXT,first_seen_at TEXT,last_seen_at TEXT,first_solution_viewed_at TEXT,exposure_count INTEGER,exposure_type TEXT,PRIMARY KEY(user_id,task_fingerprint));
CREATE INDEX IF NOT EXISTS task_attempt_user ON task_attempts(user_id,exercise_id,attempt_number);
'''
def rebuild(c):
 c.execute('DELETE FROM user_task_progress')
 c.execute('''INSERT INTO user_task_progress SELECT user_id,exercise_id,count(*),sum(status IN ('solved_clean','solved_with_errors','solved_assisted','legacy_completed','study_completed')),max(CASE WHEN attempt_number=1 THEN first_attempt_success END),sum(coalesce(independent_success,0)),sum(status='solved_assisted'),sum(status='solved_clean'),min(started_at),max(started_at),(SELECT b.status FROM task_attempts b WHERE b.user_id=a.user_id AND b.exercise_id=a.exercise_id ORDER BY b.attempt_number DESC LIMIT 1) FROM task_attempts a GROUP BY user_id,exercise_id''')
def fingerprints(c):
 from adaptive.telemetry import fingerprint_rows, fingerprint_values
 for row in fingerprint_rows(c,'WHERE e.id NOT IN (SELECT exercise_id FROM exercise_fingerprints)'):
  c.execute('INSERT INTO exercise_fingerprints VALUES(?,?,?,?)',(row[0],*fingerprint_values(row)))
def migrate(c):
 c.execute('PRAGMA foreign_keys=ON'); c.execute('BEGIN IMMEDIATE')
 try:
  if 'statistics_enabled' not in [r[1] for r in c.execute('PRAGMA table_info(users)')]: c.execute('ALTER TABLE users ADD COLUMN statistics_enabled INTEGER NOT NULL DEFAULT 1 CHECK(statistics_enabled IN (0,1))')
  for stmt in SCHEMA.split(';'):
   if stmt.strip(): c.execute(stmt)
  fingerprints(c)
  if not c.execute("SELECT 1 FROM schema_migrations WHERE version='0.6.0'").fetchone():
   c.execute('''INSERT INTO task_attempts(user_id,exercise_id,session_id,attempt_number,started_at,finished_at,status,mistakes_count,hints_count,duration_seconds,assessment_type,evaluation_scope,topic_snapshot,difficulty_snapshot,readiness_snapshot,validation_method_snapshot,data_origin,telemetry_complete)
   SELECT s.user_id,s.exercise_id,s.id,row_number() OVER(PARTITION BY s.user_id,s.exercise_id ORDER BY s.created_at,s.id),s.created_at,s.finished_at,CASE WHEN s.finished THEN 'legacy_completed' ELSE 'interrupted' END,s.wrong_attempts,s.hint_count,CASE WHEN s.finished_at IS NOT NULL THEN max(0,(julianday(s.finished_at)-julianday(s.created_at))*86400) END,CASE s.session_type WHEN 'VERIFIED' THEN 'verified' WHEN 'SOURCE_LINE' THEN 'author_line' ELSE 'study' END,CASE s.session_type WHEN 'VERIFIED' THEN 'first_move' WHEN 'SOURCE_LINE' THEN 'full_line' ELSE 'study' END,e.topic,e.difficulty,e.readiness,e.validation_method,'legacy_migration',0 FROM exercise_sessions s JOIN cdb_exercises e ON e.id=s.exercise_id''')
   c.execute('''INSERT INTO user_task_exposures(user_id,task_fingerprint,first_seen_at,last_seen_at,exposure_count,exposure_type) SELECT a.user_id,f.task_fingerprint,min(a.started_at),max(a.started_at),count(*),'legacy_migration' FROM task_attempts a JOIN exercise_fingerprints f ON f.exercise_id=a.exercise_id GROUP BY a.user_id,f.task_fingerprint''')
   rebuild(c); c.execute('INSERT INTO schema_migrations VALUES(?,?,?)',('0.6.0','Learning data collection',now()))
  from adaptive.telemetry import upgrade
  upgrade(c)
  from adaptive.skill_taxonomy import migrate as migrate_skills
  migrate_skills(c)
  c.execute("INSERT OR IGNORE INTO schema_migrations VALUES(?,?,?)",("0.6.2","Chess skill profile",now()))
  if c.execute('PRAGMA foreign_key_check').fetchone(): raise RuntimeError('foreign_key_check failed')
  if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise RuntimeError('integrity_check failed')
  c.commit()
 except BaseException: c.rollback(); raise
