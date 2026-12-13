"""Learning statistics formulas, independent of transport and database writes."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from statistics import median
from zoneinfo import ZoneInfo
from pathlib import Path
import os, json, math
from .statistics_repository import stamp, load

C={'solved_clean','solved_with_errors','solved_assisted','solution_revealed'}
SUCCESS=C-{'solution_revealed'}
INDEPENDENT={'solved_clean','solved_with_errors'}
TERMINAL=C|{'abandoned','interrupted'}
SCOPES=('first_move','full_line')
VERSION='0.6.1'


def settings():
    path=Path(os.environ.get('AGENTCHESS_ADAPTIVE_CONFIG',Path(__file__).resolve().parents[2]/'config/adaptive_learning.json'))
    raw=json.loads(path.read_text()).get('learning_statistics',{})
    w=raw.get('window_size',20); a=raw.get('alpha',2); b=raw.get('beta',2)
    if type(w) is not int or not 5<=w<=100 or any(type(x) not in (int,float) or not math.isfinite(x) or x<=0 for x in (a,b)) or raw.get('version',VERSION)!=VERSION:
        raise ValueError('Invalid learning_statistics configuration')
    return w,a,b


def metric(key,n,d,unit='ratio',excluded=0,value=None,sample=None):
    if value is None and d: value=n/d
    return dict(key=key,value=value,unit=unit,numerator=n,denominator=d,sample_size=sample if sample is not None else d,excluded_count=excluded,reason_if_null='insufficient_data' if value is None else None)


def quality(r):
    if '_quality' in r: return r['_quality']
    if r['status']=='started': return 'started'
    if r['data_origin']!='native': return 'legacy'
    if r['evaluation_scope'] not in SCOPES or r['status']=='study_completed': return 'study'
    if r['status'] not in TERMINAL: return 'unknown_status'
    if r['telemetry_version']!=2 or r['telemetry_complete']!=1: return 'incomplete'
    if not stamp(r['finished_at']): return 'missing_finish'
    es=r['events']; counts=Counter(e['event_type'] for e in es if e['meta'].get('phase')!='post_completion')
    if any(e.get('invalid_meta') for e in es) or [e['sequence_number'] for e in es]!=list(range(1,len(es)+1)): return 'inconsistent_events'
    expected={'move_played':'user_moves_count','incorrect_move':'mistakes_count','hint_requested':'hints_count','illegal_move':'illegal_moves_count'}
    terminal='task_solved' if r['status'] in SUCCESS else {'solution_revealed':'solution_opened','abandoned':'task_abandoned','interrupted':'task_interrupted'}[r['status']]
    if counts['task_started']!=1 or not (counts[terminal]==1 or (r['status']=='solution_revealed' and counts['stockfish_solve']==1)) or any(counts[k]!=r[v] for k,v in expected.items()): return 'inconsistent_events'
    return 'eligible'


def assistance(r):
    if '_assistance' in r: return r['_assistance']
    counts=Counter(e['event_type'] for e in r['events'] if e['meta'].get('phase')!='post_completion')
    flags=(counts['hint_requested']>0,counts['solution_opened']+counts['stockfish_solve']>0,counts['stockfish_solve']+counts['stockfish_play_from']>0)
    if r['hints_count'] is None or r['solution_viewed'] not in (0,1) or r['stockfish_used'] not in (0,1): return None
    if flags!=(r['hints_count']>0,bool(r['solution_viewed']),bool(r['stockfish_used'])): return None
    if r['status']=='solved_clean' and r['mistakes_count']!=0:return None
    if r['status']=='solved_with_errors' and not r['mistakes_count']:return None
    if r['status'] in C and (r['independent_success']!=int(r['status'] in INDEPENDENT) or (r['status'] in INDEPENDENT)==any(flags)): return None
    return flags


def independent(r): return r['status'] in INDEPENDENT and assistance(r)==(False,False,False)

def comparable(r): return (r['topic_snapshot'],r['difficulty_snapshot'],r['evaluation_scope'])

def valid_time(r):
    t=r['active_seconds']; d=r['duration_seconds']
    credits=[e['meta'].get('credited_seconds',0) for e in r['events'] if e['event_type'] in ('activity_heartbeat','activity_interval') and e['meta'].get('phase')!='post_completion']
    return (isinstance(t,(int,float)) and isinstance(d,(int,float)) and math.isfinite(t) and math.isfinite(d) and 0<=t<=d+.01
            and all(isinstance(x,(int,float)) and math.isfinite(x) and x>=0 for x in credits) and abs(sum(credits)-t)<.01)


def valid_first_move(r):
    first=next((e.get('is_correct') for e in r['events'] if e['event_type']=='move_played' and e['meta'].get('phase')!='post_completion'),None)
    return first in (0,1) and first==r['first_move_correct']


def calculate(rows,alpha=2,beta=2):
    coverage=Counter(quality(r) for r in rows)
    q=[r for r in rows if quality(r)=='eligible']; c=[r for r in q if r['status'] in C]
    known=[r for r in c if assistance(r) is not None]; new=[r for r in known if r['exposure']=='new']; s=sum(map(independent,new)); n=len(new)
    moves=[r for r in q if isinstance(r['user_moves_count'],int) and isinstance(r['mistakes_count'],int) and 0<=r['mistakes_count']<=r['user_moves_count']]
    times=[r for r in known if independent(r) and valid_time(r) and r['active_seconds']>0]
    timed=[r for r in q if valid_time(r)]; total_time=sum(r['active_seconds'] for r in timed)
    # Exclude unknown time from both sides, and unknown independence from numerator.
    productive={r['task_fingerprint'] for r in timed if r['exposure']=='new' and independent(r)}
    m={}
    def add(k,num,den,ex=0,unit='ratio'): m[k]=metric(k,num,den,unit,ex)
    add('A',sum(r['status'] in SUCCESS for r in c),len(c),len(rows)-len(c))
    add('Afirst',s,n,len(rows)-n)
    m['As']=metric('As',s+alpha,n+alpha+beta,excluded=len(rows)-n,sample=n) if n else metric('As',None,None,excluded=len(rows),sample=0)
    add('I',sum(map(independent,known)),len(known),len(rows)-len(known)); add('H',sum(any(assistance(r)) for r in known),len(known),len(rows)-len(known))
    for i,k in enumerate(('hint_rate','solution_rate','stockfish_rate')): add(k,sum(assistance(r)[i] for r in known),len(known),len(rows)-len(known))
    add('E',sum(r['mistakes_count'] for r in moves),sum(r['user_moves_count'] for r in moves),len(rows)-len(moves)); m['E']['sample_size']=len(moves)
    m['Tmedian']=metric('Tmedian',None,None,'seconds',len(rows)-len(times),median([r['active_seconds'] for r in times]) if times else None,len(times))
    add('Etraining',len(productive),total_time/3600,len(rows)-len(timed),'tasks/hour'); m['Etraining']['sample_size']=len(timed)
    add('clean_first',sum(r['status']=='solved_clean' for r in new),n,len(rows)-n)
    first=[r for r in q if valid_first_move(r)]; add('first_move_accuracy',sum(r['first_move_correct'] for r in first),len(first),len(rows)-len(first))
    add('completion_rate',len(c),len(q),len(rows)-len(q)); add('abandoned_rate',sum(r['status']=='abandoned' for r in q),len(q),len(rows)-len(q)); add('interrupted_rate',sum(r['status']=='interrupted' for r in q),len(q),len(rows)-len(q))
    repeat=[r for r in known if r['exposure']=='repeat']; add('repeat_independent',sum(map(independent,repeat)),len(repeat),len(rows)-len(repeat))
    current=maximum=0
    for r in sorted(known,key=order):
        current=current+1 if independent(r) else 0; maximum=max(maximum,current)
    return {'metrics':m,'coverage':dict(coverage),'counts':{'attempts':len(rows),'unique_tasks':len({r['task_fingerprint'] for r in rows if r['task_fingerprint']}),'new':sum(r['exposure']=='new' for r in rows),'repeat':sum(r['exposure']=='repeat' for r in rows),'unknown_exposure':sum(r['exposure']=='unknown' for r in rows),'active_seconds':total_time,'illegal_moves':sum(r['illegal_moves_count'] or 0 for r in q),'current_streak':current,'max_streak':maximum,'last_attempt_at':max((r['started_at'] for r in rows if stamp(r['started_at'])),key=stamp,default=None),'assistance_conflicts':len(c)-len(known)},'small_sample':n<10}


def order(r): return (stamp(r['finished_at']),r['id'])


def select(rows,f):
    out=[]
    for r in rows:
        d=stamp(r['finished_at'])
        if f.date_from and (d is None or d<f.date_from): continue
        if f.date_to and (d is None or d>=f.date_to): continue
        if f.topic is not None and (r['topic_snapshot'] or 'unknown')!=f.topic: continue
        if f.difficulty is not None and str(r['difficulty_snapshot'] if r['difficulty_snapshot'] in (1,2,3,4,5) else 'unknown')!=f.difficulty: continue
        if f.scope and r['evaluation_scope']!=f.scope: continue
        if f.exposure!='all' and r['exposure']!=f.exposure: continue
        out.append(r)
    return out


def trends(rows,w,tz):
    groups=defaultdict(list); days=defaultdict(lambda: {'attempts':0,'active_seconds':0}); weeks=defaultdict(lambda: {'attempts':0,'active_seconds':0})
    zone=ZoneInfo(tz)
    for r in rows:
        if quality(r)!='eligible': continue
        d=stamp(r['finished_at']).astimezone(zone); day=d.date().isoformat(); iso=d.isocalendar(); week=f'{iso.year}-W{iso.week:02d}'
        for item in (days[day],weeks[week]):
            item['attempts']+=1; item['active_seconds']+=r['active_seconds'] if valid_time(r) else 0
        if r['status'] in C and r['exposure']=='new' and assistance(r) is not None and r['topic_snapshot'] and r['difficulty_snapshot'] in (1,2,3,4,5): groups[comparable(r)].append(r)
    series=[]
    for key,rs in sorted(groups.items()):
        rs.sort(key=order); windows=[]
        # Anchor at most recent finish; omit incomplete oldest window.
        for i in range(len(rs)%w,len(rs),w):
            block=rs[i:i+w]; s=sum(map(independent,block)); windows.append({'end':block[-1]['finished_at'],'S':s,'N':w,'value':s/w})
        delta=windows[-1]['value']-windows[-2]['value'] if len(windows)>=2 else None
        series.append({'topic':key[0],'difficulty':key[1],'scope':key[2],'windows':windows,'delta':metric('delta_A',None,None,'percentage_points',value=delta*100 if delta is not None else None,sample=len(rs))})
    return {'series':series,'daily':[{'date':k,**v} for k,v in sorted(days.items())],'weekly':[{'week':k,**v} for k,v in sorted(weeks.items())]}


def report(db,uid,f,group='topic+difficulty'):
    _,alpha,beta=settings(); rows,topics,watermark=load(db,uid)
    if f.topic not in (None,'unknown') and f.topic not in topics: raise ValueError('Unknown topic')
    rows=select(rows,f)
    if len(rows)>50000: raise ValueError('Too many attempts in result; narrow filters')
    for r in rows:
        r['_quality']=quality(r); r['_assistance']=assistance(r)
    groups=defaultdict(list); lengths=defaultdict(list)
    for r in rows:
        scope=r['evaluation_scope'] if r['evaluation_scope'] in SCOPES else 'unknown'; topic=r['topic_snapshot'] or 'unknown'; diff=r['difficulty_snapshot'] if r['difficulty_snapshot'] in (1,2,3,4,5) else 'unknown'
        # Always split scope, even when grouping by topic/difficulty.
        key=(scope,topic if 'topic' in group else None,diff if 'difficulty' in group else None); groups[key].append(r)
        lengths[(scope,topic,diff,r['mate_in'] or 'unknown')].append(r)
    if len(groups)>1000 or len(lengths)>2000: raise ValueError('Too many groups; narrow filters')
    serialize=f.model_dump(mode='json') if hasattr(f,'model_dump') else json.loads(f.json())
    return {'metric_version':VERSION,'parameters':{'alpha':alpha,'beta':beta,'window_size':f.window_size},'filters':serialize,'generated_at':datetime.now(timezone.utc).isoformat(),'source_watermark':watermark,'topics':sorted(topics),'summary':calculate(rows,alpha,beta),'by_scope':{s:calculate([r for r in rows if r['evaluation_scope']==s],alpha,beta) for s in SCOPES},'breakdown':[{'scope':k[0],'topic':k[1],'difficulty':k[2],**calculate(v,alpha,beta)} for k,v in sorted(groups.items(),key=lambda kv:str(kv[0]))],'time_breakdown':[{'scope':k[0],'topic':k[1],'difficulty':k[2],'mate_in':k[3],'Tmedian':calculate(v,alpha,beta)['metrics']['Tmedian']} for k,v in sorted(lengths.items(),key=lambda kv:str(kv[0]))],'trend':trends(rows,f.window_size,f.timezone),'matched_attempt_ids':[r['id'] for r in rows],'warnings':['Active time is summed across attempts; parallel sessions may overlap.','Novelty is relative to recorded history; current fingerprint and mate length are catalogue values.','Mixed-scope totals are descriptive only; compare within scope.']}
