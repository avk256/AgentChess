"""Offline Chromium check of the actual UI with real statistics router + fixture DB.
Chess-training endpoints are mocked; qa_e2e covers the complete application.
"""
import shutil, json, sqlite3
from pathlib import Path
import pytest
from test_learning_statistics061 import db
from adaptive.statistics_api import create_router
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
ROOT=Path(__file__).resolve().parents[1]


def test_LS09_offline_dashboard(db):
    pw=pytest.importorskip('playwright.sync_api'); binary=shutil.which('chromium') or shutil.which('chromium-browser')
    if not binary:pytest.skip('Local Chromium required for offline test')
    def owner(auth):
        if auth!='Bearer local-test':raise HTTPException(401)
        return {'id':1}
    app=FastAPI();app.include_router(create_router(db,owner));client=TestClient(app)
    with sqlite3.connect(db) as c:
        c.row_factory=sqlite3.Row; rows=[dict(r) for r in c.execute('SELECT * FROM task_attempts WHERE user_id=1')]
    errors=[]
    with pw.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=binary,args=['--no-sandbox']);ctx=browser.new_context(timezone_id='Europe/Kyiv',viewport={'width':1440,'height':900},accept_downloads=True)
        page=ctx.new_page();page.set_default_timeout(8000);page.on('pageerror',lambda e:errors.append(str(e)))
        # All network is mocked in-page, including the real router's serialized responses.
        base='/api/adaptive/statistics/summary'; headers={'Authorization':'Bearer local-test'}
        data={'all':client.get(base,headers=headers).json(),'new':client.get(base+'?exposure=new',headers=headers).json(),'empty':client.get(base+'?scope=first_move',headers=headers).json(),'rows':rows}
        mock='''<script>
        const fixture061=FIXTURE; const storage061=new Map([['agentchess_token','local-test']]);
        Object.defineProperty(window,'localStorage',{value:{getItem:k=>storage061.get(k)||null,setItem:(k,v)=>storage061.set(k,v),removeItem:k=>storage061.delete(k)}});
        const downloads061=[];URL.createObjectURL=b=>{downloads061.push(b);return 'blob:mock'};URL.revokeObjectURL=()=>{};HTMLAnchorElement.prototype.click=function(){};
        window.fetch=async (url,options={})=>{const [path,query]=url.split('?'),q=new URLSearchParams(query);let d={};
        if(path==='/api/adaptive/statistics/summary')d=fixture061[q.get('scope')==='first_move'?'empty':q.get('exposure')==='new'?'new':'all'];
        else if(path==='/api/adaptive/statistics/export')return new Response('metric_version,value\\n0.6.1,1',{headers:{'Content-Type':'text/csv'}});
        else if(path==='/api/settings/training')d={statistics_enabled:true};else if(path==='/api/users/me')d={username:'tester'};
        else if(path==='/api/exercises/topic-sources')d={topics:[{topic:'мат',count:1}]};else if(path==='/api/exercises/count')d={total:1,source_based:1};
        else if(path==='/api/exercises/mate-lengths')d={lengths:[]};else if(path==='/api/exercises/catalog/sources')d={sources:[]};
        else if(path==='/api/progress')d={attempts:[],exercise_sessions:[],games:[]};else if(path==='/api/position/status')d={is_checkmate:false,king_square:null};
        else if(path==='/api/adaptive/attempts')d=fixture061.rows;
        return new Response(JSON.stringify(d),{headers:{'Content-Type':'application/json'}})};
        </script>'''.replace('FIXTURE',json.dumps(data,ensure_ascii=False))
        html=(ROOT/'frontend/index.html').read_text()
        import re
        html=re.sub(r'<link rel="stylesheet" href="/static/([^?]+)\?[^" ]+">',lambda m:'<style>'+(ROOT/'frontend'/m[1]).read_text()+'</style>',html)
        html=re.sub(r'<script src="/static/([^?]+)\?[^" ]+"></script>',lambda m:'<script>'+(ROOT/'frontend'/m[1]).read_text()+'</script>',html)
        html=html.replace('<script>',mock+'<script>',1)
        try:
            page.set_content(html);pw.expect(page.locator('#authStatus')).to_contain_text('tester')
            page.get_by_text('Мій прогрес',exact=True).click();page.get_by_role('button',name='Статистика навчання',exact=True).click()
            pw.expect(page.locator('#ls061Body')).to_contain_text('Спроби: 4')
            pw.expect(page.locator('#ls061Body')).to_contain_text('100.0%')
            page.locator('#ls061Exposure').select_option('new');page.locator('#ls061Filters button').click()
            pw.expect(page.locator('#ls061Body')).to_contain_text('Спроби: 1')
            page.locator('#ls061Dialog').get_by_role('button',name='CSV',exact=True).click();page.wait_for_function('downloads061.length===1')
            assert 'metric_version' in page.evaluate('downloads061[0].text()')
            page.set_viewport_size({'width':390,'height':844});assert page.locator('#ls061Dialog').bounding_box()['width']<=390
            page.evaluate("document.documentElement.dataset.uiTheme='dark'")
            page.locator('#ls061Dialog').get_by_role('button',name='Історія навчання',exact=True).click()
            pw.expect(page.locator('#ls061HistoryNote')).to_be_visible();pw.expect(page.locator('#lsTable tbody tr')).to_have_count(1)
            page.get_by_role('button',name='Показати всю історію').click();pw.expect(page.locator('#lsTable tbody tr')).to_have_count(4)
            page.locator('#learningHistory').get_by_role('button',name='Закрити ✕').click()
            page.set_viewport_size({'width':1440,'height':900});page.evaluate('toggleDrawer(false)')
            page.get_by_role('button',name='Статистика навчання',exact=True).click();page.locator('#ls061Scope').select_option('first_move');page.locator('#ls061Filters button').click()
            pw.expect(page.locator('#ls061Body')).to_contain_text('Немає зареєстрованих спроб')
            assert not errors,errors
        finally:browser.close()
