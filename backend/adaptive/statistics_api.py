"""Authenticated statistics API; uses the application's existing owner resolver."""
import csv, io, json
from datetime import datetime
from fastapi import APIRouter, Query, Depends, Header, HTTPException
from fastapi.responses import JSONResponse, Response
from .statistics_models import Filters
from . import statistics_service as learning_stats

def statistics_filters(date_from:str|None=None,date_to:str|None=None,timezone:str='UTC',topic:str|None=None,difficulty:str|None=None,scope:str|None=None,exposure:str='all',window_size:int|None=Query(None,ge=5,le=100)):
 try:
  for value in (date_from,date_to):
   if value is not None and ('T' not in value or datetime.fromisoformat(value.replace('Z','+00:00')).tzinfo is None):raise ValueError('Expected ISO 8601 date with timezone')
  return Filters(date_from=date_from,date_to=date_to,timezone=timezone,topic=topic,difficulty=difficulty,scope=scope,exposure=exposure,window_size=window_size if window_size is not None else learning_stats.settings()[0]).check()
 except ValueError as exc:raise HTTPException(422,str(exc))


def create_router(db,user):
 router=APIRouter(prefix='/api/adaptive/statistics',tags=['Learning statistics'])
 def statistics_report(authorization,filters,group='topic+difficulty'):
  uid=user(authorization)['id']
  if group not in ('topic','difficulty','scope','topic+difficulty'):raise HTTPException(422,'Invalid grouping')
  try:return learning_stats.report(db,uid,filters,group)
  except ValueError as exc:raise HTTPException(422,str(exc))


 @router.get('/summary')
 def learning_summary(authorization:str|None=Header(None),filters:Filters=Depends(statistics_filters)):
  return JSONResponse(statistics_report(authorization,filters),headers={'Cache-Control':'no-store'})


 @router.get('/breakdown')
 def learning_breakdown(group:str='topic+difficulty',authorization:str|None=Header(None),filters:Filters=Depends(statistics_filters)):
  return JSONResponse(statistics_report(authorization,filters,group),headers={'Cache-Control':'no-store'})


 @router.get('/trend')
 def learning_trend(authorization:str|None=Header(None),filters:Filters=Depends(statistics_filters)):
  return JSONResponse(statistics_report(authorization,filters),headers={'Cache-Control':'no-store'})


 @router.get('/export')
 def learning_export(format:str='json',authorization:str|None=Header(None),filters:Filters=Depends(statistics_filters)):
  report=statistics_report(authorization,filters)
  if format=='json':return JSONResponse(report,headers={'Content-Disposition':'attachment; filename="learning_statistics.json"','Cache-Control':'no-store'})
  if format!='csv':raise HTTPException(422,'Invalid export format')
  stream=io.StringIO();writer=csv.writer(stream)
  def safe(v):
   if isinstance(v,str) and (v.lstrip().startswith(('=','+','-','@')) or v.startswith(('\t','\r','\n'))):return "'"+v
   return v
  writer.writerow(['metric_version','parameters','filters','generated_at','source_watermark','scope','topic','difficulty','key','value','unit','numerator','denominator','sample_size','excluded_count','reason_if_null'])
  prefix=[report['metric_version'],json.dumps(report['parameters']),json.dumps(report['filters'],ensure_ascii=False),report['generated_at'],json.dumps(report['source_watermark'])]
  for scope,topic,diff,entry in [('all',None,None,report['summary'])]+[(s,None,None,x) for s,x in report['by_scope'].items()]+[(x['scope'],x['topic'],x['difficulty'],x) for x in report['breakdown']]:
   for m in entry['metrics'].values():writer.writerow([safe(v) for v in prefix+[scope,topic,diff]+[m[k] for k in ('key','value','unit','numerator','denominator','sample_size','excluded_count','reason_if_null')]])
  for x in report['trend']['series']:
   m=x['delta'];writer.writerow([safe(v) for v in prefix+[x['scope'],x['topic'],x['difficulty']]+[m[k] for k in ('key','value','unit','numerator','denominator','sample_size','excluded_count','reason_if_null')]])
  return Response('\ufeff'+stream.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="learning_statistics.csv"','Cache-Control':'no-store'})
 return router
