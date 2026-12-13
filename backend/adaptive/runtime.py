"""Request-scoped routing to minimal disposable SQLite state."""
import sqlite3, threading, uuid, json
from contextvars import ContextVar
from pathlib import Path
from adaptive.schema import now, rebuild
from adaptive.temporary_store import Settings, TemporaryStore, ClosingConnection

workspace = ContextVar('workspace', default=None)
lock = threading.RLock()
_store = None
TABLES = ('learning_requests','task_attempt_events','task_attempts','user_task_progress','user_task_exposures','attempts','exercise_sessions','games','stockfish_solutions')


def permanent_connect(db):
    c = sqlite3.connect(str(db), timeout=60, factory=ClosingConnection)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    return c


def connect(db):
    from adaptive.telemetry import transaction, BorrowedConnection
    if transaction.get() is not None:return BorrowedConnection(transaction.get())
    handle = workspace.get()
    if handle is None:
        return permanent_connect(db)
    if Path(db).resolve() != handle.store.permanent:
        raise RuntimeError('Wrong permanent database for temporary workspace')
    return handle.store.connect(handle)


def initialize(db, settings=None):
    global _store
    with lock:
        if _store is None:
            _store = TemporaryStore(db, settings or Settings.load())
        elif _store.permanent != Path(db).resolve():
            raise RuntimeError('Temporary store already initialized for a different database')
        return _store


def shutdown():
    global _store
    with lock:
        if _store is not None:
            _store.close()
            _store = None


def clear(uid):
    with lock:
        if _store is not None:
            _store.clear(uid)


def expire_temporary():
    with lock:
        if _store is not None:
            _store.expire()


def temporary(db, uid):
    return initialize(db).acquire(uid)


def clear_previous_exercise(uid, keep_session):
    handle = workspace.get()
    if handle is not None:
        if handle.user_id != uid:
            raise RuntimeError('Wrong temporary workspace owner')
        handle.store.clear_exercise(uid, keep_session)

def keep_exercise(c,uid,sid):
    if workspace.get() is not None:
        c.execute('DELETE FROM exercise_sessions WHERE user_id=? AND id<>?',(uid,sid))
        c.execute('DELETE FROM attempts WHERE user_id=?',(uid,))
        c.execute('DELETE FROM stockfish_solutions WHERE user_id=?',(uid,))

def event(c,sid,kind,move=None,correct=None,number=None,metadata=None,after_completion=False):
 if workspace.get():return
 a=c.execute('SELECT id,status FROM task_attempts WHERE session_id=?',(sid,)).fetchone()
 if not a or (a[1]!='started' and not after_completion):return
 if a[1]!='started':metadata={**(metadata or {}),'phase':'post_completion'}
 if a:c.execute('''INSERT INTO task_attempt_events(attempt_id,event_uuid,sequence_number,event_type,move_uci,is_correct,created_at,move_number,metadata_json) VALUES(?,?,(SELECT coalesce(max(sequence_number),0)+1 FROM task_attempt_events WHERE attempt_id=?),?,?,?,?,?,?)''',(a[0],uuid.uuid4().hex,a[0],kind,move,correct,now(),number,json.dumps(metadata,ensure_ascii=False) if metadata is not None else None))
def begin(c,sid):
 if workspace.get():return None
 s=c.execute('''SELECT s.*,e.topic,e.difficulty,e.readiness,e.validation_method,f.task_fingerprint FROM exercise_sessions s JOIN cdb_exercises e ON e.id=s.exercise_id JOIN exercise_fingerprints f ON f.exercise_id=e.id WHERE s.id=?''',(sid,)).fetchone()
 if not s:return None
 uid,eid=s['user_id'],s['exercise_id']; stamp=now()
 first=not c.execute('''SELECT 1 FROM user_task_exposures WHERE user_id=? AND (task_fingerprint=? OR task_fingerprint IN (SELECT old_fingerprint FROM exercise_fingerprint_aliases WHERE new_fingerprint=?))''',(uid,s['task_fingerprint'],s['task_fingerprint'])).fetchone()
 c.execute('''INSERT INTO user_task_exposures VALUES(?,?,?,?,NULL,1,'exercise') ON CONFLICT(user_id,task_fingerprint) DO UPDATE SET last_seen_at=excluded.last_seen_at,exposure_count=exposure_count+1''',(uid,s['task_fingerprint'],stamp,stamp))
 kind=s['session_type']; cur=c.execute('''INSERT INTO task_attempts(user_id,exercise_id,session_id,attempt_number,started_at,status,first_exposure,user_moves_count,illegal_moves_count,solution_viewed,stockfish_used,active_seconds,assessment_type,evaluation_scope,topic_snapshot,difficulty_snapshot,readiness_snapshot,validation_method_snapshot,data_origin,telemetry_complete) VALUES(?,?,?,(SELECT count(*)+1 FROM task_attempts WHERE user_id=? AND exercise_id=?),?,'started',?,0,0,0,0,0,?,?,?,?,?,?,'native',0)''',(uid,eid,sid,uid,eid,stamp,int(first),{'VERIFIED':'verified','SOURCE_LINE':'author_line'}.get(kind,'study'),{'VERIFIED':'first_move','SOURCE_LINE':'full_line'}.get(kind,'study'),s['topic'],s['difficulty'],s['readiness'],s['validation_method']))
 c.execute('UPDATE task_attempts SET telemetry_version=2,last_activity_at=?,active_anchor_at=?,active_visible=1 WHERE session_id=?',(stamp,stamp,sid))
 from adaptive.skill_taxonomy import snapshot
 snapshot(c,cur.lastrowid,eid)
 event(c,sid,'task_started');rebuild(c);return cur.lastrowid

