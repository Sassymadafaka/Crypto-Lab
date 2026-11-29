"""Bounded historical downloads and opt-in, evidence-triggered challenger training."""
import time, threading, uuid
from fastapi import HTTPException
from pydantic import BaseModel,Field

HISTORY_LOCK=threading.Lock()
RETRAIN_LOCK=threading.Lock()
CUSTOM={'ridge','hist','xgboost','forest','lightgbm','financial'}

def init(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS history_jobs(id TEXT PRIMARY KEY,asset TEXT NOT NULL,step INTEGER NOT NULL,start INTEGER NOT NULL,end INTEGER NOT NULL,cursor INTEGER NOT NULL,status TEXT NOT NULL,created INTEGER NOT NULL,updated INTEGER NOT NULL,received INTEGER NOT NULL DEFAULT 0,windows INTEGER NOT NULL DEFAULT 0,cancel_requested INTEGER NOT NULL DEFAULT 0,error TEXT); CREATE TABLE IF NOT EXISTS retrain_policies(model TEXT PRIMARY KEY,enabled INTEGER NOT NULL,min_new INTEGER NOT NULL,cooldown INTEGER NOT NULL,last_checked INTEGER NOT NULL DEFAULT 0,last_attempt INTEGER NOT NULL DEFAULT 0,candidate TEXT,status TEXT NOT NULL);''')

def recover_interrupted(core):
 with core.db() as c:c.execute("UPDATE history_jobs SET status='paused',cancel_requested=0,error='Interrupted by server restart' WHERE status IN ('queued','running')")

class GapRequest(BaseModel):
 asset:str='BTC'
 step:int=3600
 max_windows:int=Field(5,ge=1,le=10)

def gaps(core,asset,step):
 core.check(asset,step)
 with core.db() as c:
  times=[r[0] for r in c.execute('SELECT t FROM candles WHERE asset=? AND step=? ORDER BY t',(asset,step))]
 return [(a+step,b) for a,b in zip(times,times[1:]) if b-a>step]

def repair(core,b):
 core.check(b.asset,b.step)
 if not HISTORY_LOCK.acquire(False):raise HTTPException(409,'Another historical data job is running')
 try:
  windows=received=0;errors=[]
  for start,end in gaps(core,b.asset,b.step):
   while start<end and windows<b.max_windows:
    stop=min(end,start+299*b.step);windows+=1
    try:received+=core.collect(b.asset,b.step,1,end=stop)
    except Exception as exc:errors.append(type(exc).__name__);break
    start=stop
   if errors or windows>=b.max_windows:break
  remaining=sum((z-a)//b.step for a,z in gaps(core,b.asset,b.step))
  return {'windows':windows,'received':received,'remaining':remaining,'errors':errors,'evaluated':core.evaluate()}
 finally:HISTORY_LOCK.release()

class HistoryRequest(BaseModel):
 asset:str='BTC';step:int=3600;start:int;end:int

def coverage(c,j):
 return c.execute('SELECT COUNT(*) FROM candles WHERE asset=? AND step=? AND t>=? AND t<?',(j['asset'],j['step'],j['start'],j['end'])).fetchone()[0]

def job_rows(core):
 with core.db() as c:
  out=[]
  for row in c.execute('SELECT * FROM history_jobs ORDER BY created DESC LIMIT 100').fetchall():
   j=dict(row);j['expected']=(j['end']-j['start'])//j['step'];j['stored']=coverage(c,j);out.append(j)
 return out

def create_job(core,b):
 core.check(b.asset,b.step);now=int(time.time());start=((b.start+b.step-1)//b.step)*b.step;end=(b.end//b.step)*b.step
 if b.start<1262304000 or b.end>now or start>=end or (end-start)//b.step>60000:raise HTTPException(400,'Select a completed historical range after 2010 with 1–60,000 candles')
 mid=uuid.uuid4().hex
 with core.db() as c:
  c.execute('BEGIN IMMEDIATE')
  if c.execute("SELECT 1 FROM history_jobs WHERE status IN ('queued','running')").fetchone():raise HTTPException(409,'Finish or cancel the active historical job first')
  c.execute('INSERT INTO history_jobs(id,asset,step,start,end,cursor,status,created,updated) VALUES(?,?,?,?,?,?,?,?,?)',(mid,b.asset,b.step,start,end,end,'queued',now,now))
 return mid

def worker(core,mid):
 if not HISTORY_LOCK.acquire(False):
  with core.db() as c:c.execute("UPDATE history_jobs SET status='paused',error='Another historical job is active' WHERE id=?",(mid,))
  return
 try:
  with core.db() as c:
   if c.execute("UPDATE history_jobs SET status='running',updated=? WHERE id=? AND status='queued'",(int(time.time()),mid)).rowcount!=1:return
  while True:
   with core.db() as c:
    j=dict(c.execute('SELECT * FROM history_jobs WHERE id=?',(mid,)).fetchone());now=int(time.time())
    if j['cancel_requested']:
     c.execute("UPDATE history_jobs SET status='paused',cancel_requested=0,updated=? WHERE id=?",(now,mid));break
    if j['cursor']<=j['start']:
     status='complete' if coverage(c,j)==(j['end']-j['start'])//j['step'] else 'incomplete'
     c.execute('UPDATE history_jobs SET status=?,updated=? WHERE id=?',(status,now,mid));break
    end=j['cursor'];start=max(j['start'],end-299*j['step']);n=c.execute('SELECT COUNT(*) FROM candles WHERE asset=? AND step=? AND t>=? AND t<?',(j['asset'],j['step'],start,end)).fetchone()[0]
   try:received=0 if n==(end-start)//j['step'] else core.collect(j['asset'],j['step'],1,end=end)
   except Exception as e:
    with core.db() as c:c.execute("UPDATE history_jobs SET status='failed',updated=?,error=? WHERE id=?",(int(time.time()),type(e).__name__,mid))
    break
   with core.db() as c:c.execute('UPDATE history_jobs SET cursor=?,updated=?,received=received+?,windows=windows+1,error=NULL WHERE id=?',(start,int(time.time()),received,mid))
   if n!=(end-start)//j['step']:time.sleep(.35)
  core.evaluate()
 except Exception as e:
  with core.db() as c:c.execute("UPDATE history_jobs SET status='failed',updated=?,error=? WHERE id=?",(int(time.time()),type(e).__name__,mid))
 finally:HISTORY_LOCK.release()

def start_job(core,mid):threading.Thread(target=worker,args=(core,mid),daemon=True,name='history-'+mid[:8]).start()

def change_job(core,mid,action):
 with core.db() as c:
  c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT * FROM history_jobs WHERE id=?',(mid,)).fetchone()
  if not r:raise HTTPException(404,'Unknown historical job')
  if action=='pause':
   if r['status'] not in ('queued','running'):raise HTTPException(409,'Job is not active')
   c.execute('UPDATE history_jobs SET cancel_requested=1 WHERE id=?',(mid,))
  else:
   if r['status'] not in ('paused','failed','incomplete'):raise HTTPException(409,'Only paused, incomplete or failed jobs can resume')
   if c.execute("SELECT 1 FROM history_jobs WHERE status IN ('queued','running')").fetchone():raise HTTPException(409,'Another historical job is active')
   cursor=r['end'] if r['status']=='incomplete' else r['cursor']
   c.execute("UPDATE history_jobs SET status='queued',cursor=?,error=NULL,cancel_requested=0,updated=? WHERE id=?",(cursor,int(time.time()),mid))
 if action=='resume':start_job(core,mid)
 return {'id':mid,'action':action}

class RetrainPolicy(BaseModel):
 model:str;enabled:bool=True;confirm:bool=False;min_new:int=Field(120,ge=120,le=100000);cooldown_hours:int=Field(168,ge=24,le=720)

def set_retrain(core,b):
 if b.enabled and not b.confirm:raise HTTPException(400,'Explicit conditional training consent required')
 with core.db() as c:
  c.execute('BEGIN IMMEDIATE');m=c.execute('SELECT kind FROM models WHERE id=?',(b.model,)).fetchone()
  if not m or m['kind'] not in CUSTOM:raise HTTPException(400,'Select a registered custom model')
  if b.enabled and not c.execute('SELECT 1 FROM deployments WHERE model=? AND enabled=1',(b.model,)).fetchone():raise HTTPException(409,'Deploy the model for prospective monitoring first')
  c.execute('''INSERT INTO retrain_policies(model,enabled,min_new,cooldown,status) VALUES(?,?,?,?,?) ON CONFLICT(model) DO UPDATE SET enabled=excluded.enabled,min_new=excluded.min_new,cooldown=excluded.cooldown,last_checked=0,status=excluded.status''',(b.model,int(b.enabled),b.min_new,b.cooldown_hours*3600,'Awaiting new evidence' if b.enabled else 'Disabled'))
 return {'enabled':b.enabled}

def retrain_rows(core):
 with core.db() as c:return [dict(r)|{'type':'retrain_policy'} for r in c.execute('SELECT * FROM retrain_policies ORDER BY enabled DESC,last_checked DESC')]

def run_retrain(core,now=None):
 """One job per cycle, one candidate per opt-in. Never changes deployments."""
 now=int(time.time() if now is None else now)
 if not RETRAIN_LOCK.acquire(False):return
 try:
  with core.db() as c:
   row=c.execute('SELECT p.*,m.asset,m.step,m.horizon,m.cutoff,m.kind FROM retrain_policies p JOIN models m ON m.id=p.model WHERE p.enabled=1 AND p.last_checked<=? ORDER BY p.last_checked LIMIT 1',(now-3600,)).fetchone()
   if not row:return
   p=dict(row);c.execute('UPDATE retrain_policies SET last_checked=? WHERE model=?',(now,p['model']))
   active=c.execute('SELECT 1 FROM deployments WHERE model=? AND enabled=1',(p['model'],)).fetchone()
   fresh,latest=c.execute('SELECT COUNT(*),MAX(t+step) FROM candles WHERE asset=? AND step=? AND t+step>? AND t+step<=?',(p['asset'],p['step'],p['cutoff'],now)).fetchone()
   rows=c.execute('''SELECT f.* FROM forecasts f JOIN forecast_evaluations e ON e.forecast=f.id WHERE f.model=? AND f.actual IS NOT NULL AND f.reference>0 AND f.issued>=f.origin AND f.issued<f.target AND e.evaluated>=f.target AND f.target<=? ORDER BY f.origin,f.target''',(p['model'],now)).fetchall()
  usable=[];last=0
  for r in rows:
   if r['origin']>=last:usable.append(r);last=r['target']
  recent=usable[-30:];candidate=None
  if not active:status='Model no longer deployed'
  elif len(recent)<30:status='Waiting for 30 non-overlapping prospective outcomes'
  elif fresh<p['min_new'] or not latest:status=f'Waiting for new candles ({fresh}/{p["min_new"]})'
  elif now-p['last_attempt']<p['cooldown']:status='Training cooldown active'
  elif sum(abs(r['predicted']-r['actual'])/r['reference'] for r in recent)<sum(abs(r['reference']-r['actual'])/r['reference'] for r in recent):status='Recent forecasts beat no-change baseline; no retraining'
  elif core.LOCK.locked():status='Model job busy; defer training'
  else:
   with core.db() as c:
    if not c.execute('UPDATE retrain_policies SET last_attempt=? WHERE model=? AND enabled=1',(now,p['model'])).rowcount:return
   try:
    candidate=core.retrain(core.Retrain(model=p['model'],cutoff=latest))['id'];status='Candidate trained; review and deploy manually'
   except HTTPException as e:status='Training deferred: '+str(e.detail)[:180]
   except Exception as e:status='Training failed: '+type(e).__name__
  with core.db() as c:
   if candidate:c.execute('UPDATE retrain_policies SET enabled=0,candidate=?,status=? WHERE model=?',(candidate,status,p['model']))
   else:c.execute('UPDATE retrain_policies SET status=? WHERE model=?',(status,p['model']))
 finally:RETRAIN_LOCK.release()

def install(core):
 @core.app.post('/api/gap-repair')
 def gap_repair(b:GapRequest):return repair(core,b)
 @core.app.get('/api/history-jobs')
 def history_jobs():return job_rows(core)
 @core.app.post('/api/history-jobs')
 def launch(b:HistoryRequest):
  mid=create_job(core,b);start_job(core,mid);return {'id':mid}
 @core.app.post('/api/history-jobs/{mid}/pause')
 def pause(mid:str):return change_job(core,mid,'pause')
 @core.app.post('/api/history-jobs/{mid}/resume')
 def resume(mid:str):return change_job(core,mid,'resume')
 @core.app.put('/api/retrain-policy')
 def policy(b:RetrainPolicy):return set_retrain(core,b)
 @core.app.get('/api/retrain-policy')
 def policies():return retrain_rows(core)
