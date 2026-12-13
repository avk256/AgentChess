"""Read consistent history and catalogue; never write profile aggregates."""
from collections import defaultdict,Counter
from datetime import datetime,timezone
import hashlib,json
from .statistics_repository import load,stamp
from .skill_taxonomy import VERSION,classify,expand,normalize
from .skill_mate_validation import assessment

MIN=datetime.min.replace(tzinfo=timezone.utc)
def canonical(fp,forward):
    seen=set()
    while fp:
        if fp in seen:return None
        seen.add(fp); targets=forward.get(fp,set())
        if not targets:return fp
        if len(targets)!=1:return None # historical split is ambiguous, not equivalence
        fp=next(iter(targets))
    return None

def load_skills(db,uid):
    result={}
    def extra(c,rows,exposures,aliases,watermark):
        nodes=[dict(r) for r in c.execute('SELECT * FROM skills ORDER BY rowid')]
        parents={r['id']:r['parent_id'] for r in nodes}
        forward=defaultdict(set)
        for new,olds in aliases.items():
            for old in olds:forward[old].add(new)
        catalog={r['id']:dict(r) for r in c.execute('''SELECT e.id,e.topic,e.mate_in,e.readiness,e.validation_method,f.position_hash,f.task_fingerprint,f.fingerprint_version FROM cdb_exercises e LEFT JOIN exercise_fingerprints f ON f.exercise_id=e.id''')}
        # Read source line only for candidate mate-in-one exercises actually attempted.
        # Lightweight unit fixtures may not contain the full CDB schema.
        candidate_ids={r['exercise_id'] for r in rows if r.get('readiness_snapshot')=='REVIEW_REQUIRED' and r.get('topic_snapshot')=='мат'}
        if candidate_ids and c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cdb_records'").fetchone():
            cols={r[1] for r in c.execute('PRAGMA table_info(cdb_exercises)')}
            goal='e.goal_type' if 'goal_type' in cols else 'NULL'
            for e in c.execute(f'''SELECT e.id,e.starting_fen,{goal} AS goal_type,r.mainline_json FROM cdb_exercises e JOIN cdb_records r ON r.id=e.record_id WHERE e.topic='мат' AND e.mate_in=1'''):
                if e['id'] in candidate_ids:catalog[e['id']].update(dict(e))
        validation_cache={}
        mapping=defaultdict(list); statuses=defaultdict(set); activity=defaultdict(set); mapping_records=[]
        for r in c.execute('SELECT * FROM task_skills WHERE taxonomy_version=? ORDER BY exercise_id,skill_id',(VERSION,)):
            d=dict(r);mapping_records.append(d);statuses[r['exercise_id']].add(r['status'])
            if r['status']=='mapped':
                mapping[r['exercise_id']].append((r['skill_id'],r['weight']))
                if r['activity_type']:activity[r['exercise_id']].add(r['activity_type'])
        coverage=Counter(); per=Counter()
        for eid,e in catalog.items():
            labels=mapping.get(eid,[]); state='mapped' if labels else 'excluded' if 'excluded' in statuses[eid] else 'unknown'
            coverage[state]+=1
            for s in expand(parents,labels):per[s]+=1
        for n in nodes:n['coverage']=per[n['id']];n['classification_status']='mapped' if n['coverage'] else 'unclassified'
        snaps=defaultdict(list); snap_activity=defaultdict(set); snap_meta=defaultdict(list)
        for r in c.execute('''SELECT s.* FROM attempt_skill_snapshots s JOIN task_attempts a ON a.id=s.attempt_id WHERE a.user_id=? AND s.mapping_status='mapped' ''',(uid,)):
            snaps[r['attempt_id']].append((r['skill_id'],r['weight']))
            snap_meta[r['attempt_id']].append({k:r[k] for k in ('skill_id','weight','taxonomy_version','mapping_source','mapping_status','activity_type')})
            if r['activity_type']:snap_activity[r['attempt_id']].add(r['activity_type'])
        # Include exposures from CDB, including all predecessors of canonical hashes.
        by_canon=defaultdict(list); by_pos=defaultdict(list); positions=defaultdict(set); ambiguous_targets=set()
        for e in catalog.values():
            if e['task_fingerprint'] and e['position_hash']:positions[e['task_fingerprint']].add(e['position_hash'])
        for r in rows:
            if r.get('task_fingerprint_snapshot') and r.get('position_hash_snapshot'):positions[r['task_fingerprint_snapshot']].add(r['position_hash_snapshot'])
        for fp,x in exposures.items():
            key=canonical(fp,forward)
            if key:by_canon[key].append((fp,x))
            # Split aliases can be ambiguous for task identity but still establish familiarity.
            targets={fp}; todo=[fp]
            while todo:
                for t in forward.get(todo.pop(),()):
                    if t not in targets:targets.add(t);todo.append(t)
            if key is None:ambiguous_targets.update(targets)
            for p in {p for t in targets for p in positions[t]}:by_pos[p].append((fp,x))
        seen=set();seen_pos=set()
        for r in sorted(rows,key=lambda r:(stamp(r['started_at']) or MIN,r['id'])):
            e=catalog.get(r['exercise_id'],{}); native=bool(r.get('taxonomy_version_snapshot'))
            fp=r.get('task_fingerprint_snapshot') if native else r['task_fingerprint'];version=r.get('fingerprint_version_snapshot') if native else r['fingerprint_version'];pos=r.get('position_hash_snapshot') if native else e.get('position_hash')
            same=normalize(r['topic_snapshot'])==normalize(e.get('topic')) and r.get('readiness_snapshot')==e.get('readiness') and r.get('validation_method_snapshot')==e.get('validation_method') and version=='v2'
            if native:labels=snaps[r['id']];origin='snapshot';mate=r.get('mate_in_snapshot');acts=snap_activity[r['id']]
            else:
                mate=e.get('mate_in') if same else None
                s,state=classify(r['topic_snapshot'],mate);labels=[(s,1)] if s else [];origin='reconstructed';acts=set()
                # No historical fingerprint snapshot: current detailed manual labels cannot be verified.
            r['skill_weights']=expand(parents,labels);r['mapping_origin']=origin;r['mapping_labels']=snap_meta[r['id']] if native else [{'skill_id':s,'weight':w,'mapping_source':'historical_topic','mapping_status':'reconstructed','taxonomy_version':VERSION,'activity_type':None} for s,w in labels];r['activity_types']=sorted(acts);r['skill_mate_in']=mate
            key=canonical(fp,forward);start=stamp(r['started_at']);prior=key in seen;pos_prior=bool(pos and pos in seen_pos);ambiguous=not key or version!='v2' or not start or fp in ambiguous_targets or key in ambiguous_targets
            if not native and not same:ambiguous=True
            matching=by_canon.get(key,[])
            for old,x in matching:
                first=stamp(x['first_seen_at']);sol=stamp(x['first_solution_viewed_at'])
                if not first:ambiguous=True
                elif start and (first<start or (old!=fp and first<=start)):prior=True
                if sol and start and sol<start:prior=True
            for old,x in by_pos.get(pos,[]):
                first=stamp(x['first_seen_at']);sol=stamp(x['first_solution_viewed_at'])
                if start and ((first and first<start) or (sol and sol<start)):pos_prior=True
            if key:seen.add(key)
            if pos:seen_pos.add(pos)
            if prior or r['first_exposure']==0 or (r['attempt_number'] or 0)>1:r['skill_exposure']='repeat'
            elif ambiguous or not matching or r['first_exposure']!=1 or r['attempt_number']!=1:r['skill_exposure']='unknown'
            elif pos_prior:r['skill_exposure']='known_position'
            else:r['skill_exposure']='new'
            r['canonical_fingerprint']=key;r['skill_position_hash']=pos
            r['skill_assessment']=assessment(r,e,validation_cache) if r.get('readiness_snapshot')=='REVIEW_REQUIRED' and r.get('topic_snapshot')=='мат' else None
            if r['skill_assessment']=='mate_one_verified':r['skill_validation_fen']=e['starting_fen']
        watermark['mapping_digest']=hashlib.sha256(json.dumps([nodes,mapping_records],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        result.update(nodes=nodes,coverage=dict(coverage),watermark=watermark)
    rows,_,_=load(db,uid,extension=extra)
    for r in rows:r['exposure']=r['skill_exposure']
    return rows,result
