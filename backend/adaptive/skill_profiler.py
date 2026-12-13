"""Empirical skill profile; reuse 0.6.1 validation and auxiliary statistics."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
import os,json,math
from . import statistics_service as stats
from .statistics_repository import stamp
from .skill_repository import load_skills,MIN
from .skill_taxonomy import VERSION
from .skill_mate_validation import result_consistent
MODEL='0.6.2.1'
DIFFS=('1','2','3','4','5','unknown')

def settings():
    p=Path(os.environ.get('AGENTCHESS_ADAPTIVE_CONFIG',Path(__file__).resolve().parents[2]/'config/adaptive_learning.json'))
    d={'alpha':2,'beta':2,'k':10,'minimum':10,'high_sample':30,'medium':.6,'high':.8,'window_size':20}
    d.update(json.loads(p.read_text()).get('skill_profile',{}))
    if d.get('model_version',MODEL)!=MODEL or d.get('taxonomy_version',VERSION)!=VERSION or any(type(d[k]) not in (int,float) or not math.isfinite(d[k]) or d[k]<=0 for k in ('alpha','beta','k','minimum','high_sample','medium','high')) or not 0<d['medium']<d['high']<=1 or d['high_sample']<d['minimum'] or type(d['window_size']) is not int or not 5<=d['window_size']<=100:raise ValueError('Invalid skill_profile configuration')
    return d

def formula(n,N,S,p):
    if not N:return dict(raw_count=n,weighted_count=N,weighted_successes=S,Afirst=None,mastery_score=None,confidence_score=0,weakness_score=None,mastery_label='unassessed',evidence_status='no_data')
    m=(S+p['alpha'])/(N+p['alpha']+p['beta']); enough=N>=p['minimum'] and n>=p['minimum']
    return dict(raw_count=n,weighted_count=N,weighted_successes=S,Afirst=S/N,mastery_score=m,confidence_score=N/(N+p['k']),weakness_score=1-m if enough else None,mastery_label=('needs_development' if m<p['medium'] else 'medium' if m<p['high'] else 'high') if enough else 'preliminary',evidence_status=('high' if N>=p['high_sample'] else 'basic') if enough else 'preliminary')

def difficulty(r):return str(r['difficulty_snapshot']) if r['difficulty_snapshot'] in (1,2,3,4,5) else 'unknown'

def reason(r):
    q=stats.quality(r)
    if q!='eligible':return q
    if r['status'] not in stats.C:return r['status']
    if stats.assistance(r) is None:return 'assistance_conflict'
    if (r['readiness_snapshot'],r['assessment_type'],r['evaluation_scope']) not in {('READY','verified','first_move'),('READY','author_line','full_line'),('GUIDED','author_line','full_line')}:
        check=r.get('skill_assessment') or 'not_assessable'
        if check!='mate_one_verified':return check
        if not result_consistent(r):return 'mate_result_inconsistent'
    if not r['canonical_fingerprint']:return 'ambiguous_identity'
    if r['exposure']!='new':return r['exposure']
    return None

def aggregate(rows,skill,p,scope,diff,aux_cache=None):
    excluded=Counter(); evidence=[];seen=set()
    for r in sorted(rows,key=lambda x:(x['_skill_start'] if '_skill_start' in x else stamp(x['started_at']) or MIN,x['id'])):
        why=r['_skill_reason'] if '_skill_reason' in r else reason(r);fp=r['canonical_fingerprint']
        if not why and fp in seen:why='duplicate'
        if why:excluded[why]+=1;continue
        seen.add(fp);w=r['skill_weights'][skill];y=r['_skill_success'] if '_skill_success' in r else int(stats.independent(r));evidence.append(dict(attempt_id=r['id'],exercise_id=r['exercise_id'],fingerprint=fp,weight=w,success=y,finished_at=r['finished_at'],mapping_origin=r['mapping_origin'],mapping_labels=r['mapping_labels'],difficulty=difficulty(r),scope=scope))
    N=sum(e['weight'] for e in evidence);S=sum(e['weight']*e['success'] for e in evidence)
    out=formula(len(evidence),N,S,p);evidence.sort(key=lambda e:(stamp(e['finished_at']),e['attempt_id']))
    windows=[];w=p['window_size']
    for i in range(len(evidence)%w,len(evidence),w):
        block=evidence[i:i+w];den=sum(e['weight'] for e in block);num=sum(e['weight']*e['success'] for e in block);windows.append(dict(end=block[-1]['finished_at'],raw_count=w,N=den,S=num,value=num/den))
    valid=[r for r in rows if stats.quality(r)=='eligible']
    key=tuple(r['id'] for r in rows)
    if aux_cache is not None and key in aux_cache:metrics=aux_cache[key].copy()
    else:
        metrics=stats.calculate(rows)['metrics']
        if aux_cache is not None:aux_cache[key]=metrics.copy()
    # Time across different mate lengths/skills is not comparable; keep only homogeneous lengths.
    if len({(r['topic_snapshot'],r['skill_mate_in'],difficulty(r)) for r in valid})>1:metrics['Tmedian']=stats.metric('Tmedian',None,None,'seconds',len(rows),sample=0)
    out.update(recent_success_rate=windows[-1]['value'] if windows else None,trend=100*(windows[-1]['value']-windows[-2]['value']) if len(windows)>=2 and diff not in ('unknown','all') else None,windows=windows,last_practiced_at=max((r['finished_at'] for r in valid),key=stamp,default=None),next_review_at=None,metrics={k:metrics[k] for k in ('I','H','E','Tmedian','repeat_independent','completion_rate','abandoned_rate','interrupted_rate','clean_first','first_move_accuracy')},excluded_reasons=dict(excluded),coverage={'mapping_origin':dict(Counter(r['mapping_origin'] for r in rows)),'quality':dict(Counter(stats.quality(r) for r in rows))},reason_if_null={})
    for k,v in out.copy().items():
        if v is None:out['reason_if_null'][k]='not_scheduled' if k=='next_review_at' else 'non_comparable_difficulty' if k=='trend' and diff in ('unknown','all') else 'insufficient_data'
    return out,evidence

def report(db,uid,f,detail=False):
    p=settings();p['window_size']=f.window_size
    rows,meta=load_skills(db,uid);nodes=meta['nodes'];lookup={n['id']:n for n in nodes}
    if f.skill_id is not None and f.skill_id not in lookup:raise KeyError(f.skill_id)
    # Novelty and canonical history already determined over all history, before dates.
    selected=stats.select(rows,f)
    if len(selected)>50000:raise ValueError('Too many attempts; narrow filters')
    groups=defaultdict(list); diagnostics=[]
    for r in selected:
        r['_quality']=stats.quality(r);r['_assistance']=stats.assistance(r);r['_skill_start']=stamp(r['started_at']) or MIN;r['_skill_reason']=reason(r);r['_skill_success']=int(stats.independent(r))
        if f.activity_type and f.activity_type not in r['activity_types']:continue
        scope=r['evaluation_scope'];d=difficulty(r)
        if f.skill_id and f.skill_id not in r['skill_weights']:continue
        why=r['_skill_reason'] or ('unclassified' if not r['skill_weights'] else None)
        diagnostics.append(dict(attempt_id=r['id'],exercise_id=r['exercise_id'],scope=scope,difficulty=d,reason=why,readiness=r['readiness_snapshot'],assessment_type=r['assessment_type'],validation=r.get('skill_assessment') or ('catalogue_assessed' if (r['readiness_snapshot'],r['assessment_type'],scope) in {('READY','verified','first_move'),('READY','author_line','full_line'),('GUIDED','author_line','full_line')} else None),status=r['status'],exposure=r['exposure']))
        if scope not in stats.SCOPES:continue
        for skill in r['skill_weights']:
            if f.skill_id and skill!=f.skill_id:continue
            groups[skill,scope,d].append(r)
            groups[skill,scope,'all'].append(r)
    result=[];evidence=[];aux_cache={}
    for n in nodes:
        s=n['id']
        if f.skill_id and s!=f.skill_id:continue
        for scope in ([f.scope] if f.scope else stats.SCOPES):
            for d in ([f.difficulty] if f.difficulty else (*DIFFS,'all')):
                a,ev=aggregate(groups[s,scope,d],s,p,scope,d,aux_cache)
                result.append(dict(skill_id=s,parent_id=n['parent_id'],label=n['label_uk'],difficulty=d,scope=scope,catalogue_coverage=n['coverage'],classification_status=n['classification_status'],**a))
                if detail is True and d!='all':evidence.extend(ev)
    filters=f.model_dump(mode='json') if hasattr(f,'model_dump') else json.loads(f.json())
    out=dict(model_version=MODEL,taxonomy_version=VERSION,parameters=p,filters=filters,generated_at=datetime.now(timezone.utc).isoformat(),source_watermark=meta['watermark'],taxonomy=nodes,catalogue_coverage=meta['coverage'],profile=result,excluded_unclassified=sum(not r['skill_weights'] for r in selected),unclassified_reasons=dict(Counter(stats.quality(r) if stats.quality(r)!='eligible' else 'unclassified' for r in selected if not r['skill_weights'] or r['evaluation_scope'] not in stats.SCOPES)),warnings=['Aggregate across difficulty is descriptive only.','Historical mapping is reconstructed; absence of recorded exposure does not prove novelty.','C is an evidence-volume indicator, not statistical confidence.'])
    out['diagnostics']={'total':len(diagnostics),'included':sum(x['reason'] is None for x in diagnostics),'excluded':sum(x['reason'] is not None for x in diagnostics),'reasons':dict(Counter(x['reason'] for x in diagnostics if x['reason'] is not None))}
    if detail:out['diagnostic_items']=list(reversed(diagnostics))
    if detail is True:out['evidence']=sorted(evidence,key=lambda e:(e['finished_at'],e['attempt_id']),reverse=True)
    return out
