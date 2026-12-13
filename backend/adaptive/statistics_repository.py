"""Read-only, user-scoped snapshot; no collector or migration side effects."""
import sqlite3, json
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from datetime import datetime, timezone


def stamp(value):
    try:
        d=datetime.fromisoformat(value.replace('Z','+00:00'))
        return d.astimezone(timezone.utc) if d.tzinfo else None
    except (AttributeError, ValueError, TypeError): return None


def load(db, uid, extension=None):
    with closing(sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro',uri=True,timeout=30)) as c:
        c.row_factory=sqlite3.Row
        c.execute('PRAGMA query_only=ON'); c.execute('BEGIN')
        rows=[dict(r) for r in c.execute('''SELECT a.*, f.task_fingerprint, f.fingerprint_version, e.mate_in
            FROM task_attempts a LEFT JOIN exercise_fingerprints f ON f.exercise_id=a.exercise_id
            LEFT JOIN cdb_exercises e ON e.id=a.exercise_id WHERE a.user_id=? ORDER BY a.id''',(uid,))]
        exposures={r['task_fingerprint']:dict(r) for r in c.execute('SELECT * FROM user_task_exposures WHERE user_id=?',(uid,))}
        aliases=defaultdict(set)
        for old,new in c.execute('SELECT old_fingerprint,new_fingerprint FROM exercise_fingerprint_aliases'):
            aliases[new].add(old)
        events=defaultdict(list)
        for r in c.execute('''SELECT e.* FROM task_attempt_events e JOIN task_attempts a ON a.id=e.attempt_id
             WHERE a.user_id=? ORDER BY e.attempt_id,e.sequence_number''',(uid,)):
            d=dict(r)
            try: meta=json.loads(d['metadata_json'] or '{}'); d['meta']=meta if isinstance(meta,dict) else {}
            except (ValueError,TypeError): d['meta']={}; d['invalid_meta']=True
            events[d['attempt_id']].append(d)
        topics={r[0] for r in c.execute('SELECT DISTINCT topic FROM cdb_exercises') if r[0]}
        topics.update(r['topic_snapshot'] for r in rows if r['topic_snapshot'])
        watermark={'attempt_id':max((r['id'] for r in rows),default=None),'event_id':max((e['id'] for es in events.values() for e in es),default=None),'attempt_count':len(rows),'event_count':sum(map(len,events.values())),'exposure_count':len(exposures),'last_exposure_at':max((x['last_seen_at'] for x in exposures.values() if stamp(x['last_seen_at'])),key=stamp,default=None)}
        if extension is not None: extension(c, rows, exposures, aliases, watermark)
    seen=set()
    for r in sorted(rows,key=lambda x:(stamp(x['started_at']) or datetime.min.replace(tzinfo=timezone.utc),x['id'])):
        fp=r['task_fingerprint']; start=stamp(r['started_at']); prior=fp in seen
        keys={fp}|aliases.get(fp,set())
        ambiguous=not fp or r['fingerprint_version']!='v2' or start is None
        for key in keys:
            x=exposures.get(key)
            if x:
                first=stamp(x['first_seen_at']); solution=stamp(x['first_solution_viewed_at'])
                if first is None: ambiguous=True
                elif start and (first<start or (key!=fp and first<=start)): prior=True
                if solution and start and solution<start: prior=True
        if fp: seen.add(fp)
        if prior or r['first_exposure']==0 or (r['attempt_number'] or 0)>1: r['exposure']='repeat'
        elif not ambiguous and r['first_exposure']==1 and r['attempt_number']==1 and fp in exposures: r['exposure']='new'
        else: r['exposure']='unknown'
        r['events']=events[r['id']]
    return rows,topics,watermark
