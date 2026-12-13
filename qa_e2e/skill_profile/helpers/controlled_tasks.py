"""Create explicitly synthetic catalogue records, never synthetic learning attempts.
Only a marked isolated database may be modified. Retain records for auditability.
"""
import sqlite3
import os
from pathlib import Path
import uuid
import hashlib
import json
from contextlib import closing
from .isolation import verify_copy

PREFIX = 'qa_fixture:'


def _copy_row(c, table, key, value, changes):
    # Table names and columns come only from the fixed call sites below and SQLite schema.
    row = c.execute(f'SELECT * FROM {table} WHERE {key}=?', (value,)).fetchone()
    if row is None:
        raise AssertionError(f'Missing {table} row {value}')
    fields = dict(row)
    fields.update(changes)
    if table != 'exercise_fingerprints':
        fields.pop('id', None)
    cols = ','.join('"'+k+'"' for k in fields)
    marks = ','.join('?' for _ in fields)
    return c.execute(f'INSERT INTO {table} ({cols}) VALUES ({marks})', tuple(fields.values())).lastrowid


def clone_task(db, task, secondary=(), primary=None):
    """Clone source record/exercise/fingerprint and labels atomically.
    Secondary labels are artificial test metadata, not expert classifications.
    """
    verify_copy(db)
    assert Path(os.environ['QA_DB']).resolve()==Path(db).resolve(), 'QA_DB mismatch'
    marker = PREFIX + uuid.uuid4().hex
    with closing(sqlite3.connect(db, timeout=30)) as c:
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        with c:
            c.execute('BEGIN IMMEDIATE')
            e = c.execute('SELECT * FROM cdb_exercises WHERE id=?', (task['id'],)).fetchone()
            assert e is not None and e['record_id'] == task['record_id']
            f = c.execute('SELECT * FROM exercise_fingerprints WHERE exercise_id=?', (task['id'],)).fetchone()
            assert f is not None and f['task_fingerprint'] == task['task_fingerprint'] and f['position_hash'] == task['position_hash']
            r = c.execute('SELECT * FROM cdb_records WHERE id=?', (e['record_id'],)).fetchone()
            # Use a separately identifiable, synthetic source, not a falsely attributed real book.
            source = _copy_row(c, 'cdb_sources', 'id', r['source_id'], {
                'filename':marker.replace(':','_')+'.cdb', 'origin_path':marker,
                'sha256':hashlib.sha256(marker.encode()).hexdigest(), 'title':'QA synthetic catalogue source',
                'metadata_json':json.dumps({'qa_fixture':marker,'original_source_id':r['source_id']}),
                'games_count':1,'chapters_count':0,'report_json':None})
            original = r['original_id']
            rid = _copy_row(c, 'cdb_records', 'id', r['id'], {'source_id':source})
            eid = _copy_row(c, 'cdb_exercises', 'id', e['id'], {'record_id':rid})
            _copy_row(c, 'exercise_fingerprints', 'exercise_id', e['id'], {'exercise_id':eid})
            labels = c.execute("SELECT * FROM task_skills WHERE exercise_id=? AND taxonomy_version='1' AND status='mapped'", (e['id'],)).fetchall()
            assert len(labels)==1 and labels[0]['weight']==1, 'Use an original single-label task'
            label = dict(labels[0]); label.update(exercise_id=eid,mapping_source=marker)
            if primary is not None: label['skill_id']=primary
            c.execute('INSERT INTO task_skills('+','.join(label)+') VALUES('+','.join('?' for _ in label)+')',tuple(label.values()))
            for skill in secondary:
                c.execute("INSERT INTO task_skills(exercise_id,skill_id,is_primary,weight,mapping_source,status,taxonomy_version,activity_type) VALUES(?,?,0,0.5,?,'mapped','1','mating')", (eid,skill,marker))
            assert not c.execute('PRAGMA foreign_key_check').fetchone()
    return {**task,'id':eid,'record_id':rid,'original_id':original,'source_id':source,'qa_fixture':marker,'qa_source_id':task['id']}


def record_fixtures(check, origin, tasks):
    """Append a separate fixture audit; natural coverage remains unmodified."""
    with closing(sqlite3.connect(check.t.db, timeout=15)) as c:
        c.row_factory=sqlite3.Row
        items=[]
        for x in tasks:
            labels=[dict(r) for r in c.execute('SELECT skill_id,weight,is_primary,mapping_source FROM task_skills WHERE exercise_id=? AND status=\'mapped\' ORDER BY skill_id',(x['id'],))]
            items.append({**{k:x.get(k) for k in ('id','source_id','record_id','task_fingerprint','position_hash','qa_source_id','qa_fixture')},'labels':labels})
    with (check.folder/'controlled_catalogue.jsonl').open('a',encoding='utf-8') as f:
        f.write(json.dumps({'test':check.test,'user':check.t.username,'origin':origin,'tasks':items},ensure_ascii=False)+'\n')
