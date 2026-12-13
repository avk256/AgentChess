"""Offline pytest browser regression using deterministic mocked HTTP responses.
Requires playwright and a local Chromium; no network, chess engine or live server.
"""
import json
from pathlib import Path
import shutil
import pytest

ROOT=Path(__file__).resolve().parents[1]


def test_statistics_ui_browser(tmp_path):
    pw=pytest.importorskip('playwright.sync_api')
    browser_path=shutil.which('chromium') or shutil.which('chromium-browser')
    if not browser_path:pytest.skip('Local Chromium is not installed')
    row={'id':197,'user_id':1,'exercise_id':2643,'session_id':'ui-test','attempt_number':2,
         'started_at':'2026-12-04T11:26:13.222218+00:00','finished_at':None,'status':'started',
         'first_exposure':0,'first_move_correct':0,'first_attempt_success':None,'independent_success':None,
         'mistakes_count':1,'illegal_moves_count':0,'user_moves_count':1,'hints_count':0,'solution_viewed':0,
         'stockfish_used':0,'duration_seconds':None,'active_seconds':12,'topic_snapshot':'мат','difficulty_snapshot':2,
         'telemetry_version':2,'telemetry_complete':0,'data_origin':'native'}
    previous={**row,'id':196,'attempt_number':1,'status':'interrupted','started_at':'2026-12-04T10:41:53+00:00','duration_seconds':30,'active_seconds':None}
    fp={'exercise_id':2643,'task_fingerprint':'abc123','position_hash':'position','fingerprint_version':'v2'}
    exposure={'user_id':1,'task_fingerprint':'abc123','first_seen_at':'2026-12-04T10:41:53+00:00','last_seen_at':row['started_at'],'first_solution_viewed_at':None,'exposure_count':2,'exposure_type':'exercise'}
    events=[{'id':1,'attempt_id':197,'sequence_number':1,'event_type':'task_started','created_at':row['started_at'],'metadata_json':None},
            {'id':2,'attempt_id':197,'sequence_number':2,'event_type':'hint_requested','created_at':row['started_at'],'metadata_json':'{"type":"general"}'}]
    fixture={'row':row,'previous':previous,'fp':fp,'exposure':exposure,'events':events,'fen':'4k3/8/8/8/8/8/4P3/4K3 w - - 0 1'}
    mock='''<script>
    const mockData=FIXTURE;
    const mockCounts={heartbeat:0,hints:0,position_post:0};
    const mockDownloads=[];
    const mockStorage=new Map([['agentchess_token','ui-test-token']]);
    Object.defineProperty(window,'localStorage',{value:{getItem:k=>mockStorage.get(k)||null,setItem:(k,v)=>mockStorage.set(k,v),removeItem:k=>mockStorage.delete(k)}});
    // Capture exported Blobs in memory; the download mechanism is tested without writing browser files.
    URL.createObjectURL=blob=>{mockDownloads.push(blob);return 'blob:mock'};
    URL.revokeObjectURL=()=>{};HTMLAnchorElement.prototype.click=function(){};
    window.fetch=async (url,options={})=>{
      const path=url.split('?')[0],{row,previous,fp,exposure,events,fen}=mockData;let data={};
      if(path==='/api/settings/training')data={statistics_enabled:true};
      else if(path==='/api/users/me')data={username:'tester'};
      else if(path==='/api/exercises/topic-sources')data={topics:[{topic:'мат',count:1}]};
      else if(path==='/api/exercises/count')data={total:1,source_based:1};
      else if(path==='/api/exercises/mate-lengths')data={lengths:[]};
      else if(path==='/api/exercises/catalog/sources')data={sources:[]};
      else if(path==='/api/progress')data={attempts:[],exercise_sessions:[],games:[]};
      else if(path==='/api/position/status'){if(options.method!=='POST')throw Error('FEN sent through GET');mockCounts.position_post++;data={is_checkmate:false,king_square:null}}
      else if(path==='/api/exercises/next'){Object.assign(row,{status:'started',finished_at:null,hints_count:0,telemetry_complete:0});data={id:2643,exercise_id:2643,session_id:'ui-test',attempt_id:197,statistics_enabled:true,fen,side:'white',topic:'мат',goal:'Test task',mode:'VERIFIED',source_plies:1,source_record_id:2542}}
      else if(path==='/api/exercises/hint'){mockCounts.hints++;if(mockCounts.hints===1){row.hints_count=1;data={hint:'Підказка: розгляньте пішака.',hint_counted:true,restart_required:false,session_hint_count:1}}else{Object.assign(row,{status:'interrupted',duration_seconds:30,finished_at:'2026-12-04T11:26:43+00:00'});data={hint:'Спробу перервано. Повторити задачу.',hint_counted:false,restart_required:true,session_hint_count:1}}}
      else if(path.endsWith('/heartbeat')){mockCounts.heartbeat++;data=row}
      else if(path==='/api/adaptive/attempts')data=[row,previous];
      else if(path==='/api/adaptive/attempts/197')data=row;
      else if(path==='/api/adaptive/attempts/196')data=previous;
      else if(path.endsWith('/events'))data=events;
      else if(path.endsWith('/progress'))data={total_attempts:2,completed_attempts:0};
      else if(path==='/api/adaptive/exposures')data=[{...exposure,direct_exercise_ids:[2643],alias_exercise_ids:[]}];
      else if(path.endsWith('/exposures'))data={fingerprint:fp,exposures:[exposure]};
      else if(path==='/api/adaptive/history/export')data={attempts:[row,previous],events,progress:[],exposures:[exposure]};
      return new Response(JSON.stringify(data),{status:200,headers:{'Content-Type':'application/json'}});
    };
    </script>'''.replace('FIXTURE',json.dumps(fixture,ensure_ascii=False))
    html=(ROOT/'frontend/index.html').read_text()
    import re
    html=re.sub(r'<link rel="stylesheet" href="/static/([^?" ]+)(?:\?[^" ]+)?">',lambda m:'<style>'+(ROOT/'frontend'/m[1]).read_text()+'</style>',html)
    html=re.sub(r'<script src="/static/([^?" ]+)(?:\?[^" ]+)?"></script>',lambda m:'<script>'+(ROOT/'frontend'/m[1]).read_text()+'</script>',html)
    assert '<script src="/static/adaptive/' not in html
    html=html.replace('<script>',mock+'<script>',1)
    errors=[]
    with pw.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=browser_path,headless=True,args=['--no-sandbox'])
        try:
            ctx=browser.new_context(timezone_id='Europe/Kyiv',viewport={'width':1440,'height':900})
            page=ctx.new_page();page.set_default_timeout(8000);page.on('pageerror',lambda e:errors.append(str(e)))
            page.set_content(html)
            page.wait_for_function("document.getElementById('trackingToggle').dataset.enabled==='true'")
            assert page.evaluate("learningLocal('2026-12-04T11:26:13.222218+00:00')").endswith('13:26:13')
            assert 'Europe/Kyiv' in page.locator('#learningClock').inner_text()
            page.get_by_role('button',name='▶ Почати / Наступна').click()
            page.wait_for_function("learningCurrent?.id===197 && session==='ui-test'")
            page.locator('#hintBtn').click()
            page.wait_for_function('learningCurrent?.hints_count===1 && !document.getElementById("hintBtn").disabled')
            page.evaluate('sendLearningHeartbeat()');assert page.evaluate('mockCounts.heartbeat')>=1
            page.get_by_role('button',name='Історія спроб',exact=True).click()
            page.wait_for_function('learningRows.length===2')
            assert '13:26:13' in page.locator('#lsTable').inner_text()
            page.locator('#lsStatus').select_option('started');assert page.locator('#lsTable tbody tr').count()==1
            page.locator('#lsTable').get_by_role('button',name='Відкрити').click()
            page.wait_for_function("document.getElementById('lsDetailError').textContent==='' && document.getElementById('lsEvents').innerText.includes('Підказка')")
            assert 'Версія телеметрії' in page.locator('#lsFields').inner_text()
            assert 'abc123' in page.locator('#lsExposures').inner_text()
            assert page.locator('#lsRepeats tbody tr').count()==2
            page.locator('#lsAllExposures summary').click();page.get_by_role('button',name='Завантажити / оновити').click()
            page.wait_for_function("document.getElementById('lsExposureTable').innerText.includes('abc123')")
            page.get_by_role('button',name='JSON: повна історія').click();page.wait_for_function('mockDownloads.length===1')
            assert page.evaluate('async()=>JSON.parse(await mockDownloads[0].text()).display_timezone')=='Europe/Kyiv'
            page.get_by_role('button',name='CSV: відібрані спроби').click();page.wait_for_function('mockDownloads.length===2')
            assert 'telemetry_complete' in page.evaluate('mockDownloads[1].text()')
            page.set_viewport_size({'width':390,'height':844});assert page.locator('#learningHistory').bounding_box()['width']<=390
            page.get_by_role('button',name='Закрити ✕').click()
            page.evaluate("toggleDrawer(false)")
            page.locator('#hintBtn').click();page.wait_for_function("learningCurrent?.status==='interrupted'")
            assert page.locator('#hintBtn').is_disabled()
            old=page.evaluate('mockCounts.heartbeat');page.evaluate('sendLearningHeartbeat()');assert page.evaluate('mockCounts.heartbeat')==old
            assert page.evaluate('mockCounts.position_post')>0
            assert not errors,errors
        finally:browser.close()
