import json,html,re,uuid
from datetime import datetime,timezone
from .profile_api import get,equal,query,BASE
from .database_inspector import attempts as db_attempts
from .reference_model import profile,auxiliary
from .profile_page import ProfilePage

class Check:
    def __init__(self,t,request,folder):self.t=t;self.test=request.node.nodeid;self.folder=folder
    def write(self,record):
        self.folder.mkdir(parents=True,exist_ok=True)
        with (self.folder/'comparisons.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'test':self.test,'user':self.t.username,'time':datetime.now(timezone.utc).isoformat(),**record},ensure_ascii=False)+'\n')
    def capture_failure(self):
        try:
            path=self.folder/('failure_'+uuid.uuid4().hex[:10]+'.png')
            self.t.p.screenshot(path=str(path),full_page=True)
            return path.name
        except Exception:
            return None
    def check(self,evidence,*,skill='mate_1',scope='first_move',difficulty=1,window=20,step='',attempts=None,ui=True,**extra):
        exp=profile(evidence,window);records=[]
        context=dict(step=step,skill=skill,scope=scope,difficulty=difficulty,db_attempts=[{k:a[k] for k in ('id','exercise_id','status','first_exposure','independent_success','hints_count','mistakes_count','telemetry_complete','evaluation_scope','active_seconds')} for a in db_attempts(self.t)])
        try:
            act=get(self.t,skill,scope,difficulty,window_size=window,**extra)
            details=self.t.api(BASE+'/profile/'+skill+'/evidence?'+query(skill,scope,difficulty,window_size=window,limit=100,**extra))
        except Exception as e:
            self.write(dict(**context,records=records,error=str(e)));raise
        planned={}
        for e in evidence:planned.setdefault(e.identity,[e.weight,e.success])
        actual={e['fingerprint']:[e['weight'],e['success']] for e in details['items']}
        records.append(dict(metric='evidence_identity_weight_success',expected=planned,api=actual,ui=None,ui_checked=False,ok=actual==planned and details['total']==len(planned)==len(details['items'])))
        records.append(dict(metric='evidence_total',expected=len(planned),api=details['total'],ui=None,ui_checked=False,ok=details['total']==len(planned)))
        for k,v in exp.items():
            val=[x['value'] for x in act[k]] if k=='windows' else act[k]
            ok=(len(v)==len(val) and all(equal(a,b) for a,b in zip(val,v))) if k=='windows' else equal(val,v)
            records.append(dict(metric=k,expected=v,api=val,ui=None,ui_checked=False,ok=ok))
        if attempts is not None:
            for k,v in auxiliary(attempts).items():records.append(dict(metric=k,expected=v,api=act['metrics'][k]['value'],ui=None,ui_checked=False,ok=equal(act['metrics'][k]['value'],v)))
        if ui:
            p=ProfilePage(self.t)
            try:
                p.open(skill,scope,difficulty,window=window)
                cell=p.cell();detail=p.detail();txt=detail.inner_text();celltext=cell.inner_text()
                r=records[1];m=re.search(r'Докази \((\d+)\)',txt);r['ui']=int(m.group(1)) if m else None;r['ui_checked']=True;r['ok']=r['ok'] and r['ui']==len(planned)
                r=next(x for x in records if x['metric']=='mastery_label');label={'unassessed':'Не оцінено','preliminary':'Попередня','needs_development':'Потребує розвитку','medium':'Середня','high':'Висока'}[r['expected']];r['ui']=celltext;r['ui_checked']=True;r['ok']=r['ok'] and (label in celltext or (r['expected']=='unassessed' and 'Не класифіковано' in celltext))
                r=next(x for x in records if x['metric']=='windows');vals=detail.locator('progress').evaluate_all('(els)=>els.map(e=>e.value)');r['ui']=vals;r['ui_checked']=True;r['ok']=r['ok'] and len(vals)==len(r['expected']) and all(equal(a,b) for a,b in zip(vals,r['expected']))
                for k,pattern in [('recent_success_rate',r'Останнє повне вікно: (—|[0-9.]+%)'),('trend',r'динаміка: (Недостатньо даних|[-+0-9.]+ в.п.)')]:
                    r=next(x for x in records if x['metric']==k);m=re.search(pattern,txt);v=r['expected'];actual=m.group(1) if m else None;r['ui']=actual;r['ui_checked']=True
                    if v is None:ok=actual==('—' if k=='recent_success_rate' else 'Недостатньо даних')
                    else:ok=actual is not None and actual not in ('—','Недостатньо даних') and abs(float(actual.split()[0].rstrip('%'))-v*(100 if k=='recent_success_rate' else 1))<=.05000001
                    r['ok']=r['ok'] and ok
                for k,label in [('raw_count','Унікальні задачі: '),('weighted_count','зважені: '),('weighted_successes','успіхи: '),('Afirst','Самостійна успішність (Afirst) '),('mastery_score','Рівень засвоєння (M) '),('confidence_score','Достатність даних (C) '),('weakness_score','Слабкість (W) ')]:
                    r=next(x for x in records if x['metric']==k);v=r['expected']
                    # Read rendered strings, not JS internal model. Numeric parsing handles rounding.
                    m=re.search(re.escape(label)+r'(—|[-+]?\d+(?:\.\d+)?%?)',txt)
                    actual=m.group(1) if m else None;r['ui']=actual;r['ui_checked']=True
                    pct=k not in ('raw_count','weighted_count','weighted_successes')
                    ok=actual=='—' if v is None else actual is not None and actual!='—' and abs(float(actual.rstrip('%'))-(v*100 if pct else v)) <= (.05000001 if pct else 1e-9)
                    if k=='mastery_score':ok=ok and actual in celltext
                    r['ok']=r['ok'] and ok
                if attempts is not None:
                    for k,name in [('I','Самостійність'),('H','Допомога'),('E','Помилки на 100 ходів'),('Tmedian','Медіанний активний час')]:
                        r=next(x for x in records if x['metric']==k);row=detail.locator('tr').filter(has=self.t.p.get_by_text(name,exact=True));actual=row.locator('td').nth(1).inner_text();r['ui']=actual;r['ui_checked']=True;v=r['expected'];ok=actual=='Недостатньо даних' if v is None else abs(float(actual.split()[0].rstrip('%'))-v*(1 if k=='Tmedian' else 100))<=.05000001;r['ok']=r['ok'] and ok
            except Exception as e:
                self.write(dict(**context,records=records,error=str(e),screenshot=self.capture_failure()));raise
            else:
                if any(not r['ok'] for r in records):context['screenshot']=self.capture_failure()
                else:p.close()
        self.write(dict(**context,records=records))
        failures=[r for r in records if not r['ok']];assert not failures,failures
        return act


def render(folder):
    f=folder/'comparisons.jsonl'
    if not f.exists():return
    lines=[json.loads(l) for l in f.read_text(encoding='utf-8').splitlines() if l.strip()]
    def esc(x):return html.escape(str(x))
    out=['<!doctype html><html lang="uk"><meta charset="utf-8"><title>Skill profile E2E</title><style>body{font:15px system-ui;margin:30px}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:6px;text-align:left;overflow-wrap:anywhere;max-width:380px}.fail{background:#ffe2e2}.pass{background:#e7f5e9}</style><h1>Порівняння математичних показників</h1><p>Окремий звіт; відсутні перевірки не означають PASS. Загальний статус див. pytest.</p>']
    for x in lines:
        out.append('<h3>'+esc(x['test']+' / '+x['user']+' / '+x['step'])+'</h3>')
        if x.get('error'):out.append('<p>'+esc(x['error'])+'</p>')
        if x.get('screenshot'):out.append('<p><a href="'+esc(x['screenshot'])+'">Знімок інтерфейсу під час розбіжності</a></p>')
        if x.get('db_attempts'):out.append('<details><summary>Записи SQLite</summary><pre>'+esc(json.dumps(x['db_attempts'],ensure_ascii=False,indent=2))+'</pre></details>')
        out.append('<table><tr><th>Показник</th><th>Еталон</th><th>API</th><th>Інтерфейс</th><th>Результат</th></tr>')
        for r in x['records']:out.append('<tr class="'+('pass' if r['ok'] else 'fail')+'">'+''.join('<td>'+esc('Не перевірялося' if k=='ui' and not r.get('ui_checked') else r[k] if r[k] is not None else '—')+'</td>' for k in ('metric','expected','api','ui'))+'<td>'+('PASS' if r['ok'] else 'FAIL')+'</td></tr>')
        out.append('</table>')
    (folder/'comparisons.html').write_text('\n'.join(out),encoding='utf-8')
