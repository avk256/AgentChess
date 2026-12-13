"""Explicitly invoked pytest scenario: populate a persistent test_profile account.
Not collected by the regular test suite. No synthetic catalogue labels or attempts.
"""
import json
import os
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import expect
from .scenario_common import ev, play, attempts, ProfilePage, BASE
from .helpers.reporting import Check
from .helpers.task_selector import Catalogue
from .helpers.isolation import verify_copy
from .helpers.profile_api import get
from ..pages.trainer import Trainer, rows


def make_plan(c, engine_available=True):
    """Choose disjoint real positions; every cohort is homogeneous."""
    plan=[]; seen_fp=set(); seen_pos=set()
    def add(skill, candidates, count, successes):
        groups=defaultdict(list)
        for x in candidates:
            if x['task_fingerprint'] not in seen_fp and x['position_hash'] not in seen_pos:
                groups[x['scope'],x['difficulty']].append(x)
        if not groups:return
        key,items=max(groups.items(), key=lambda kv:(len(c.unique(kv[1])),str(kv[0])))
        items=c.unique(items)[:count]
        if not items:return
        actions=['clean' if i<round(len(items)*successes) else 'hint' for i in range(len(items))]
        if skill=='mate_1' and key==('first_move',1) and len(items)==40:
            actions=['clean' if i<12 or 20<=i<35 else 'hint' for i in range(40)]
            # Keep 12/20 and 15/20 independent successes, but diversify telemetry.
            actions[3]='wrong';actions[25]='wrong'
            actions[13]='reveal';actions[37]='engine' if engine_available else 'reveal'
        plan.append((skill,key,items,actions))
        seen_fp.update(x['task_fingerprint'] for x in items);seen_pos.update(x['position_hash'] for x in items)
    add('mate_1',c.cohort(40),40,.675)
    add('mate_1',c.pool(scope='full_line',difficulty=None),10,.8)
    for kind in (2,3):
        add(f'mate_{kind}',c.pool(mate=kind,difficulty=None,scope=None),10,.6 if kind==2 else .4)
    for topic,skill,rate in [('подвійний удар','fork',.8),('зв’язка','pin',.4),('відкритий напад','discovered',.6),('ендшпіль','endgame',.7)]:
        add(skill,c.pool(topic=topic,mate=None,difficulty=None,scope=None),10,rate)
    assert len(plan)>=4 and len(plan[0][2])==40, 'Insufficient real catalogue for a varied demo'
    return plan


