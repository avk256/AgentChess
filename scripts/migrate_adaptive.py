import argparse, sqlite3, sys, os, json, datetime
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from adaptive.schema import migrate
p=argparse.ArgumentParser(); p.add_argument('--dry-run',action='store_true'); p.add_argument('--db',type=Path,default=Path(os.environ.get('AGENTCHESS_DATA','data'))/'agentchess.sqlite3'); a=p.parse_args()
if not a.db.is_file(): p.error('Database not found')
with sqlite3.connect(a.db) as source:
 if a.dry_run:
  c=sqlite3.connect(':memory:'); source.backup(c)
 else:
  backup=a.db.with_name(a.db.name+'.'+datetime.datetime.now().strftime('%Y%m%d%H%M%S%f')+'.bak'); fd=os.open(backup,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600); os.close(fd)
  with sqlite3.connect(backup) as target: source.backup(target)
  c=source
 migrate(c)
 print(json.dumps({'dry_run':a.dry_run,'attempts':c.execute('SELECT count(*) FROM task_attempts').fetchone()[0],'fingerprints':c.execute('SELECT count(*) FROM exercise_fingerprints').fetchone()[0],'integrity':c.execute('PRAGMA integrity_check').fetchone()[0],'telemetry2_migration_complete':bool(c.execute("SELECT 1 FROM schema_migrations WHERE version='0.6.0-telemetry2'").fetchone()),'fingerprint_versions':dict(c.execute('SELECT fingerprint_version,count(*) FROM exercise_fingerprints GROUP BY fingerprint_version')),'skill_profile_migration_complete':bool(c.execute("SELECT 1 FROM schema_migrations WHERE version='0.6.2'").fetchone()),'skills':c.execute('SELECT count(*) FROM skills').fetchone()[0],'skill_mapping_status':dict(c.execute('SELECT status,count(*) FROM task_skills GROUP BY status')),'foreign_key_errors':len(c.execute('PRAGMA foreign_key_check').fetchall())}))
