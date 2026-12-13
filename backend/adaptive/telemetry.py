"""Transactional telemetry helpers for the 0.6.0 hardening patch."""
import datetime as dt
import hashlib
import json
import uuid
import os
from pathlib import Path
from contextlib import contextmanager
from contextvars import ContextVar
from adaptive.schema import now

transaction = ContextVar('learning_transaction', default=None)

class BorrowedConnection:
    def __init__(self, connection): self.connection = connection
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def __getattr__(self, name): return getattr(self.connection, name)
    def commit(self): pass
    def close(self): pass
    def rollback(self): raise RuntimeError('Nested rollback is not supported')

@contextmanager
def atomic(connect):
    if transaction.get() is not None:
        yield transaction.get(); return
    c = connect()
    try:
        from adaptive.runtime import workspace
        c.execute('BEGIN' if workspace.get() is not None else 'BEGIN IMMEDIATE')
        token = transaction.set(c)
        try:
            yield c
            c.commit()
        except BaseException:
            c.rollback(); raise
        finally: transaction.reset(token)
    finally: c.close()

def timing():
    path=Path(os.environ.get('AGENTCHESS_ADAPTIVE_CONFIG', Path(__file__).resolve().parents[2]/'config/adaptive_learning.json'))
    raw=json.loads(path.read_text(encoding='utf-8')).get('statistics',{})
    heartbeat=int(raw.get('heartbeat_seconds',15)); idle=int(raw.get('idle_timeout_seconds',120)); interrupt=int(raw.get('interrupt_timeout_seconds',1800))
    if not 0 < heartbeat <= idle < interrupt:raise ValueError('Invalid statistics timeouts')
    return heartbeat,idle,interrupt

def elapsed(a,b):
    return max(0., (dt.datetime.fromisoformat(b)-dt.datetime.fromisoformat(a)).total_seconds())

def activity(c,sid,visible=True,heartbeat=False):
    r=c.execute("SELECT started_at,last_activity_at,active_anchor_at,active_visible FROM task_attempts WHERE session_id=? AND status='started'",(sid,)).fetchone()
    if not r:return 0
    stamp=now(); delta=elapsed(r[2] or stamp,stamp)
    interval,idle,_=timing()
    credit=min(delta,float(interval)) if r[3] and delta<=idle else 0.
    c.execute('UPDATE task_attempts SET active_seconds=coalesce(active_seconds,0)+?,last_activity_at=?,active_anchor_at=?,active_visible=? WHERE session_id=?',(credit,stamp,stamp,int(visible),sid))
    from adaptive.runtime import event
    event(c,sid,'activity_heartbeat' if heartbeat else 'activity_interval',metadata={'visible':bool(visible),'credited_seconds':credit,'interval_seconds':delta})
    return credit

def exposure(c,uid,fingerprint,kind,solution=False):
    stamp=now()
    c.execute('''INSERT INTO user_task_exposures(user_id,task_fingerprint,first_seen_at,last_seen_at,first_solution_viewed_at,exposure_count,exposure_type) VALUES(?,?,?,?,?,1,?) ON CONFLICT(user_id,task_fingerprint) DO UPDATE SET last_seen_at=excluded.last_seen_at, exposure_count=exposure_count+1,exposure_type=excluded.exposure_type,first_solution_viewed_at=coalesce(first_solution_viewed_at,excluded.first_solution_viewed_at)''',(uid,fingerprint,stamp,stamp,stamp if solution else None,kind))

def catalog_exposure(c,uid,rid,kind,solution=False):
    for (fp,) in c.execute('SELECT DISTINCT f.task_fingerprint FROM exercise_fingerprints f JOIN cdb_exercises e ON e.id=f.exercise_id WHERE e.record_id=?',(rid,)):
        exposure(c,uid,fp,kind,solution)

def session_exposure(c,sid,kind,solution=False):
    r=c.execute('SELECT a.user_id,f.task_fingerprint FROM task_attempts a JOIN exercise_fingerprints f ON f.exercise_id=a.exercise_id WHERE a.session_id=?',(sid,)).fetchone()
    if r:exposure(c,r[0],r[1],kind,solution)

def position_key(fen):
    import chess
    b=chess.Board(fen)
    return ' '.join(b.fen(en_passant='legal').split()[:4])

def fingerprint_rows(c,where=''):
    cols={r[1] for r in c.execute('PRAGMA table_info(cdb_exercises)')}
    goal='e.goal_type' if 'goal_type' in cols else 'NULL'
    return c.execute(f"SELECT e.id,e.starting_fen,e.topic,e.mate_in,e.readiness,e.validation_method,{goal} FROM cdb_exercises e {where}").fetchall()

