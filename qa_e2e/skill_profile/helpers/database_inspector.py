from ...pages.trainer import rows
import json

def attempts(t):
    return rows(t.db,'SELECT * FROM task_attempts WHERE user_id=? ORDER BY id',(t.uid,))

def verify_attempt(t,task,status,*,hints=0,errors=0,first=None):
    a=t.attempt(status=status,telemetry_complete=1,telemetry_version=2,exercise_id=task['id'],hints_count=hints,mistakes_count=errors,evaluation_scope=task['scope'])
    if first is not None: assert a['first_exposure']==first
    assert a['task_fingerprint_snapshot']==task['task_fingerprint']
    assert a['position_hash_snapshot']==task['position_hash']
    assert a['independent_success']==int(status in ('solved_clean','solved_with_errors'))
    events=t.events(); assert [e['sequence_number'] for e in events]==list(range(1,len(events)+1))
    assert len({e['event_uuid'] for e in events})==len(events)
    active_events=[(e,json.loads(e['metadata_json'] or '{}')) for e in events if json.loads(e['metadata_json'] or '{}').get('phase')!='post_completion']
    types=[e['event_type'] for e,m in active_events]
    assert types.count('task_started')==1
    assert types.count('move_played')==a['user_moves_count']
    assert types.count('incorrect_move')==errors
    assert types.count('hint_requested')==hints
    assert 0<=a['active_seconds']<=a['duration_seconds']+.01
    credits=sum(m.get('credited_seconds',0) for e,m in active_events if e['event_type'] in ('activity_heartbeat','activity_interval'))
    assert abs(credits-a['active_seconds'])<.01
    first_move=next((e['is_correct'] for e,m in active_events if e['event_type']=='move_played'),None)
    assert first_move==a['first_move_correct']
    if status=='solution_revealed':assert 'solution_opened' in types or 'stockfish_solve' in types
    else:
        assert types.count('task_solved')==1
        assert [e['move_uci'] for e,m in active_events if e['event_type']=='move_played' and e['is_correct']==1]==task['line'][::2]
    assert rows(t.db,'SELECT skill_id FROM attempt_skill_snapshots WHERE attempt_id=?',(a['id'],))
    return a