def finish(c,sid,status):
 if workspace.get():return
 from adaptive.telemetry import activity
 if status!='interrupted':activity(c,sid,False)
 c.execute('''UPDATE task_attempts SET status=?,finished_at=?,duration_seconds=max(0,(julianday(?) - julianday(started_at))*86400),independent_success=CASE WHEN ? IN ('solved_clean','solved_with_errors') THEN 1 WHEN ? IN ('solved_assisted','solution_revealed') THEN 0 END,first_attempt_success=CASE WHEN attempt_number=1 AND ? IN ('solved_clean','solved_with_errors','solved_assisted','solution_revealed') THEN (?='solved_clean') END WHERE session_id=? AND status='started' ''',(status,now(),now(),status,status,status,status,sid));rebuild(c);verify(c,sid)


def expire(c,seconds=None):
 if workspace.get():return
 if seconds is None:
  from adaptive.telemetry import timing
  seconds=timing()[2]
 for r in c.execute("SELECT session_id,last_activity_at FROM task_attempts WHERE status='started' AND (julianday(?) - julianday(coalesce(last_activity_at,started_at)))*86400 >= ?",(now(),seconds)).fetchall():
  event(c,r[0],'task_interrupted',metadata={'reason':'timeout'})
  finish(c,r[0],'interrupted')
  c.execute('UPDATE task_attempts SET finished_at=coalesce(last_activity_at,started_at),duration_seconds=max(0,(julianday(coalesce(last_activity_at,started_at))-julianday(started_at))*86400) WHERE session_id=?',(r[0],))
  verify(c,r[0])

def verify(c,sid):
 r=c.execute('SELECT * FROM task_attempts WHERE session_id=?',(sid,)).fetchone()
 if not r or r['telemetry_version']!=2 or r['status'] not in ('solved_clean','solved_with_errors','solved_assisted','study_completed','solution_revealed','abandoned','interrupted'):return
 counts=dict(c.execute("SELECT event_type,count(*) FROM task_attempt_events WHERE attempt_id=? AND coalesce(json_extract(metadata_json,'$.phase'),'')!='post_completion' GROUP BY event_type",(r['id'],)))
 terminal={'solved_clean':'task_solved','solved_with_errors':'task_solved','solved_assisted':'task_solved','study_completed':'task_solved','solution_revealed':'solution_opened','abandoned':'task_abandoned','interrupted':'task_interrupted'}[r['status']]
 ok=counts.get('task_started',0)==1 and (counts.get(terminal,0)==1 or (r['status']=='solution_revealed' and counts.get('stockfish_solve',0)==1)) and counts.get('move_played',0)==r['user_moves_count'] and counts.get('incorrect_move',0)==r['mistakes_count'] and counts.get('hint_requested',0)==r['hints_count'] and counts.get('illegal_move',0)==r['illegal_moves_count'] and 0<=r['active_seconds']<=r['duration_seconds']+0.01
 first=c.execute("SELECT is_correct FROM task_attempt_events WHERE attempt_id=? AND event_type='move_played' AND coalesce(json_extract(metadata_json,'$.phase'),'')!='post_completion' ORDER BY sequence_number LIMIT 1",(r['id'],)).fetchone()
 seq=c.execute('SELECT count(*),coalesce(max(sequence_number),0),coalesce(min(sequence_number),0) FROM task_attempt_events WHERE attempt_id=?',(r['id'],)).fetchone()
 ok=ok and (first[0] if first else None)==r['first_move_correct'] and seq[0]==seq[1] and seq[2]==1 and bool(r['stockfish_used'])==bool(counts.get('stockfish_solve',0)+counts.get('stockfish_play_from',0)) and bool(r['solution_viewed'])==bool(counts.get('solution_opened',0)+counts.get('stockfish_solve',0))
 correct=c.execute("SELECT count(*) FROM task_attempt_events WHERE attempt_id=? AND event_type='move_played' AND is_correct=1 AND coalesce(json_extract(metadata_json,'$.phase'),'')!='post_completion'",(r['id'],)).fetchone()[0]
 credit=c.execute("SELECT coalesce(sum(json_extract(metadata_json,'$.credited_seconds')),0) FROM task_attempt_events WHERE attempt_id=? AND event_type IN ('activity_heartbeat','activity_interval')",(r['id'],)).fetchone()[0]
 ok=ok and counts.get('correct_move',0)==correct and abs(credit-r['active_seconds'])<0.01
 c.execute('UPDATE task_attempts SET telemetry_complete=? WHERE id=?',(int(ok),r['id']))