def fingerprint_values(row):
    eid,fen,topic,mate,ready,method,goal=row
    h=lambda x:hashlib.sha256(x.encode()).hexdigest()
    raw=' '.join(fen.split()[:4])
    try:
        pos=position_key(fen)
    except ImportError:
        return h(raw),h(json.dumps([raw,topic,mate,ready,method],ensure_ascii=False)),'v1'
    except ValueError:
        # Never merge unrelated invalid positions. Keep catalogue record accessible.
        return h(raw),h(json.dumps([raw,topic,mate,ready,method,goal,eid],ensure_ascii=False)),'v2_invalid'
    payload=json.dumps([pos,topic,goal,mate,ready,method],ensure_ascii=False,separators=(',',':'))
    return h(pos),h(payload),'v2'

def upgrade(c):
    cols={r[1] for r in c.execute('PRAGMA table_info(task_attempts)')}
    for name,typ in [('last_activity_at','TEXT'),('active_anchor_at','TEXT'),('active_visible','INTEGER DEFAULT 0'),('telemetry_version','INTEGER DEFAULT 1')]:
        if name not in cols:c.execute(f'ALTER TABLE task_attempts ADD COLUMN {name} {typ}')
    c.execute('''CREATE TABLE IF NOT EXISTS learning_requests(user_id INTEGER NOT NULL REFERENCES users(id),request_id TEXT NOT NULL,operation TEXT NOT NULL,payload_hash TEXT NOT NULL,response_json TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(user_id,request_id))''')
    c.execute('CREATE TABLE IF NOT EXISTS exercise_fingerprint_aliases(old_fingerprint TEXT NOT NULL,new_fingerprint TEXT NOT NULL,PRIMARY KEY(old_fingerprint,new_fingerprint))')
    c.execute('CREATE INDEX IF NOT EXISTS task_attempt_activity ON task_attempts(status,last_activity_at)')
    c.execute('UPDATE task_attempts SET last_activity_at=coalesce(finished_at,(SELECT max(created_at) FROM task_attempt_events WHERE attempt_id=task_attempts.id),started_at) WHERE last_activity_at IS NULL')
    # Schema and hash migration have distinct completion markers. No synthetic historic events.
    c.execute("INSERT OR IGNORE INTO schema_migrations VALUES(?,?,?)",('0.6.0-telemetry2-schema','Transactional learning telemetry',now()))
    try:import chess
    except ImportError:return
    if c.execute("SELECT 1 FROM schema_migrations WHERE version='0.6.0-telemetry2'").fetchone():return
    old_by_id=dict(c.execute('SELECT exercise_id,task_fingerprint FROM exercise_fingerprints'))
    mapping={}
    for row in fingerprint_rows(c):
        eid=row[0]; ph,fp,version=fingerprint_values(row)
        old=old_by_id.get(eid)
        if old is not None:mapping.setdefault(old,set()).add(fp)
        c.execute('UPDATE exercise_fingerprints SET position_hash=?,task_fingerprint=?,fingerprint_version=? WHERE exercise_id=?',(ph,fp,version,eid))
    # Many-to-one histories merge. If an old task hash splits, retain old data
    # and use aliases for conservative exposure classification (no duplicated counters).
    for old,targets in mapping.items():
        if len(targets)!=1:
            for new in targets:c.execute('INSERT OR IGNORE INTO exercise_fingerprint_aliases VALUES(?,?)',(old,new))
            continue
        new=next(iter(targets))
        if old==new:continue
        for r in c.execute('SELECT * FROM user_task_exposures WHERE task_fingerprint=?',(old,)).fetchall():
            c.execute('''INSERT INTO user_task_exposures VALUES(?,?,?,?,?,?,?) ON CONFLICT(user_id,task_fingerprint) DO UPDATE SET first_seen_at=min(first_seen_at,excluded.first_seen_at),last_seen_at=max(last_seen_at,excluded.last_seen_at),first_solution_viewed_at=coalesce(min(first_solution_viewed_at,excluded.first_solution_viewed_at),first_solution_viewed_at,excluded.first_solution_viewed_at),exposure_count=exposure_count+excluded.exposure_count''',(r[0],new,*r[2:]))
        c.execute('DELETE FROM user_task_exposures WHERE task_fingerprint=?',(old,))
    c.execute('INSERT INTO schema_migrations VALUES(?,?,?)',('0.6.0-telemetry2','Telemetry hardening and normalized fingerprints',now()))

def cached(c,uid,key,operation,payload):
    if not key:return None
    if len(key)>128:raise ValueError('Request ID too long')
    h=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
    r=c.execute('SELECT operation,payload_hash,response_json FROM learning_requests WHERE user_id=? AND request_id=?',(uid,key)).fetchone()
    if r:
        if (r[0],r[1])!=(operation,h):raise ValueError('Request ID already used for another operation')
        return json.loads(r[2])
    return None

def remember(c,uid,key,operation,payload,result):
    if key:c.execute('INSERT INTO learning_requests VALUES(?,?,?,?,?,?)',(uid,key,operation,hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest(),json.dumps(result,ensure_ascii=False),now()))
