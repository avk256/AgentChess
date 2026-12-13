"""Replace current explicit mappings from a human-reviewed JSON array; snapshots untouched."""
import argparse,json,sqlite3,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from adaptive.skill_taxonomy import VERSION,expand
ACTIVITIES={'recognition','calculation','mating','conversion','defense',None}
def apply(c,entries):
    parents=dict(c.execute('SELECT id,parent_id FROM skills WHERE active=1')); seen=set()
    for entry in entries:
        eid=entry['exercise_id'];labels=entry['skills'];reference=entry['reference']
        if type(eid) is not int or eid in seen or not isinstance(reference,str) or not reference.strip() or len(reference)>300 or not isinstance(labels,list) or not labels:raise ValueError('Invalid/duplicate exercise or missing reviewed reference')
        seen.add(eid)
        if not c.execute('SELECT 1 FROM cdb_exercises WHERE id=?',(eid,)).fetchone():raise ValueError(f'Unknown exercise {eid}')
        ids=set();rows=[]
        for item in labels:
            skill=item['skill_id'];primary=item['is_primary'];activity=item.get('activity_type')
            if type(primary) is not bool or skill in ids or activity not in ACTIVITIES:raise ValueError(f'Invalid label for exercise {eid}')
            ids.add(skill);weight=1 if primary else .5;expand(parents,[(skill,weight)])
            rows.append((eid,skill,int(primary),weight,'reviewed:'+reference,'mapped',VERSION,activity))
        if not any(r[2] for r in rows):raise ValueError(f'Exercise {eid} must have a primary skill')
        c.execute('DELETE FROM task_skills WHERE exercise_id=? AND taxonomy_version=?',(eid,VERSION))
        c.executemany('INSERT INTO task_skills VALUES(?,?,?,?,?,?,?,?)',rows)
    return len(seen)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mapping',type=Path);p.add_argument('--db',type=Path,default=Path('data/agentchess.sqlite3'));p.add_argument('--apply',action='store_true');a=p.parse_args()
    entries=json.loads(a.mapping.read_text(encoding='utf-8'))
    if not isinstance(entries,list):p.error('Expected a JSON array')
    with sqlite3.connect(a.db.resolve().as_uri()+'?mode=rw',uri=True) as c:
        c.execute('PRAGMA foreign_keys=ON');c.execute('BEGIN IMMEDIATE')
        try:
            n=apply(c,entries)
            if c.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('Foreign key error')
            if a.apply:c.commit()
            else:c.rollback()
            print(json.dumps({'updated_exercises':n,'dry_run':not a.apply,'taxonomy_version':VERSION}))
        except BaseException:c.rollback();raise
if __name__=='__main__':main()
