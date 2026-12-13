import csv,io,json
from datetime import datetime
from fastapi import APIRouter,Depends,Header,HTTPException,Query,Request
from fastapi.responses import JSONResponse,Response
from .skill_models import SkillFilters
from .skill_profiler import report,settings
from .skill_repository import load_skills

HEADERS={'Cache-Control':'no-store'}
def filters(date_from:str|None=None,date_to:str|None=None,timezone:str='UTC',difficulty:str|None=None,scope:str|None=None,skill_id:str|None=None,activity_type:str|None=None,window_size:int|None=Query(None,ge=5,le=100)):
    try:
        for v in (date_from,date_to):
            if v is not None and ('T' not in v or datetime.fromisoformat(v.replace('Z','+00:00')).tzinfo is None):raise ValueError('Expected ISO 8601 date with UTC offset')
        return SkillFilters(date_from=date_from,date_to=date_to,timezone=timezone,difficulty=difficulty,scope=scope,skill_id=skill_id,activity_type=activity_type,window_size=window_size if window_size is not None else settings()['window_size']).check()
    except ValueError as e:raise HTTPException(422,str(e))

def create_router(db,user):
    router=APIRouter(prefix='/api/adaptive/skills',tags=['Chess skill profile'])
    def get(request,authorization,f,skill=None,detail=False):
        uid=user(authorization)['id']
        if 'user_id' in request.query_params:raise HTTPException(422,'user_id is not accepted')
        if skill is not None:f.skill_id=skill
        try:return report(db,uid,f,detail)
        except KeyError:raise HTTPException(404,'Unknown skill')
        except ValueError as e:raise HTTPException(422,str(e))
    @router.get('/taxonomy')
    def taxonomy(request:Request,authorization:str|None=Header(None)):
        uid=user(authorization)['id']
        if 'user_id' in request.query_params:raise HTTPException(422,'user_id is not accepted')
        _,m=load_skills(db,uid)
        return JSONResponse({'taxonomy':m['nodes'],'coverage':m['coverage'],'source_watermark':{'mapping_digest':m['watermark']['mapping_digest']}},headers=HEADERS)
    @router.get('/profile')
    def profile(request:Request,authorization:str|None=Header(None),f:SkillFilters=Depends(filters)):
        return JSONResponse(get(request,authorization,f),headers=HEADERS)
    @router.get('/diagnostics')
    def diagnostics(request:Request,authorization:str|None=Header(None),f:SkillFilters=Depends(filters),offset:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=100)):
        d=get(request,authorization,f,detail='diagnostics'); rows=d['diagnostic_items']
        return JSONResponse({**d['diagnostics'],'offset':offset,'limit':limit,'items':rows[offset:offset+limit]},headers=HEADERS)
    @router.get('/profile/{skill_id}')
    def detail(skill_id:str,request:Request,authorization:str|None=Header(None),f:SkillFilters=Depends(filters)):
        return JSONResponse(get(request,authorization,f,skill_id),headers=HEADERS)
    @router.get('/profile/{skill_id}/evidence')
    def evidence(skill_id:str,request:Request,authorization:str|None=Header(None),f:SkillFilters=Depends(filters),offset:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=100)):
        d=get(request,authorization,f,skill_id,True);rows=d.pop('evidence');return JSONResponse({'total':len(rows),'offset':offset,'limit':limit,'items':rows[offset:offset+limit],'source_watermark':d['source_watermark']},headers=HEADERS)
    @router.get('/export')
    def export(request:Request,format:str='json',authorization:str|None=Header(None),f:SkillFilters=Depends(filters)):
        d=get(request,authorization,f)
        if format=='json':return JSONResponse(d,headers={**HEADERS,'Content-Disposition':'attachment; filename="skill_profile.json"'})
        if format!='csv':raise HTTPException(422,'Invalid format')
        stream=io.StringIO();w=csv.writer(stream)
        keys=['skill_id','label','difficulty','scope','raw_count','weighted_count','weighted_successes','Afirst','mastery_score','confidence_score','weakness_score','mastery_label','evidence_status','recent_success_rate','trend','last_practiced_at','next_review_at','metrics','excluded_reasons','reason_if_null']
        meta=['model_version','taxonomy_version','parameters','filters','generated_at','source_watermark']
        def safe(x):
            if isinstance(x,(dict,list)):x=json.dumps(x,ensure_ascii=False)
            return "'"+x if isinstance(x,str) and (x.lstrip().startswith(('=','+','-','@')) or x.startswith(('\t','\r','\n'))) else x
        w.writerow(meta+keys)
        for r in d['profile']:w.writerow([safe(d[k]) for k in meta]+[safe(r[k]) for k in keys])
        return Response('\ufeff'+stream.getvalue(),media_type='text/csv',headers={**HEADERS,'Content-Disposition':'attachment; filename="skill_profile.csv"'})
    return router
