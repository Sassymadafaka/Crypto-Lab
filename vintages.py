"""Historical ALFRED as-of snapshots. Preserve actual retrieval separately from availability."""
from datetime import date,datetime,timedelta,timezone
import json,math,time
from pydantic import BaseModel
from fastapi import HTTPException
SERIES=('DFF','CPIAUCSL','UNRATE','DGS10','VIXCLS')
class VintageRequest(BaseModel):
 start:date;end:date

def backfill(core,b):
 today=datetime.now(timezone.utc).date()
 if not b.start<=b.end<today or (b.end-b.start).days>=14:raise HTTPException(400,'Choose up to 14 historical calendar dates, ending before today UTC')
 key=core.provider_key('FRED_API_KEY')
 if not key:raise HTTPException(409,'Configure FRED API key first')
 inserted=0;skipped=0;errors=[]
 for i in range((b.end-b.start).days+1):
  day=b.start+timedelta(days=i);ds=day.isoformat()
  with core.db() as c:exists=c.execute('SELECT 1 FROM macro_vintages WHERE vintage=?',(ds,)).fetchone()
  if exists:skipped+=1;continue
  payload=[]
  try:
   for series in SERIES:
    r=core.httpx.get('https://api.stlouisfed.org/fred/series/observations',params={'series_id':series,'api_key':key,'file_type':'json','realtime_start':ds,'realtime_end':ds,'observation_end':ds,'sort_order':'desc','limit':30},timeout=12);r.raise_for_status()
    candidates=[]
    for row in r.json()['observations']:
     try:
      if row['date']<=ds and row['realtime_start']<=ds<=row['realtime_end'] and math.isfinite(float(row['value'])):candidates.append(row)
     except (ValueError,TypeError,KeyError):continue
    if not candidates:raise ValueError('Missing vintage observation')
    a=max(candidates,key=lambda r:r['date']);payload.append({'series':series,'date':a['date'],'value':a['value'],'vintage':ds})
  except Exception as e:
   errors.append({'date':ds,'error':type(e).__name__});break
  # Vintage dates have no exact intraday availability. Use next day 12 UTC, after the US day ends.
  available=int(datetime.combine(day+timedelta(days=1),datetime.min.time(),timezone.utc).timestamp())+43200
  with core.db() as c:
   cur=c.execute('INSERT OR IGNORE INTO macro_vintages(vintage,available,retrieved,payload) VALUES(?,?,?,?)',(ds,available,int(time.time()),json.dumps(payload)));inserted+=cur.rowcount
 return {'inserted':inserted,'skipped':skipped,'errors':errors,'note':'Daily as-of vintages; conservative next-day 12:00 UTC availability. Actual retrieval timestamp preserved separately.'}

def install(core):
 @core.app.post('/api/macro-vintages')
 def run(b:VintageRequest):return backfill(core,b)
 @core.app.get('/api/macro-vintages')
 def status():
  with core.db() as c:return dict(c.execute('SELECT COUNT(*) count,MIN(vintage) first,MAX(vintage) last FROM macro_vintages').fetchone())