def test_DEMO_test_profile(page, request, sp_report_dir):
    # Opt-in only. Regular QA fixture deliberately not used: it creates a new random user.
    assert os.environ.get('QA_SP_DEMO')=='1', 'Set QA_SP_DEMO=1 for the explicit demo run'
    db=Path(os.environ['QA_DB']).resolve(strict=True)
    url=os.environ.get('QA_URL','http://127.0.0.1:8000').rstrip('/')
    u=urlsplit(url)
    assert u.scheme=='http' and u.hostname in ('127.0.0.1','localhost','::1') and not u.username and not u.password and not u.path and not u.query and not u.fragment
    assert not request.config.getoption('headed',default=False), 'Run demo headless (omit --headed)'
    assert db.name=='agentchess.sqlite3'
    assert Path(os.environ['AGENTCHESS_DATA']).resolve()==db.parent
    if os.environ.get('QA_SP_DEMO_LOCAL_DB')!='1':verify_copy(db)
    # Explicit local DB opt-in permits the requested persistent demo account on the
    # actual local system. It never calls clone_task or resets a user.
    assert os.environ.get('QA_SP_DEMO_PASSWORD'), 'Set QA_SP_DEMO_PASSWORD'
    health=page.request.get(url+'/api/health');assert health.ok
    h=health.json();assert h['version']=='0.6.2.1' and h['python_chess'],h
    c=Catalogue(db);plan=make_plan(c, bool(h.get('stockfish')))
    existing=rows(db,'SELECT id FROM users WHERE username=?',('test_profile',))
    if existing:
        assert rows(db,'SELECT role FROM users WHERE id=?',(existing[0]['id'],))[0]['role']=='student', 'Refusing a non-student account'
        assert not rows(db,'SELECT id FROM task_attempts WHERE user_id=?',(existing[0]['id'],)), 'Demo account already has statistics; refusing to overwrite or rerun'
        assert not rows(db,'SELECT task_fingerprint FROM user_task_exposures WHERE user_id=?',(existing[0]['id'],)), 'Demo account already knows tasks; use an empty account'
    t=Trainer(page,url,db);t.username='test_profile';t.password=os.environ['QA_SP_DEMO_PASSWORD'];t.open()
    t.auth('login' if existing else 'register')
    # Compare the server-issued login token with the local database without reporting it.
    token=rows(db,'SELECT token,role FROM users WHERE id=?',(t.uid,))[0]
    if token['token'] != page.evaluate("localStorage.getItem('agentchess_token')") or token['role']!='student':
        raise RuntimeError('Server and QA_DB do not match, or demo account is not a student')
    t.tracking(True)
    d=t.api(BASE+'/profile?skill_id=mate_1&difficulty=1&scope=first_move')
    assert d['source_watermark']['attempt_count']==0 and not attempts(t)
    assert {k:d['parameters'][k] for k in ('alpha','beta','k','minimum','high_sample','medium','high')}==dict(alpha=2,beta=2,k=10,minimum=10,high_sample=30,medium=.6,high=.8)
    q=Check(t,request,sp_report_dir)
    output=[]
    # Write planned tasks before playing; no password or token is written to reports.
    (sp_report_dir/'demo_plan.json').write_text(json.dumps([{'skill':s,'scope':k[0],'difficulty':k[1],'tasks':[{'id':x['id'],'action':a} for x,a in zip(xs,actions)]} for s,k,xs,actions in plan],ensure_ascii=False,indent=2),encoding='utf-8')
    for skill,(scope,diff),xs,actions in plan:
        evidence=[]
        for i,(x,action) in enumerate(zip(xs,actions),1):
            play(t,x,action,first=1);evidence.append(ev(x,int(action in ('clean','wrong'))))
            if i in (1,10,20,30,len(xs)):
                r=q.check(evidence,skill=skill,scope=scope,difficulty=diff,step=f'{skill}/{scope}/{diff}: {i}')
        # Repeated independent solve after an assisted task, if present.
        if 'hint' in actions:
            play(t,xs[actions.index('hint')],'clean',first=0)
            r=q.check(evidence,skill=skill,scope=scope,difficulty=diff,step='repeat, unchanged')
        output.append({k:r[k] for k in ('skill_id','scope','difficulty','raw_count','weighted_count','weighted_successes','mastery_score','confidence_score','weakness_score','trend')})
    # Exercise abandonment, repeats and free mode without adding new profile evidence.
    _,(scope,diff),xs,actions=plan[0]
    e=[ev(x,int(action in ('clean','wrong'))) for x,action in zip(xs,actions)]
    t.start(xs[0]);abandoned_id=t.aid;t.move(xs[0]['wrong'][0],False)
    play(t,xs[1],'clean',first=0)
    t.attempt(aid=abandoned_id,status='abandoned')
    q.check(e,scope=scope,difficulty=diff,step='abandon repeat, profile unchanged')
    old=attempts(t);t.tracking(False)
    # Use a real original task; free training may leave temporary data only.
    assert t.start(xs[2])['attempt_id'] is None;t.solve();t.tracking(True)
    assert attempts(t)==old
    q.check(e,scope=scope,difficulty=diff,step='free training, profile unchanged')
    # Do not reset the account. Verify persistence by real logout/login.
    before=attempts(t)
    t.drawer();t.response('/api/auth/logout$',lambda:t.btn('Вийти').click(),'POST',reloads=True);t.auth('login')
    assert attempts(t)==before
    for r in output:
        current=get(t,r['skill_id'],r['scope'],r['difficulty'])
        assert all(current[k]==v for k,v in r.items())
    p=ProfilePage(t).open(None,'','');t.loc('spOnlyRated').check()
    expect(t.loc('spBody')).to_contain_text('Мат в один хід')
    page.screenshot(path=str(sp_report_dir/'demo_profile.png'),full_page=True)
    t.loc('spOnlyRated').uncheck();p.open('mate_1','first_move',1)
    p.detail().screenshot(path=str(sp_report_dir/'demo_mate_1_detail.png'));p.close()
    (sp_report_dir/'demo_summary.json').write_text(json.dumps({'username':t.username,'attempt_count':len(before),'groups':output,'synthetic_learning':True},ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'Demo account {t.username}: {len(before)} attempts; report {sp_report_dir}')
