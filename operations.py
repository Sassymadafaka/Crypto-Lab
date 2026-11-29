"""Shared operational helpers. No external network calls unless user or monitor enables them."""
import json,math,time
from datetime import datetime,timezone
from fastapi import HTTPException

def resource_guard(core,training=False):
 cfg=core.config()
 try:import psutil
 except ImportError:return
 try:available=psutil.virtual_memory().available
 except (OSError,NotImplementedError):available=None
 if cfg.get('min_free_ram_mb',0)>0 and available is not None and available<cfg['min_free_ram_mb']*1048576:raise HTTPException(409,'Not enough available memory for model job')
 if training and cfg.get('pause_on_battery',True):
  try:b=psutil.sensors_battery()
  except (AttributeError,NotImplementedError,OSError):b=None
  if b and not b.power_plugged:raise HTTPException(409,'Training blocked while on battery; change Resource Management if intentional')

def review_models(core):
 """Paired non-overlapping prospective comparisons, never compare unmatched periods."""
 with core.db() as c:
  models=[dict(m) for m in c.execute('SELECT * FROM models')];raw=[dict(r) for r in c.execute('SELECT * FROM forecasts WHERE actual IS NOT NULL ORDER BY origin,target')]
 groups={};by_model={}
 for m in models:groups.setdefault((m['asset'],m['step'],m['horizon']),[]).append(m)
 for r in raw:by_model.setdefault(r['model'],{})[(r['origin'],r['target'])]=r
 out=[]
 for (asset,step,horizon),ms in groups.items():
  # compare pairs against a shared matched sample; a model with no live data cannot block others.
  for i,m in enumerate(ms):
   rows=list(by_model.get(m['id'],{}).values());usable=[];last=0
   for r in rows:
    if r['origin']>=last:usable.append(r);last=r['target']
   def metric(rs):
    if not rs:return None,None
    return sum(abs(r['predicted']-r['actual'])/r['reference'] for r in rs)/len(rs),sum(abs(r['reference']-r['actual'])/r['reference'] for r in rs)/len(rs)
   err,baseline=metric(usable);recent=usable[-30:];recent_err,recent_base=metric(recent)
   out.append({'type':'review','asset':asset,'step':step,'horizon':horizon,'model':m['id'],'kind':m['kind'],'samples':len(usable),'mae':err,'baseline':baseline,'status':'Insufficient evidence' if len(recent)<30 else 'Review / consider retraining' if recent_err>=recent_base else 'No retraining indicated','recent_mae':recent_err,'recent_baseline':recent_base})
   for z in ms[i+1:]:
    left=by_model.get(m['id'],{});right=by_model.get(z['id'],{});keys=sorted(left.keys()&right.keys());paired=[];last=0
    for k in keys:
     if k[0]>=last and left[k]['reference']==right[k]['reference'] and left[k]['actual']==right[k]['actual']:
      paired.append(k);last=k[1]
    a,base=metric([left[k] for k in paired]);b,_=metric([right[k] for k in paired]);winner=None
    if len(paired)>=30 and min(a,b)<base and a!=b:winner=m['id'] if a<b else z['id']
    out.append({'type':'comparison','asset':asset,'step':step,'horizon':horizon,'model':m['id'],'challenger':z['id'],'samples':len(paired),'mae':a,'challenger_mae':b,'baseline':base,'winner':winner})
 return out

def parse_ics(text):
 """Read DTSTART and SUMMARY from official ICS. Skip unsupported/floating timestamps."""
 from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
 lines=[]
 for line in text.splitlines():
  if line.startswith((' ','\t')) and lines:lines[-1]+=line[1:]
  else:lines.append(line)
 events=[];event=None
 for line in lines:
  if line=='BEGIN:VEVENT':event={};continue
  if event is None:continue
  if line=='END:VEVENT':
   if event.get('title') and event.get('t') is not None:events.append(event)
   event=None;continue
  if line.startswith('SUMMARY:'):event['title']=line[8:].replace('\\,',',').replace('\\;', ';').replace('\\n',' ')[:200]
  if line.startswith('DTSTART') and ':' in line:
   head,val=line.split(':',1)
   try:
    if val.endswith('Z'):d=datetime.strptime(val,'%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc)
    elif 'TZID=' in head:
     tz=head.split('TZID=',1)[1].split(';')[0].strip('"');d=datetime.strptime(val,'%Y%m%dT%H%M%S').replace(tzinfo=ZoneInfo(tz))
    else:continue
    event['t']=int(d.timestamp())
   except (ValueError,ZoneInfoNotFoundError):continue
 return events
