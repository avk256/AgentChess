"""Read-only personal statistics views and hint-state policy for the 0.6.0 UI."""
import logging


def hint_policy(c, uid, sid, tracked):
    row = c.execute('SELECT finished,hint_count FROM exercise_sessions WHERE id=? AND user_id=?', (sid, uid)).fetchone()
    if row is None:
        raise LookupError('Сесію не знайдено')
    state = None
    if tracked:
        a = c.execute('SELECT status FROM task_attempts WHERE session_id=? AND user_id=?', (sid, uid)).fetchone()
        state = a[0] if a else None
    if row[0] or (tracked and state not in ('started', 'solution_revealed')):
        return 'restart', state, row[1]
    return ('study' if tracked and state == 'solution_revealed' else 'count'), state, row[1]


def exposures_for_task(c, uid, eid):
    fp = c.execute('SELECT * FROM exercise_fingerprints WHERE exercise_id=?', (eid,)).fetchone()
    if fp is None:
        return None
    rows = c.execute('''SELECT x.*, CASE WHEN x.task_fingerprint=? THEN 'direct' ELSE 'legacy_alias' END AS match_type
        FROM user_task_exposures x WHERE x.user_id=? AND (x.task_fingerprint=? OR x.task_fingerprint IN
        (SELECT old_fingerprint FROM exercise_fingerprint_aliases WHERE new_fingerprint=?))
        ORDER BY x.first_seen_at''', (fp['task_fingerprint'], uid, fp['task_fingerprint'], fp['task_fingerprint'])).fetchall()
    return {'fingerprint': dict(fp), 'exposures': [dict(r) for r in rows]}


def all_exposures(c, uid):
    rows = [dict(r) for r in c.execute('SELECT * FROM user_task_exposures WHERE user_id=? ORDER BY last_seen_at DESC', (uid,))]
    direct = {}
    for eid, fingerprint in c.execute('SELECT exercise_id,task_fingerprint FROM exercise_fingerprints'):
        direct.setdefault(fingerprint, []).append(eid)
    aliases = {}
    for old, new in c.execute('SELECT old_fingerprint,new_fingerprint FROM exercise_fingerprint_aliases'):
        aliases.setdefault(old, set()).update(direct.get(new, []))
    for row in rows:
        key = row['task_fingerprint']
        row['direct_exercise_ids'] = sorted(direct.get(key, []))
        row['alias_exercise_ids'] = sorted(aliases.get(key, set()) - set(row['direct_exercise_ids']))
    return rows


def export_personal(c, uid, include_skills=False):
    queries = {
        'attempts': 'SELECT * FROM task_attempts WHERE user_id=? ORDER BY id DESC',
        'events': 'SELECT e.* FROM task_attempt_events e JOIN task_attempts a ON a.id=e.attempt_id WHERE a.user_id=? ORDER BY e.attempt_id,e.sequence_number',
        'progress': 'SELECT * FROM user_task_progress WHERE user_id=? ORDER BY exercise_id',
        'exposures': 'SELECT * FROM user_task_exposures WHERE user_id=? ORDER BY first_seen_at',
    }
    if include_skills and c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='attempt_skill_snapshots'").fetchone():
        queries['skill_snapshots']='SELECT s.* FROM attempt_skill_snapshots s JOIN task_attempts a ON a.id=s.attempt_id WHERE a.user_id=? ORDER BY s.attempt_id,s.skill_id'
    return {key: [dict(r) for r in c.execute(query, (uid,))] for key, query in queries.items()}


class NoQueryAccessLog(logging.Filter):
    """Uvicorn's standard access record contains (addr, method, target, version, status)."""
    def filter(self, record):
        if isinstance(record.args, tuple) and len(record.args) == 5 and isinstance(record.args[2], str):
            args = list(record.args)
            args[2] = args[2].split('?', 1)[0]
            record.args = tuple(args)
        return True


def install_access_filter():
    logger = logging.getLogger('uvicorn.access')
    if not any(isinstance(f, NoQueryAccessLog) for f in logger.filters):
        logger.addFilter(NoQueryAccessLog())
