"""SP_12: actual HTML/JS/CSS, Chromium, real read-only skill router, mocked training."""
import json,re,shutil,sqlite3
from pathlib import Path
import pytest
from test_skill_profile062 import db,add
from adaptive.skill_api import create_router
from fastapi import FastAPI,HTTPException
from fastapi.testclient import TestClient
ROOT=Path(__file__).resolve().parents[1]

def test_SP12_dashboard(db):
    pw=pytest.importorskip('playwright.sync_api');binary=shutil.which('chromium') or shutil.which('chromium-browser')
    if not binary:pytest.skip('Local Chromium required for offline test')
    with sqlite3.connect(db) as c:add(c,1);add(c,2,scope='full_line')
    def owner(auth):
        if auth!='Bearer local-test':raise HTTPException(401)
        return {'id':1}
    app=FastAPI();app.include_router(create_router(db,owner));client=TestClient(app)
    with sqlite3.connect(db) as c:
        c.row_factory=sqlite3.Row;rows=[dict(r) for r in c.execute('SELECT * FROM task_attempts')]
    errors=[]
    with pw.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=binary,args=['--no-sandbox']);ctx=browser.new_context(timezone_id='Europe/Kyiv',viewport={'width':1440,'height':900},accept_downloads=True)
        page=ctx.new_page();page.set_default_timeout(10000);page.on('pageerror',lambda e:errors.append(str(e)))
        headers={'Authorization':'Bearer local-test'}
        base='/api/adaptive/skills/'
        profiles={}
        evidence={}
        for scope in ('','first_move','full_line'):
            for skill in ('','pin','fork'):
                for diff in ('','2'):
                    q='?'+('&'.join(x for x in (f'scope={scope}' if scope else '', f'skill_id={skill}' if skill else '',f'difficulty={diff}' if diff else '') if x))
                    profiles['|'.join((scope,skill,diff))]=client.get(base+'profile'+q,headers=headers).json()
            if scope:evidence[scope]=client.get(base+'profile/pin/evidence?scope='+scope+'&difficulty=2',headers=headers).json()
        data={'profiles':profiles,'evidence':evidence,'rows':rows,'csv':client.get(base+'export?format=csv&skill_id=pin',headers=headers).text,'diagnostics':client.get(base+'diagnostics?scope=first_move&skill_id=pin&difficulty=2',headers=headers).json()}
        mock=r'''<script>
        const fixture062=FIXTURE;const storage062=new Map([['agentchess_token','local-test']]);
        Object.defineProperty(window,'localStorage',{value:{getItem:k=>storage062.get(k)||null,setItem:(k,v)=>storage062.set(k,v),removeItem:k=>storage062.delete(k)}});
        const downloads062=[];URL.createObjectURL=b=>{downloads062.push(b);return 'blob:mock'};URL.revokeObjectURL=()=>{};HTMLAnchorElement.prototype.click=function(){};
        window.fetch=async(url,options={})=>{const [path,query]=url.split('?'),q=new URLSearchParams(query);let d={};
        if(path==='/api/adaptive/skills/profile')d=fixture062.profiles[[q.get('scope')||'',q.get('skill_id')||'',q.get('difficulty')||''].join('|')];
        else if(path==='/api/adaptive/skills/diagnostics')d=fixture062.diagnostics;
        else if(path.endsWith('/evidence'))d=fixture062.evidence[q.get('scope')];
        else if(path==='/api/adaptive/skills/export')return new Response(fixture062.csv,{headers:{'Content-Type':'text/csv'}});
        else if(path==='/api/settings/training')d={statistics_enabled:true};else if(path==='/api/users/me')d={username:'tester'};
        else if(path==='/api/exercises/topic-sources')d={topics:[{topic:'мат',count:1}]};else if(path==='/api/exercises/count')d={total:1,source_based:1};
        else if(path==='/api/exercises/mate-lengths')d={lengths:[]};else if(path==='/api/exercises/catalog/sources')d={sources:[]};
        else if(path==='/api/progress')d={attempts:[],exercise_sessions:[],games:[]};else if(path==='/api/position/status')d={is_checkmate:false,king_square:null};
        else if(path==='/api/adaptive/attempts')d=fixture062.rows;
        else if(/^\/api\/adaptive\/attempts\/\d+$/.test(path))d=fixture062.rows.find(r=>r.id===Number(path.split('/').pop()));
        else if(path.endsWith('/events'))d=[];else if(path.endsWith('/exposures'))d={fingerprint:{},exposures:[]};
        return new Response(JSON.stringify(d),{headers:{'Content-Type':'application/json'}})};
        </script>'''.replace('FIXTURE',json.dumps(data,ensure_ascii=False))
        html=(ROOT/'frontend/index.html').read_text()
        html=re.sub(r'<link rel="stylesheet" href="/static/([^?]+)\?[^" ]+">',lambda m:'<style>'+(ROOT/'frontend'/m[1]).read_text()+'</style>',html)
        html=re.sub(r'<script src="/static/([^?]+)\?[^" ]+"></script>',lambda m:'<script>'+(ROOT/'frontend'/m[1]).read_text()+'</script>',html)
        html=html.replace('<script>',mock+'<script>',1)
        try:
            page.set_content(html);pw.expect(page.locator('#authStatus')).to_contain_text('tester')
            page.get_by_text('Мій прогрес',exact=True).click();page.locator('#sp062Open').click()
            pw.expect(page.locator('#spBody')).to_contain_text('Теплова карта')
            pw.expect(page.locator('#spBody')).to_contain_text('Не класифіковано')
            pw.expect(page.locator('#spBody .sp-scope-section')).to_have_count(2)
            pw.expect(page.locator('#spBody')).to_contain_text('Спроб у вибраному зрізі: 2')
            page.locator('#spScope').select_option('first_move');page.locator('#spSkill').select_option('pin');page.locator('#spDiff').select_option('2');page.locator('#sp062Filters button').click()
            pw.expect(page.locator('#spBody .sp-cell')).to_have_count(1)
            pw.expect(page.locator('#spBody .sp-cell')).to_contain_text('60.0%')
            page.locator('#spBody').get_by_role('button',name='Переглянути спроби').click()
            pw.expect(page.locator('#spBody')).to_contain_text('Спроба 1 · задача 1')
            page.locator('#spBody .sp-cell').click();pw.expect(page.locator('#spDetail')).to_contain_text('Докази (1)')
            pw.expect(page.locator('#spDetail')).to_contain_text('Спроба 1')
            page.locator('#spScope').select_option('full_line');page.locator('#sp062Filters button').click();pw.expect(page.locator('#spError')).to_have_text('')
            page.locator('#spBody .sp-cell').click();pw.expect(page.locator('#spDetail')).to_contain_text('Спроба 2')
            page.locator('#sp062Dialog').get_by_role('button',name='CSV',exact=True).click();page.wait_for_function('downloads062.length===1')
            assert 'model_version' in page.evaluate('downloads062[0].text()')
            page.set_viewport_size({'width':390,'height':844});assert page.locator('#sp062Dialog').bounding_box()['width']<=390
            page.evaluate("document.documentElement.dataset.uiTheme='dark'")
            page.locator('#spDetail').get_by_role('button',name=re.compile('Спроба 2')).click()
            pw.expect(page.locator('#learningHistory')).to_be_visible();pw.expect(page.locator('#lsDetailTitle')).to_have_text('Спроба #2')
            page.locator('#learningHistory').get_by_role('button',name='Закрити ✕').click()
            page.set_viewport_size({'width':1440,'height':900});page.evaluate('toggleDrawer(false)');page.locator('#sp062Open').click()
            page.locator('#spSkill').select_option('fork');page.locator('#sp062Filters button').click()
            pw.expect(page.locator('#spBody')).to_contain_text('Поки немає достатніх даних')
            page.locator('#spOnlyRated').check()
            pw.expect(page.locator('#spBody .sp-cell')).to_have_count(0)
            assert not errors,errors
        finally:browser.close()
