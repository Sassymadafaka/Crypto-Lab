"""Prospective calibration, explicitly attested historical features and optional Telegram delivery."""
import json, math, time, os, re, threading
from datetime import datetime, timezone
from fastapi import HTTPException
from pydantic import BaseModel, Field
from financial import CLASSES
LOCK=threading.Lock()

def init(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS calibrators(id INTEGER PRIMARY KEY,model TEXT,created INTEGER,temperature REAL,report TEXT,enabled INTEGER DEFAULT 0);
 CREATE TABLE IF NOT EXISTS point_in_time(feed TEXT,asset TEXT,observed INTEGER,available INTEGER,source TEXT,retrieved INTEGER,payload TEXT,PRIMARY KEY(feed,asset,observed,available));
 CREATE TABLE IF NOT EXISTS notification_delivery(kind TEXT,alert INTEGER,triggered INTEGER,status TEXT,attempts INTEGER,last_attempt INTEGER,PRIMARY KEY(kind,alert,triggered));''')
 c.execute("INSERT OR IGNORE INTO config VALUES('telegram_enabled','false')")

def transform(p,T):
 a=[math.log(max(1e-12,float(p[k])))/T for k in CLASSES];m=max(a);v=[math.exp(x-m) for x in a];return dict(zip(CLASSES,[x/sum(v) for x in v]))

def eligible(core,mid,now):
 with core.db() as c:rs=c.execute('SELECT f.origin,f.target,f.issued,k.details,k.outcome,e.evaluated FROM forecasts f JOIN forecast_risk k ON k.forecast=f.id JOIN risk_evaluations e ON e.forecast=f.id WHERE f.model=? AND e.evaluated<=? ORDER BY f.origin,f.id',(mid,now)).fetchall()
 out=[];last=0
 for r in rs:
  if not last<=r['origin']<=r['issued']<r['target']<=r['evaluated']:continue
  try:
   d=json.loads(r['details']);p=d.get('raw_probabilities',d['probabilities']);y=r['outcome'];v=[float(p[k]) for k in CLASSES]
   if y not in CLASSES or any(not math.isfinite(x) or not 0<=x<=1 for x in v) or abs(sum(v)-1)>1e-5:continue
  except (ValueError,TypeError,KeyError):continue
  out.append((p,y));last=r['target']
 return out

def losses(rows,T):
 ps=[(transform(p,T),y) for p,y in rows];return {'log_loss':sum(-math.log(max(1e-12,p[y])) for p,y in ps)/len(ps),'brier':sum(sum((p[k]-(k==y))**2 for k in CLASSES) for p,y in ps)/len(ps)}

class Calibration(BaseModel):
 model:str
 confirm:bool=False

def fit(core,b):
 if not b.confirm:raise HTTPException(400,'Explicit calibration consent required')
 with core.db() as c:m=c.execute('SELECT kind FROM models WHERE id=?',(b.model,)).fetchone()
 if not m or m['kind']!='financial':raise HTTPException(400,'Choose a financial model')
 now=int(time.time());rows=eligible(core,b.model,now)
 if len(rows)<100:raise HTTPException(409,'Need at least 100 non-overlapping prospective risk outcomes')
 n=int(len(rows)*.7);train,test=rows[:n],rows[n:]
 if len(set(y for _,y in train))<2 or len(set(y for _,y in test))<2:raise HTTPException(409,'Both chronological partitions need at least two observed classes')
 T=min([.5,.65,.8,1.,1.25,1.5,2.,2.5,3.,4.],key=lambda t:losses(train,t)['log_loss']);raw=losses(test,1);cal=losses(test,T);passed=T!=1 and cal['log_loss']<raw['log_loss'] and cal['brier']<=raw['brier'];report={'train':n,'holdout':len(test),'raw':raw,'calibrated':cal,'eligible':passed,'note':'Chronological retrospective holdout; repeated selection can overfit. Future outcomes still required.'}
 with core.db() as c:cur=c.execute('INSERT INTO calibrators(model,created,temperature,report) VALUES(?,?,?,?)',(b.model,now,T,json.dumps(report)))
 return report|{'id':cur.lastrowid,'temperature':T}

class EnableCalibration(BaseModel):
 id:int;enabled:bool;confirm:bool=False

def apply(core,mid,risk,issued):
 with core.db() as c:r=c.execute('SELECT * FROM calibrators WHERE model=? AND enabled=1 AND created<? ORDER BY id DESC LIMIT 1',(mid,issued)).fetchone()
 if not r:return risk
 return risk|{'raw_probabilities':risk['probabilities'],'probabilities':transform(risk['probabilities'],r['temperature']),'calibrator':r['id']}

class HistoricalRecord(BaseModel):
 feed:str;asset:str;observed:int;available:int;source:str=Field(min_length=8,max_length=500);values:list[float]
class HistoricalImport(BaseModel):
 records:list[HistoricalRecord]=Field(min_length=1,max_length=1000);confirm:bool=False

def ingest(core,b):
 if not b.confirm:raise HTTPException(400,'Attest original point-in-time source and release timestamps')
 now=int(time.time());rows=[]
 for r in b.records:
  if r.feed not in ('derivatives_pit','onchain_pit') or r.asset not in core.ASSETS or not 1262304000<=r.observed<=r.available<=now or not r.source.startswith('https://'):raise HTTPException(400,'Invalid feed, asset, timestamps or HTTPS evidence URL')
  v=r.values
  if any(not math.isfinite(x) for x in v) or len(v)!=(4 if r.feed=='derivatives_pit' else 2) or (r.feed=='derivatives_pit' and (min(v[:2])<=0 or v[2]<0)) or (r.feed=='onchain_pit' and min(v)<0):raise HTTPException(400,'Invalid metric values')
  payload=([{'symbol':'PF_'+('XBT' if r.asset=='BTC' else r.asset)+'USD','markPrice':v[0],'indexPrice':v[1],'openInterest':v[2],'fundingRate':v[3]}] if r.feed=='derivatives_pit' else [{'asset':r.asset,'time':datetime.fromtimestamp(r.observed,timezone.utc).isoformat(),'AdrActCnt':v[0],'TxCnt':v[1]}])
  rows.append((r.feed,r.asset,r.observed,r.available,r.source,now,json.dumps(payload)))
 with core.db() as c:
  before=c.total_changes;c.executemany('INSERT OR IGNORE INTO point_in_time VALUES(?,?,?,?,?,?,?)',rows);count=c.total_changes-before
 return {'inserted':count,'duplicates':len(rows)-count,'note':'User-attested evidence, not independently verified. Existing vintages are immutable.'}

class NotifyConfig(BaseModel):
 enabled:bool;confirm:bool=False

def send(core,message):
 token=os.getenv('CRYPTOLAB_TELEGRAM_TOKEN','');chat=os.getenv('CRYPTOLAB_TELEGRAM_CHAT_ID','')
 if not re.fullmatch(r'\d+:[A-Za-z0-9_-]+',token) or not re.fullmatch(r'-?\d+',chat):raise RuntimeError('Missing Telegram environment configuration')
 r=core.httpx.post('https://api.telegram.org/bot'+token+'/sendMessage',json={'chat_id':chat,'text':message},timeout=10);r.raise_for_status()
 if not r.json().get('ok'):raise RuntimeError('Telegram rejected delivery')

def deliver(core):
 if not core.config().get('telegram_enabled') or not LOCK.acquire(False):return
 try:
  now=int(time.time())
  with core.db() as c:
   for kind,table in [('price','alerts'),('research','ai_alerts')]:
    c.execute(f"INSERT OR IGNORE INTO notification_delivery SELECT ?,id,triggered,'queued',0,0 FROM {table} WHERE triggered IS NOT NULL AND triggered>=?",(kind,now-86400))
   rows=c.execute("SELECT * FROM notification_delivery WHERE status IN ('queued','failed') AND attempts<3 AND last_attempt<=? ORDER BY triggered LIMIT 10",(now-300,)).fetchall()
  for r in rows:
   key=(r['kind'],r['alert'],r['triggered'])
   with core.db() as c:c.execute("UPDATE notification_delivery SET attempts=attempts+1,last_attempt=?,status='sending' WHERE kind=? AND alert=? AND triggered=?",(now,*key))
   try:send(core,f"Crypto Lab: {r['kind']} alert #{r['alert']} triggered. Review the portal. Not a trade instruction.");status='sent'
   except Exception:status='failed'
   with core.db() as c:c.execute('UPDATE notification_delivery SET status=? WHERE kind=? AND alert=? AND triggered=?',(status,*key))
 finally:LOCK.release()

def install(core):
 @core.app.get('/api/calibrators')
 def calibrators():
  with core.db() as c:return [dict(r)|{'report':json.loads(r['report'])} for r in c.execute('SELECT * FROM calibrators ORDER BY id DESC LIMIT 100')]
 @core.app.post('/api/calibrators')
 def calibrate(b:Calibration):return fit(core,b)
 @core.app.put('/api/calibrators')
 def enable(b:EnableCalibration):
  if not b.confirm:raise HTTPException(400,'Confirm change')
  with core.db() as c:
   r=c.execute('SELECT * FROM calibrators WHERE id=?',(b.id,)).fetchone()
   if not r or b.enabled and not json.loads(r['report'])['eligible']:raise HTTPException(400,'Calibration not eligible')
   if b.enabled:c.execute('UPDATE calibrators SET enabled=0 WHERE model=?',(r['model'],))
   c.execute('UPDATE calibrators SET enabled=? WHERE id=?',(int(b.enabled),b.id))
  return {'enabled':b.enabled}
 @core.app.post('/api/point-in-time')
 def pit(b:HistoricalImport):return ingest(core,b)
 @core.app.get('/api/point-in-time')
 def coverage():
  with core.db() as c:return [dict(r) for r in c.execute('SELECT feed,asset,COUNT(*) count,MIN(available) first,MAX(available) last FROM point_in_time GROUP BY feed,asset')]
 @core.app.get('/api/point-in-time/records')
 def records(feed:str,asset:str):
  if feed not in ('derivatives_pit','onchain_pit') or asset not in core.ASSETS:raise HTTPException(400,'Unsupported selection')
  with core.db() as c:return [dict(r)|{'payload':json.loads(r['payload'])} for r in c.execute('SELECT * FROM point_in_time WHERE feed=? AND asset=? ORDER BY available DESC,observed DESC LIMIT 500',(feed,asset))]
 @core.app.get('/api/remote-notifications')
 def notifications():
  with core.db() as c:rows=[dict(r) for r in c.execute('SELECT * FROM notification_delivery ORDER BY triggered DESC LIMIT 100')]
  return {'enabled':core.config().get('telegram_enabled',False),'configured':bool(os.getenv('CRYPTOLAB_TELEGRAM_TOKEN') and os.getenv('CRYPTOLAB_TELEGRAM_CHAT_ID')),'deliveries':rows}
 @core.app.put('/api/remote-notifications')
 def configure(b:NotifyConfig):
  if b.enabled and (not b.confirm or not os.getenv('CRYPTOLAB_TELEGRAM_TOKEN') or not os.getenv('CRYPTOLAB_TELEGRAM_CHAT_ID')):raise HTTPException(400,'Set Telegram environment variables and confirm')
  with core.db() as c:c.execute("INSERT OR REPLACE INTO config VALUES('telegram_enabled',?)",(json.dumps(b.enabled),))
  return {'enabled':b.enabled}
 @core.app.post('/api/remote-notifications/test')
 def test(b:NotifyConfig):
  if not b.confirm:raise HTTPException(400,'Confirm test delivery')
  try:send(core,'Crypto Lab notification test')
  except Exception:raise HTTPException(503,'Telegram delivery failed; check configuration and network')
  return {'sent':True}
