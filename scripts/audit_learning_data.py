"""Read-only audit; telemetry re-verification runs against an in-memory copy."""
import argparse, sqlite3, os, json, sys
from pathlib import Path
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from adaptive.runtime import verify
p=argparse.ArgumentParser();p.add_argument('--db',type=Path,default=Path(os.environ.get('AGENTCHESS_DATA','data'))/'agentchess.sqlite3');p.add_argument('--verify',action='store_true');a=p.parse_args()
with closing(sqlite3.connect(a.db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
 c.row_factory=sqlite3.Row
 tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
 result={'integrity':c.execute('PRAGMA integrity_check').fetchone()[0], 'foreign_key_errors':[list(r) for r in c.execute('PRAGMA foreign_key_check')], 'counts':{t:c.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('cdb_records','cdb_exercises','exercise_sessions','attempts','games','stockfish_solutions','task_attempts','task_attempt_events','exercise_fingerprints','learning_requests','exercise_fingerprint_aliases') if t in tables}, 'migrations':[r[0] for r in c.execute('SELECT version FROM schema_migrations')], 'fingerprint_versions':dict(c.execute('SELECT fingerprint_version,count(*) FROM exercise_fingerprints GROUP BY fingerprint_version')), 'attempt_statuses':dict(c.execute('SELECT status,count(*) FROM task_attempts GROUP BY status'))}
 if a.verify:
  with closing(sqlite3.connect(':memory:')) as copy:
   c.backup(copy);copy.row_factory=sqlite3.Row
   rows=copy.execute("SELECT id,session_id,telemetry_complete FROM task_attempts WHERE telemetry_version=2 AND status!='started'").fetchall()
   mismatches=[]; complete=0
   for r in rows:
    verify(copy,r['session_id']);value=copy.execute('SELECT telemetry_complete FROM task_attempts WHERE id=?',(r['id'],)).fetchone()[0];complete+=value
    if value!=r['telemetry_complete']:mismatches.append(r['id'])
   result['telemetry_verification']={'checked':len(rows),'complete':complete,'incomplete':len(rows)-complete,'flag_mismatch_attempt_ids':mismatches}
 print(json.dumps(result,ensure_ascii=False,indent=2))
 if result['integrity']!='ok' or result['foreign_key_errors'] or result.get('telemetry_verification',{}).get('flag_mismatch_attempt_ids'):sys.exit(1)
