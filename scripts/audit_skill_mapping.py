"""Read-only mapping coverage; run after migration."""
import argparse,json,sqlite3,sys
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from adaptive.skill_taxonomy import VERSION,expand
p=argparse.ArgumentParser();p.add_argument('--db',type=Path,default=Path('data/agentchess.sqlite3'));a=p.parse_args()
with sqlite3.connect(a.db.resolve().as_uri()+'?mode=ro',uri=True) as c:
    parents=dict(c.execute('SELECT id,parent_id FROM skills'));labels={};states={}
    for eid,s,w,status in c.execute('SELECT exercise_id,skill_id,weight,status FROM task_skills WHERE taxonomy_version=?',(VERSION,)):
        states.setdefault(eid,set()).add(status)
        if status=='mapped':labels.setdefault(eid,[]).append((s,w))
    count=Counter();coverage=Counter();unknown=Counter()
    for eid,topic in c.execute('SELECT id,topic FROM cdb_exercises'):
        state='mapped' if eid in labels else 'excluded' if 'excluded' in states.get(eid,()) else 'unknown' if eid in states else 'missing'
        count[state]+=1
        if state in ('unknown','missing'):unknown[str(topic)]+=1
        coverage.update(expand(parents,labels.get(eid,[])).keys())
    print(json.dumps({'taxonomy_version':VERSION,'status':dict(count),'coverage':dict(coverage),'unknown_topics':dict(unknown),'integrity':c.execute('PRAGMA integrity_check').fetchone()[0],'foreign_key_errors':len(c.execute('PRAGMA foreign_key_check').fetchall())},ensure_ascii=False,indent=2))
