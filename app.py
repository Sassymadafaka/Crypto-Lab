import os, sqlite3, time, json, math, threading, sys
import advanced
import financial
import operations
import lifecycle
import vintages
import maintenance
import intelligence_history
import model_validation
import execution
import release15
from extensions import FOUNDATION, REPOS
from pathlib import Path
from datetime import datetime, timezone
from contextlib import asynccontextmanager, contextmanager
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field
import httpx
ROOT=Path(__file__).resolve().parent
DATA=Path(os.getenv('CRYPTOLAB_DATA',str(ROOT/'data')))
ASSET_CATALOG={"BTC":["Bitcoin","bitcoin"],"ETH":["Ethereum","ethereum"],"ADA":["Cardano","cardano"],"SOL":["Solana","solana"],"XRP":["XRP","ripple"],"DOGE":["Dogecoin","dogecoin"],"AVAX":["Avalanche","avalanche-2"],"LINK":["Chainlink","chainlink"],"DOT":["Polkadot","polkadot"],"LTC":["Litecoin","litecoin"],"BCH":["Bitcoin Cash","bitcoin-cash"],"XLM":["Stellar","stellar"],"HBAR":["Hedera","hedera-hashgraph"],"SUI":["Sui","sui"],"APT":["Aptos","aptos"],"NEAR":["NEAR Protocol","near"],"ATOM":["Cosmos","cosmos"],"UNI":["Uniswap","uniswap"],"AAVE":["Aave","aave"],"SHIB":["Shiba Inu","shiba-inu"]}
ASSETS=set(ASSET_CATALOG)
INTERVALS={60,300,900,3600,14400,21600,86400}
class ModelJobLock:
 """Single-worker lock with atomic, process-local execution telemetry."""
 def __init__(self):
  self._guard=threading.Lock();self._active=None;self._last=None
 def acquire(self,blocking=True,*,kind='Other operation',asset=None,model=None,algorithm=None):
  # Existing callers always acquire non-blocking; preserve blocking semantics.
  while True:
   with self._guard:
    if self._active is None:
     self._active={'kind':kind,'asset':asset,'model':model,'algorithm':algorithm,'stage':'Preparing','started_at':time.time(),'status':'running'}
     return True
   if not blocking:return False
   time.sleep(.02)
 def locked(self):
  with self._guard:return self._active is not None
 def phase(self,stage):
  with self._guard:
   if self._active is not None:self._active['stage']=stage
 def release(self):
  with self._guard:
   if self._active is None:raise RuntimeError('release unlocked model job')
   end=time.time();failed=sys.exc_info()[0] is not None
   self._last=dict(self._active,status='failed' if failed else 'completed',finished_at=end,elapsed_seconds=max(0,end-self._active['started_at']))
   self._active=None
 def snapshot(self):
  with self._guard:
   now=time.time();active=dict(self._active,elapsed_seconds=max(0,now-self._active['started_at'])) if self._active else None
   return {'active':active,'last':dict(self._last) if self._last else None,'server_time':now}
LOCK=ModelJobLock()
SESSION_KEYS={}
REPAIR_ATTEMPTS={}
FEED_ATTEMPTS={}
def provider_key(k):return SESSION_KEYS.get(k,os.getenv(k,''))
@contextmanager
def db():
 DATA.mkdir(parents=True,exist_ok=True)
 c=sqlite3.connect(DATA/'lab.sqlite',timeout=15); c.row_factory=sqlite3.Row
 try:
  with c:yield c
 finally:c.close()

def init():
 with db() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS candles(asset TEXT, step INTEGER, t INTEGER, o REAL,h REAL,l REAL,c REAL,v REAL, PRIMARY KEY(asset,step,t));
 CREATE TABLE IF NOT EXISTS config(k TEXT PRIMARY KEY,v TEXT);
 CREATE TABLE IF NOT EXISTS logs(id INTEGER PRIMARY KEY,t INTEGER,category TEXT,message TEXT);
 CREATE TABLE IF NOT EXISTS models(id TEXT PRIMARY KEY,asset TEXT,step INTEGER,horizon INTEGER,kind TEXT,cutoff INTEGER,metrics TEXT);
 CREATE TABLE IF NOT EXISTS forecasts(id INTEGER PRIMARY KEY,model TEXT,asset TEXT,step INTEGER,issued INTEGER,origin INTEGER,target INTEGER,reference REAL,predicted REAL,actual REAL, UNIQUE(model,asset,step,target));''')
  c.executescript("""CREATE TABLE IF NOT EXISTS deployments(model TEXT PRIMARY KEY, enabled INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS intervals(forecast INTEGER PRIMARY KEY,low REAL,high REAL); CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY,asset TEXT,threshold REAL,direction TEXT,triggered INTEGER,price REAL); CREATE TABLE IF NOT EXISTS experiments(id INTEGER PRIMARY KEY,t INTEGER,model TEXT,metrics TEXT);""")
  advanced.init_extra(c)
  maintenance.init(c)
  intelligence_history.init(c)
  model_validation.init(c)
  release15.init(c)
  c.execute("CREATE TABLE IF NOT EXISTS macro_vintages(vintage TEXT PRIMARY KEY,available INTEGER NOT NULL,retrieved INTEGER NOT NULL,payload TEXT NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS promotion_policies(champion TEXT,challenger TEXT,enabled INTEGER NOT NULL,last_checked INTEGER NOT NULL,status TEXT NOT NULL,PRIMARY KEY(champion,challenger))")
  c.execute("CREATE TABLE IF NOT EXISTS model_promotions(id INTEGER PRIMARY KEY,t INTEGER,champion TEXT,challenger TEXT,detail TEXT)")
  c.executescript('''CREATE TABLE IF NOT EXISTS forecast_risk(forecast INTEGER PRIMARY KEY, details TEXT, outcome TEXT);
 CREATE TABLE IF NOT EXISTS forecast_evaluations(forecast INTEGER PRIMARY KEY, evaluated INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS risk_evaluations(forecast INTEGER PRIMARY KEY, evaluated INTEGER NOT NULL);
 CREATE INDEX IF NOT EXISTS snapshots_by_time ON snapshots(feed,retrieved);
 CREATE INDEX IF NOT EXISTS forecasts_by_model ON forecasts(model,origin,target);
 CREATE TRIGGER IF NOT EXISTS record_evaluation AFTER UPDATE OF actual ON forecasts WHEN OLD.actual IS NULL AND NEW.actual IS NOT NULL BEGIN INSERT OR IGNORE INTO forecast_evaluations VALUES(NEW.id,CAST(strftime('%s','now') AS INTEGER)); END;
 CREATE TRIGGER IF NOT EXISTS record_risk_evaluation AFTER UPDATE OF outcome ON forecast_risk WHEN OLD.outcome IS NULL AND NEW.outcome IS NOT NULL BEGIN INSERT OR IGNORE INTO risk_evaluations VALUES(NEW.forecast,CAST(strftime('%s','now') AS INTEGER)); END;''')
  c.execute('INSERT OR IGNORE INTO risk_evaluations SELECT forecast,? FROM forecast_risk WHERE outcome IS NOT NULL',(int(time.time()),))
  c.execute('INSERT OR IGNORE INTO forecast_evaluations SELECT id,? FROM forecasts WHERE actual IS NOT NULL',(int(time.time()),))
  for k,v in {'watchlist':['BTC','ETH','ADA'],'theme':'light','monitor':False,'threads':2,'auto_predict':False,'refresh_seconds':300,'intelligence_monitor':False,'pause_on_battery':True,'min_free_ram_mb':0,'browser_notifications':False,'inference_device':'cpu'}.items(): c.execute('INSERT OR IGNORE INTO config VALUES(?,?)',(k,json.dumps(v)))
def log(category,message):
 with db() as c:c.execute('INSERT INTO logs(t,category,message) VALUES(?,?,?)',(int(time.time()),category,message[:400]))
def config():
 with db() as c:return {r['k']:json.loads(r['v']) for r in c.execute('SELECT * FROM config')}
def check(asset,step):
 if asset not in ASSETS or step not in INTERVALS:raise HTTPException(400,'Unsupported asset or candle interval')
def candle_rows(asset,step):
 with db() as c:return [dict(r) for r in c.execute('SELECT * FROM candles WHERE asset=? AND step=? ORDER BY t',(asset,step))]
def collect(asset,step,batches=1,end=None):
 check(asset,step); now=int(time.time()); end=(end or now)//step*step
 if step==14400:
  # Coinbase supports 1h, not native 4h. Aggregate only four complete aligned hourly bars.
  collect(asset,3600,batches*4,end=end);start=end-299*batches*step;groups={}
  for r in candle_rows(asset,3600):
   if start<=r['t']<end:groups.setdefault(r['t']//step*step,[]).append(r)
  rows=[]
  for t,rs in groups.items():
   if len(rs)!=4 or [r['t'] for r in rs]!=list(range(t,t+step,3600)):continue
   rows.append((asset,step,t,rs[0]['o'],max(r['h'] for r in rs),min(r['l'] for r in rs),rs[-1]['c'],sum(r['v'] for r in rs)))
  with db() as c:c.executemany('INSERT INTO candles VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(asset,step,t) DO UPDATE SET o=excluded.o,h=excluded.h,l=excluded.l,c=excluded.c,v=excluded.v',rows)
  log('Data Collection',f'{asset}: aggregated {len(rows)} complete four-hour candles');return len(rows)
 count=0
 for _ in range(batches):
  start=end-299*step
  iso=lambda t:datetime.fromtimestamp(t,timezone.utc).isoformat()
  r=httpx.get(f'https://api.exchange.coinbase.com/products/{asset}-USD/candles',params={'granularity':step,'start':iso(start),'end':iso(end)},timeout=15);r.raise_for_status()
  rows=[]
  for t,l,h,o,c,v in r.json():
   if start<=t<end and t+step<=now and t%step==0 and all(math.isfinite(x) for x in [l,h,o,c,v]) and 0<l<=min(o,c)<=max(o,c)<=h and v>=0:rows.append((asset,step,t,o,h,l,c,v))
  with db() as conn:conn.executemany('INSERT INTO candles VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(asset,step,t) DO UPDATE SET o=excluded.o,h=excluded.h,l=excluded.l,c=excluded.c,v=excluded.v',rows)
  count+=len(rows);end=start
  if batches>1:time.sleep(.35)
 log('Data Collection',f'{asset} {step}s: received {count} completed candles from Coinbase');return count

def evaluate():
 with db() as c:
  cur=c.execute('''UPDATE forecasts SET actual=(SELECT c FROM candles WHERE asset=forecasts.asset AND step=forecasts.step AND t=forecasts.target-forecasts.step) WHERE actual IS NULL AND target<=? AND EXISTS(SELECT 1 FROM candles WHERE asset=forecasts.asset AND step=forecasts.step AND t=forecasts.target-forecasts.step)''',(int(time.time()),));count=cur.rowcount
  for r in c.execute('SELECT f.*,k.details FROM forecasts f JOIN forecast_risk k ON f.id=k.forecast WHERE k.outcome IS NULL AND f.target<=?',(int(time.time()),)).fetchall():
   risk=json.loads(r['details']);future=[dict(z) for z in c.execute('SELECT * FROM candles WHERE asset=? AND step=? AND t>=? AND t<? ORDER BY t',(r['asset'],r['step'],r['origin'],r['target']))]
   if [z['t'] for z in future]!=list(range(r['origin'],r['target'],r['step'])):continue
   c.execute('UPDATE forecast_risk SET outcome=? WHERE forecast=?',(financial.barrier_outcome(future,r['reference'],risk['up'],risk['down']),r['id']))
  return count

def monitor(stop):
 while not stop.wait(60):
  cfg=config()
  if not cfg['monitor']:continue
  try:cycle(stop)
  except Exception as e:log('Errors',f'Monitor: {e}')
  if stop.wait(max(0,cfg['refresh_seconds']-60)):return

def cycle(stop=None):
 cfg=config()
 with db() as c: active=[dict(r) for r in c.execute('SELECT m.* FROM models m JOIN deployments d ON d.model=m.id WHERE d.enabled=1')]
 with db() as c: alert_assets=[r[0] for r in c.execute('SELECT DISTINCT asset FROM alerts WHERE triggered IS NULL')]
 pairs={(a,3600) for a in cfg['watchlist']+alert_assets}|{(m['asset'],m['step']) for m in active}
 def required(m):
  spec=json.loads(m['metrics']).get('feature_spec',{});pairs.update((x['asset'],x['step']) for x in spec.get('context',[]))
  if m['kind']=='hybrid':
   with db() as c:members=c.execute('SELECT first,second FROM hybrid_members WHERE model=?',(m['id'],)).fetchone();children=[c.execute('SELECT * FROM models WHERE id=?',(mid,)).fetchone() for mid in members] if members else []
   for child in children:
    if child:required(child)
 for m in active:required(m)
 for asset,step in sorted(pairs):
  if stop and stop.is_set():return
  try:
   with db() as c:last=c.execute('SELECT MAX(t) FROM candles WHERE asset=? AND step=?',(asset,step)).fetchone()[0]
   if last is None or last+step<int(time.time())//step*step:collect(asset,step)
  except Exception as e:log('Errors',f'Collector {asset}: {e}')
 evaluate();check_alerts()
 # Repair a bounded number of overdue outcomes, including inactive models. Rate-limited per target.
 with db() as c:
  overdue=[dict(r) for r in c.execute('SELECT DISTINCT f.asset,f.step,f.origin,f.target FROM forecasts f LEFT JOIN forecast_risk k ON k.forecast=f.id WHERE (f.actual IS NULL OR (k.forecast IS NOT NULL AND k.outcome IS NULL)) AND f.target<=? ORDER BY f.target',(int(time.time()),))]
 now=int(time.time());attempted=0
 for f in overdue:
  if stop and stop.is_set():return
  key=(f['asset'],f['step'],f['target']);now=int(time.time())
  if now-REPAIR_ATTEMPTS.get(key,0)<1800:continue
  REPAIR_ATTEMPTS[key]=now;attempted+=1
  try:collect(f['asset'],f['step'],batches=max(1,min(10,math.ceil((f['target']-f['origin'])/f['step']/299))),end=f['target'])
  except Exception as e:log('Errors',f'Outcome recovery {key}: {type(e).__name__}')
  if attempted>=5:break
 if attempted:evaluate()
 if cfg.get('intelligence_monitor'):
  schedules={'sentiment':3600,'macro':3600,'derivatives':900,'news':1800,'onchain':86400,'institutional':86400,'global':900}
  for feed,seconds in schedules.items():
   if stop and stop.is_set():return
   if feed=='macro' and not provider_key('FRED_API_KEY') or feed=='institutional' and not provider_key('COINGLASS_API_KEY'):continue
   now=int(time.time())
   if now-FEED_ATTEMPTS.get(feed,0)<seconds:continue
   FEED_ATTEMPTS[feed]=now
   result=sentiment() if feed=='sentiment' else global_market() if feed=='global' else intelligence(feed)
   if result.get('error'):log('Errors',f'{feed}: {result["error"]}')
 if cfg['auto_predict']:
  for m in active:
   if stop and stop.is_set():return
   try:predict(Predict(model=m['id']))
   except Exception as e:log('Errors',f'Prediction {m["id"]}: {e}')
 lifecycle.run_policies(sys.modules[__name__])
 if not (stop and stop.is_set()):maintenance.run_retrain(sys.modules[__name__])
 refresh_signals()
 release15.deliver(sys.modules[__name__])
@asynccontextmanager
async def lifespan(app):
 init();maintenance.recover_interrupted(sys.modules[__name__]);stop=threading.Event();threading.Thread(target=monitor,args=(stop,),daemon=True).start();yield;stop.set()
app=FastAPI(title='Crypto Lab v1.7',lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=['localhost','127.0.0.1','[::1]','testserver'])
app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
@app.get('/')
def home():return FileResponse(ROOT/'static/index.html')
def storage_size():
 size=0
 for p in DATA.rglob('*'):
  try:
   if p.is_file() and not p.is_symlink():size+=p.stat().st_size
  except OSError:pass
 return size
@app.get('/api/state')
def state():
 with db() as c:
  return {'assets':ASSET_CATALOG,'settings':config(),'coverage':[dict(r) for r in c.execute('SELECT asset,step,COUNT(*) count,MIN(t) first,MAX(t) last FROM candles GROUP BY asset,step')],'models':[dict(r)|{'metrics':json.loads(r['metrics'])} for r in c.execute('SELECT * FROM models')],'forecasts':[dict(r) for r in c.execute('SELECT forecasts.*,intervals.low,intervals.high,forecast_risk.details risk_details,forecast_risk.outcome risk_outcome FROM forecasts LEFT JOIN intervals ON intervals.forecast=forecasts.id LEFT JOIN forecast_risk ON forecast_risk.forecast=forecasts.id ORDER BY issued DESC LIMIT 500')],'deployments':[r[0] for r in c.execute('SELECT model FROM deployments WHERE enabled=1')],'alerts':[dict(r) for r in c.execute('SELECT * FROM alerts ORDER BY id DESC')],'ai_alerts':[dict(r) for r in c.execute('SELECT * FROM ai_alerts ORDER BY id DESC')], 'quotes':[dict(r) for r in c.execute('SELECT a.asset,a.c price,a.t+3600 marked_at FROM candles a JOIN (SELECT asset,MAX(t) t FROM candles WHERE step=3600 GROUP BY asset) b ON a.asset=b.asset AND a.t=b.t WHERE a.step=3600')],'experiments':[dict(r)|{'metrics':json.loads(r['metrics'])} for r in c.execute('SELECT * FROM experiments ORDER BY id DESC LIMIT 100')],'storage_bytes':storage_size(),'logs':[dict(r) for r in c.execute('SELECT * FROM logs ORDER BY id DESC LIMIT 100')]}
class Settings(BaseModel):
 watchlist:list[str];theme:str='light';monitor:bool=False;threads:int=Field(2,ge=1,le=16);auto_predict:bool=False;refresh_seconds:int=Field(300,ge=60,le=3600);intelligence_monitor:bool=False;pause_on_battery:bool=True;min_free_ram_mb:int=Field(0,ge=0,le=65536);browser_notifications:bool=False;inference_device:str='cpu'
@app.put('/api/settings')
def settings(body:Settings):
 if not body.watchlist or not set(body.watchlist)<=ASSETS or body.theme not in ('light','dark') or body.inference_device not in ('cpu','cuda'):raise HTTPException(400,'Invalid settings')
 with db() as c:
  for k,v in body.model_dump().items():c.execute('INSERT OR REPLACE INTO config VALUES(?,?)',(k,json.dumps(v)))
 return config()
@app.get('/api/market/{asset}')
def market(asset:str,step:int=3600,limit:int=300,refresh:bool=True):
 check(asset,step);error=None
 if not 1<=limit<=3000:raise HTTPException(400,"Limit must be 1–3000")
 if refresh:
  try:collect(asset,step)
  except Exception as e:error=str(e);log('Errors',f'Market {asset}: {e}')
 with db() as c:rows=[dict(r) for r in c.execute("SELECT * FROM candles WHERE asset=? AND step=? AND t+step<=? ORDER BY t DESC LIMIT ?",(asset,step,int(time.time()),limit))][::-1]
 return {'asset':asset,'step':step,'candles':rows,'source':'Coinbase Exchange USD','error':error,'cached':bool(error) or not refresh}
class Collect(BaseModel):
 asset:str='BTC';step:int=3600;batches:int=Field(1,ge=1,le=10);latest:bool=False;end:int|None=None
@app.post('/api/collect')
def download(b:Collect):
 try:
  check(b.asset,b.step);rows=candle_rows(b.asset,b.step);end=b.end if b.end is not None else rows[0]['t'] if rows and not b.latest else None
  if end is not None and (end<1262304000 or end>time.time()+60):raise HTTPException(400,'Historical end timestamp must be between 2010 and now')
  return {'received':collect(b.asset,b.step,b.batches,end=end),'evaluated':evaluate()}
 except HTTPException:raise
 except Exception as e:log('Errors',str(e));raise HTTPException(502,str(e))
@app.post('/api/evaluate')
def eval_api():return {'evaluated':evaluate()}
@app.get('/api/global')
def global_market():
 try:
  headers={};key=provider_key('COINGECKO_API_KEY');
  if key:headers['x-cg-demo-api-key']=key
  r=httpx.get('https://api.coingecko.com/api/v3/global',headers=headers,timeout=8);r.raise_for_status();d=r.json()['data'];result={'cap':d['total_market_cap']['usd'],'dominance':d['market_cap_percentage']['btc'],'volume':d.get('total_volume',{}).get('usd'),'error':None}
  store_snapshot('global',result);return result
 except Exception as e:return {'cap':None,'dominance':None,'volume':None,'error':type(e).__name__+': CoinGecko request failed'}
class Train(BaseModel):
 asset:str='BTC';step:int=3600;horizon:int=Field(1,ge=1,le=30);kind:str='ridge';cutoff:int;start:int=0;profile:str='technical';feeds:list[str]=Field(default_factory=list);cross:bool=False;profit_barrier:float=Field(.03,gt=0,le=2,allow_inf_nan=False);loss_barrier:float=Field(.02,gt=0,lt=1,allow_inf_nan=False)
@app.post('/api/train')
def train(b:Train):
 check(b.asset,b.step)
 if b.kind not in ('ridge','hist','xgboost','forest','lightgbm','financial'):raise HTTPException(400,'Unknown model')
 if b.start<0 or b.cutoff<=b.start or b.cutoff>time.time()+60:raise HTTPException(400,'Training cutoff must be in the past and after the start date')
 operations.resource_guard(sys.modules[__name__],training=True)
 if not LOCK.acquire(False,kind='Training',asset=b.asset,algorithm=b.kind):raise HTTPException(409,'Another model job is running')
 try:
  import uuid,joblib,numpy as np
  from threadpoolctl import threadpool_limits
  from sklearn.linear_model import Ridge
  from sklearn.ensemble import HistGradientBoostingRegressor,RandomForestRegressor
  from sklearn.pipeline import make_pipeline
  from sklearn.preprocessing import StandardScaler
  LOCK.phase('Preparing training data')
  rows=[r for r in candle_rows(b.asset,b.step) if r['t']>=b.start and r['t']+b.step<=min(b.cutoff,time.time())]
  try:builder=financial.FeatureBuilder(sys.modules[__name__],b.asset,b.step,b.profile,b.feeds,b.cross)
  except ValueError as e:raise HTTPException(400,str(e))
  X,y,idx=financial.samples(rows,b.horizon,builder);split=int(len(y)*.8)
  if len(y)<120:raise HTTPException(400,'Need at least 120 valid labelled examples with all selected features available; collect more data')
  mask=idx<idx[split]-b.horizon
  if mask.sum()<60:raise HTTPException(400,'Insufficient purged training observations')
  LOCK.phase('Fitting model and validating')
  if b.kind=='financial':
   labels=np.asarray([financial.barrier_outcome(rows[i+1:i+b.horizon+1],rows[i]['c'],b.profit_barrier,b.loss_barrier) for i in idx]);train_idx=np.flatnonzero(mask);test_idx=np.arange(split,len(y))
   try:m,financial_metrics=financial.fit_bundle(X,y,labels,train_idx,test_idx,config()['threads'],b.profit_barrier,b.loss_barrier)
   except ValueError as e:raise HTTPException(400,str(e))
  elif b.kind=='ridge':m=make_pipeline(StandardScaler(),Ridge(alpha=1))
  elif b.kind=='hist':m=HistGradientBoostingRegressor(max_iter=80,max_leaf_nodes=15,random_state=42)
  elif b.kind=='forest':m=RandomForestRegressor(n_estimators=100,max_depth=6,n_jobs=config()['threads'],random_state=42)
  elif b.kind=='lightgbm':
   from lightgbm import LGBMRegressor
   m=LGBMRegressor(n_estimators=100,max_depth=4,n_jobs=config()['threads'],random_state=42,verbosity=-1)
  else:
   from xgboost import XGBRegressor
   m=XGBRegressor(n_estimators=100,max_depth=3,n_jobs=config()['threads'],random_state=42)
  if b.kind=='financial':metrics=financial_metrics;mae=metrics['mae_return'];baseline=metrics['baseline_mae_return']
  else:
   with threadpool_limits(limits=config()['threads']):m.fit(X[mask],y[mask]);p=m.predict(X[split:])
   mae=float(np.mean(abs(p-y[split:])));baseline=float(np.mean(abs(y[split:])));metrics={'mae_return':mae,'baseline_mae_return':baseline}
  metrics.update(test_count=len(y)-split,train_count=int(mask.sum()),beats_baseline=mae<baseline,training_start=rows[0]['t'],training_end=rows[-1]['t']+b.step,feature_spec=builder.spec,feature_count=X.shape[1])
  LOCK.phase('Saving model')
  mid=uuid.uuid4().hex; (DATA/'models').mkdir(exist_ok=True);joblib.dump(m,DATA/'models'/f'{mid}.joblib')
  with db() as c:c.execute('INSERT INTO models VALUES(?,?,?,?,?,?,?)',(mid,b.asset,b.step,b.horizon,b.kind,b.cutoff,json.dumps(metrics)))
  log('Training Jobs',f'{b.kind} {b.asset} saved: {mid}');return {'id':mid,'metrics':metrics}
 except HTTPException:raise
 except Exception as e:log('Errors',str(e));raise HTTPException(500,str(e))
 finally:LOCK.release()
def model_price(m,rows):
 kind=m['kind'];bounds=None;risk=None
 if kind=='hybrid':
  with db() as c:
   members=c.execute('SELECT * FROM hybrid_members WHERE model=?',(m['id'],)).fetchone()
   if not members:raise HTTPException(409,'Hybrid components missing')
   first=c.execute('SELECT * FROM models WHERE id=?',(members['first'],)).fetchone();second=c.execute('SELECT * FROM models WHERE id=?',(members['second'],)).fetchone()
  a,_,_=model_price(first,rows);b,_,_=model_price(second,rows);price=members['weight']*a+(1-members['weight'])*b
 elif kind in FOUNDATION:
  from extensions import chronos_price,foundation_price
  meta=json.loads(m['metrics']);checkpoint=meta.get('checkpoint')
  try:
   if kind=='chronos2' and not checkpoint:low,price,high=chronos_price(rows,m['horizon'],config()['threads'])
   elif checkpoint:low,price,high=foundation_price(kind,rows,m['horizon'],config()['threads'],checkpoint,device=config().get('inference_device','cpu'))
   else:raise RuntimeError('Download and register the checkpoint first')
  except Exception as e:raise HTTPException(503,f'Optional model unavailable: {e}')
  if not (0<low<=price<=high and all(math.isfinite(x) for x in (low,price,high))):raise HTTPException(422,'Invalid quantiles')
  bounds=(low,high)
 else:
  import joblib,numpy as np
  from engine import vector
  from threadpoolctl import threadpool_limits
  meta=json.loads(m['metrics']);spec=meta.get('feature_spec');features=vector(rows[-25:])
  if spec:
   builder=financial.FeatureBuilder(sys.modules[__name__],m['asset'],m['step'],spec['profile'],spec['feeds'],spec['cross']);features=builder.at(rows[-25:])
   if features is None:raise HTTPException(409,'Required point-in-time feature data is missing or stale; refresh all selected inputs')
  X=np.asarray([features]);model=joblib.load(DATA/'models'/f'{m["id"]}.joblib')
  with threadpool_limits(limits=config()['threads']):
   if kind=='financial':price,bounds,risk=financial.bundle_predict(model,X,rows[-1]['c'])
   else:price=rows[-1]['c']*(1+float(model.predict(X)[0]))
 if not math.isfinite(price) or price<=0:raise HTTPException(422,'Invalid forecast')
 return price,bounds,risk

class Predict(BaseModel):
 model:str
@app.post('/api/predict')
def predict(b:Predict):
 with db() as c:m=c.execute('SELECT * FROM models WHERE id=?',(b.model,)).fetchone()
 if not m:raise HTTPException(404,'Model not found')
 operations.resource_guard(sys.modules[__name__])
 if not LOCK.acquire(False,kind='Prediction',asset=m['asset'],model=b.model,algorithm=m['kind']):raise HTTPException(409,'Another model job is running')
 try:
  LOCK.phase('Preparing forecast inputs')
  rows=candle_rows(m['asset'],m['step'])[-25:];step=m['step'];now=int(time.time())
  if m['kind'] in FOUNDATION or m['kind']=='hybrid':
   allrows=candle_rows(m['asset'],step)[-256:];rows=allrows[-25:]
   for i in range(len(allrows)-1,0,-1):
    if allrows[i]['t']-allrows[i-1]['t']!=step:allrows=allrows[i:];break
   rows=allrows
  if len(rows)<25 or any(b['t']-a['t']!=step for a,b in zip(rows,rows[1:])):raise HTTPException(400,'Need 25 consecutive completed candles')
  origin=rows[-1]['t']+step;target=origin+step*m['horizon']
  if origin<m['cutoff'] or origin!=now//step*step or target<=now:raise HTTPException(400,'Refresh data: forecast must be after training cutoff and target in future')
  with db() as c: existing=c.execute('SELECT predicted FROM forecasts WHERE model=? AND asset=? AND step=? AND target=?',(m['id'],m['asset'],step,target)).fetchone()
  if existing:return {'target':target,'predicted':existing[0],'existing':True}
  LOCK.phase('Running inference')
  price,bounds,risk=model_price(m,rows)
  now=int(time.time())
  if now>=target:raise HTTPException(409,'Inference finished after target; forecast not recorded')
  LOCK.phase('Validating and recording forecast')
  if risk:risk=release15.apply(sys.modules[__name__],m['id'],risk,now)
  if not math.isfinite(price) or price<=0:raise HTTPException(422,'Invalid forecast')
  with db() as c:
   c.execute('INSERT OR IGNORE INTO forecasts(model,asset,step,issued,origin,target,reference,predicted) VALUES(?,?,?,?,?,?,?,?)',(m['id'],m['asset'],step,now,origin,target,rows[-1]['c'],price))
   if bounds:c.execute('INSERT OR IGNORE INTO intervals SELECT id,?,? FROM forecasts WHERE model=? AND asset=? AND step=? AND target=?',(*bounds,m['id'],m['asset'],step,target))
   if risk:c.execute('INSERT OR IGNORE INTO forecast_risk SELECT id,?,NULL FROM forecasts WHERE model=? AND asset=? AND step=? AND target=?',(json.dumps(risk),m['id'],m['asset'],step,target))
   price=c.execute('SELECT predicted FROM forecasts WHERE model=? AND asset=? AND step=? AND target=?',(m['id'],m['asset'],step,target)).fetchone()[0]
  log('Prediction Jobs',f'{m["asset"]}: forecast recorded (experimental)');return {'target':target,'predicted':price}
 finally:LOCK.release()

class Deployment(BaseModel):
 model:str;enabled:bool
@app.put('/api/deployment')
def deployment(b:Deployment):
 with db() as c:
  if not c.execute('SELECT 1 FROM models WHERE id=?',(b.model,)).fetchone():raise HTTPException(404,'Model not found')
  c.execute('INSERT OR REPLACE INTO deployments VALUES(?,?)',(b.model,int(b.enabled)))
 return {'enabled':b.enabled}

class Pretrained(BaseModel):
 asset:str='BTC';step:int=3600;horizon:int=Field(1,ge=1,le=30);kind:str='chronos2'
@app.post('/api/pretrained')
def pretrained(b:Pretrained):
 import uuid
 check(b.asset,b.step)
 if b.kind not in REPOS:raise HTTPException(400,'Unsupported pretrained model')
 meta=checkpoint_info(b.kind)
 if b.kind!='chronos2' and not meta:raise HTTPException(409,'Download the checkpoint before registration')
 mid=uuid.uuid4().hex
 with db() as c:c.execute('INSERT INTO models VALUES(?,?,?,?,?,?,?)',(mid,b.asset,b.step,b.horizon,b.kind,0,json.dumps({'status':'zero-shot; not benchmarked'}|meta)))
 return {'id':mid}

@app.get('/api/quality')
def quality():
 out=[]
 with db() as c:
  for r in c.execute('SELECT asset,step,COUNT(*) n,MIN(t) first,MAX(t) last FROM candles GROUP BY asset,step'):
   d=dict(r);d['missing']=(d['last']-d['first'])//d['step']+1-d['n'];out.append(d)
 return out

@app.get('/api/technical/{asset}')
def technical(asset:str,step:int=3600):
 check(asset,step);rows=candle_rows(asset,step)[-100:]
 if len(rows)<25:raise HTTPException(400,'Collect at least 25 candles first')
 p=[r['c'] for r in rows];w=p[-15:];d=[b-a for a,b in zip(w,w[1:])];gain=sum(max(x,0) for x in d);loss=sum(max(-x,0) for x in d)
 return {'close':p[-1],'sma20':sum(p[-20:])/20,'rsi14_simple':100*gain/(gain+loss) if gain+loss else 50,'return_24_candles':p[-1]/p[-25]-1,'last_close':rows[-1]['t']+step,'consecutive':all(b['t']-a['t']==step for a,b in zip(rows,rows[1:]))}

class Alert(BaseModel):
 asset:str;threshold:float=Field(gt=0,allow_inf_nan=False);direction:str
@app.post('/api/alerts')
def add_alert(b:Alert):
 check(b.asset,3600)
 if b.direction not in ('above','below'):raise HTTPException(400,'Invalid direction')
 with db() as c:c.execute('INSERT INTO alerts(asset,threshold,direction) VALUES(?,?,?)',(b.asset,b.threshold,b.direction))
 return {'ok':True}
@app.delete('/api/alerts/{aid}')
def remove_alert(aid:int):
 with db() as c:c.execute('DELETE FROM alerts WHERE id=?',(aid,))
 return {'ok':True}
def check_alerts():
 with db() as c:
  for a in c.execute('SELECT * FROM alerts WHERE triggered IS NULL').fetchall():
   r=c.execute('SELECT c,t FROM candles WHERE asset=? AND step=3600 ORDER BY t DESC LIMIT 1',(a['asset'],)).fetchone()
   if not r or r['t']+3600!=int(time.time())//3600*3600:continue
   if (r['c']>=a['threshold'] if a['direction']=='above' else r['c']<=a['threshold']):c.execute('UPDATE alerts SET triggered=?,price=? WHERE id=?',(int(time.time()),r['c'],a['id']))
@app.post('/api/alerts/check')
def alert_check():check_alerts();return {'ok':True}

@app.get('/api/sentiment')
def sentiment():
 try:
  r=httpx.get('https://api.alternative.me/fng/?limit=30',timeout=10);r.raise_for_status();data=r.json()['data'];store_snapshot('sentiment',data);return {'data':data,'error':None}
 except Exception as e:return {'data':[],'error':str(e)}

@app.get('/api/accuracy')
def accuracy():
 with db() as c:rows=[dict(r) for r in c.execute('SELECT f.*,i.low,i.high FROM forecasts f LEFT JOIN intervals i ON i.forecast=f.id WHERE actual IS NOT NULL')]
 groups={}
 for r in rows:groups.setdefault((r['model'],r['asset'],r['step'],r['target']-r['origin']),[]).append(r)
 result=[]
 for (mid,asset,step,horizon),rs in groups.items():
  n=len(rs);mae=sum(abs(r['predicted']-r['actual'])/r['reference'] for r in rs)/n;base=sum(abs(r['reference']-r['actual'])/r['reference'] for r in rs)/n;bounds=[r for r in rs if r['low'] is not None]
  result.append({'model':mid,'asset':asset,'step':step,'horizon_seconds':horizon,'count':n,'mae_return':mae,'baseline_mae_return':base,'directional_accuracy':sum((r['predicted']>r['reference'])==(r['actual']>r['reference']) and (r['predicted']<r['reference'])==(r['actual']<r['reference']) for r in rs)/n,'coverage':sum(r['low']<=r['actual']<=r['high'] for r in bounds)/len(bounds) if bounds else None,'interval_count':len(bounds)})
 return result

class Backtest(BaseModel):
 model:str;fee_bps:float=Field(20,ge=0,le=500,allow_inf_nan=False);slippage_bps:float=Field(5,ge=0,le=500,allow_inf_nan=False);min_return:float=Field(0.005,ge=0,le=1,allow_inf_nan=False);allocation:float=Field(1,gt=0,le=1,allow_inf_nan=False);stop_loss:float=Field(0,ge=0,lt=1,allow_inf_nan=False);take_profit:float=Field(0,ge=0,le=2,allow_inf_nan=False);spread_bps:float=Field(0,ge=0,le=500,allow_inf_nan=False);impact_bps:float=Field(0,ge=0,le=500,allow_inf_nan=False);capital_usd:float=Field(10000,gt=0,le=1e9,allow_inf_nan=False)
@app.post('/api/backtest')
def backtest(b:Backtest):
 """Frozen custom model, strictly after cutoff, non-overlapping long/flat trades."""
 with db() as c:m=c.execute('SELECT * FROM models WHERE id=?',(b.model,)).fetchone()
 if not m:raise HTTPException(404,'Unknown model')
 if m['kind'] in FOUNDATION or m['kind']=='hybrid':raise HTTPException(400,'Use prospective live comparisons for foundation/hybrid models')
 if not LOCK.acquire(False,kind='Backtesting',asset=m['asset'],model=b.model,algorithm=m['kind']):raise HTTPException(409,'Another model job is running')
 try:
  import joblib,numpy as np
  from threadpoolctl import threadpool_limits
  from engine import vector
  rows=candle_rows(m['asset'],m['step'])[-10000:];h=m['horizon'];step=m['step'];model=joblib.load(DATA/'models'/f'{m["id"]}.joblib');X=[];samples=[]
  spec=json.loads(m['metrics']).get('feature_spec');builder=financial.FeatureBuilder(sys.modules[__name__],m['asset'],step,spec['profile'],spec['feeds'],spec['cross']) if spec else None
  for i in range(24,len(rows)-h):
   w=rows[i-24:i+1+h];origin=rows[i]['t']+step
   if origin<=m['cutoff'] or any(z['t']-a['t']!=step for a,z in zip(w,w[1:])):continue
   v=builder.at(rows[i-24:i+1]) if builder else vector(rows[i-24:i+1])
   if v is None:continue
   X.append(v);samples.append((i,origin,rows[i]['c'],rows[i+h]['c']))
  if not X:raise HTTPException(400,'No complete post-cutoff observations. Collect newer candles.')
  with threadpool_limits(limits=config()['threads']):
   pred=np.sort(np.column_stack([q.predict(np.asarray(X)) for q in model['quantiles']]),axis=1)[:,1] if m['kind']=='financial' else model.predict(np.asarray(X))
  trades=[];equity=peak=intrapeak=1.;drawdown=intrabar=0.;next_index=0;fee=b.fee_bps/10000;slip=b.slippage_bps/10000;errs=[];baseline=[]
  for p,(i,t,entry,exit) in zip(pred,samples):
   actual=exit/entry-1;errs.append(abs(float(p)-actual));baseline.append(abs(actual))
   if i<next_index or p<=b.min_return:continue
   effective=execution.cost_fraction(slip,b.spread_bps,b.impact_bps,equity*b.allocation*b.capital_usd,rows[i]['c']*rows[i]['v'])
   if effective is None:continue
   fill=rows[i+1]['o']*(1+effective);cost=fill*(1+fee);future=rows[i+1:i+h+1];j,exit_price,reason=execution.exit_trade(future,fill,b.stop_loss,b.take_profit);sell=exit_price*(1-effective);net=sell*(1-fee)/cost-1;invested=equity*b.allocation;cash=equity-invested
   for r in future[:j+1]:
    # Use the entire final OHLC bar for a conservative upper bound on intrabar drawdown, not an exact path.
    intrapeak=max(intrapeak,cash+invested*r['h']*(1-effective)*(1-fee)/cost);intrabar=max(intrabar,1-(cash+invested*r['l']*(1-effective)*(1-fee)/cost)/intrapeak)
   equity=cash+invested*(1+net);peak=max(peak,equity);intrapeak=max(intrapeak,equity);drawdown=max(drawdown,1-equity/peak);next_index=i+j+1
   trades.append({'origin':t,'target':t+(j+1)*step,'entry':fill,'exit':sell,'net':net,'equity':equity,'exit_reason':reason,'estimated_cost_bps':effective*10000,'allocation':b.allocation})
  buyhold=rows[samples[-1][0]+h]['c']*(1-slip)*(1-fee)/(rows[samples[0][0]+1]['o']*(1+slip)*(1+fee))-1
  result={'samples':len(samples),'mae_return':sum(errs)/len(errs),'baseline_mae_return':sum(baseline)/len(baseline),'net_return':equity-1,'buy_hold_return':buyhold,'closed_trade_drawdown':drawdown,'conservative_intrabar_drawdown':intrabar,'win_rate':sum(t['net']>0 for t in trades)/len(trades) if trades else None,'trade_count':len(trades),'trades':trades[-100:],'fee_bps_per_side':b.fee_bps,'slippage_bps_per_side':b.slippage_bps,'spread_bps':b.spread_bps,'impact_bps':b.impact_bps,'capital_usd':b.capital_usd,'cost_note':'Buy-and-hold comparator uses fixed fees and slippage only; strategy adds estimated spread and impact when enabled.','min_return':b.min_return,'allocation':b.allocation,'stop_loss':b.stop_loss,'take_profit':b.take_profit,'asset':m['asset'],'cutoff':m['cutoff'],'first_origin':samples[0][1],'last_target':samples[-1][1]+h*step}
  with db() as c:c.execute('INSERT INTO experiments(t,model,metrics) VALUES(?,?,?)',(int(time.time()),b.model,json.dumps(result)))
  return result
 finally:LOCK.release()

@app.get('/api/intelligence/{feed}')
def intelligence(feed:str):
 """Collect observed snapshots; optional feature builder uses recorded retrieval time."""
 if feed not in ('news','macro','derivatives','fundamentals','onchain','institutional'):raise HTTPException(404,'Unknown feed')
 try:
  if feed=='onchain':
   data=[]
   for a in ('btc','eth','ada'):
    try:
     r=httpx.get('https://community-api.coinmetrics.io/v4/timeseries/asset-metrics',params={'assets':a,'metrics':'AdrActCnt,TxCnt','frequency':'1d','start_time':datetime.fromtimestamp(time.time()-7*86400,timezone.utc).date().isoformat(),'page_size':50},timeout=15);r.raise_for_status();data.extend(r.json()['data'])
    except Exception as e:data.append({'asset':a,'error':type(e).__name__})
  elif feed=='institutional':
   key=provider_key('COINGLASS_API_KEY')
   if not key:return {'data':[],'error':'Configure optional COINGLASS_API_KEY (subscription may be required); Bitcoin ETF flow history','retrieved_at':int(time.time())}
   r=httpx.get('https://open-api-v4.coinglass.com/api/etf/bitcoin/flow-history',headers={'CG-API-KEY':key},timeout=15);r.raise_for_status();raw=r.json();data=raw.get('data')
   if not isinstance(data,list):raise ValueError('Unexpected ETF response')
   data=[{k:a.get(k) for k in ('timestamp','flow_usd','price_usd','etf_flows')} for a in sorted(data,key=lambda a:a.get('timestamp',0))[-30:]]
  elif feed=='news':
   r=httpx.get('https://api.gdeltproject.org/api/v2/doc/doc',params={'query':'(bitcoin OR ethereum OR cardano OR solana OR dogecoin OR avalanche OR chainlink OR polkadot OR litecoin OR cryptocurrency) sourcelang:english','mode':'artlist','format':'json','timespan':'2d','maxrecords':25,'sort':'DateDesc'},timeout=15);r.raise_for_status();data=[{k:a.get(k) for k in ('title','domain','url','seendate')} for a in r.json().get('articles',[])]
  elif feed=='derivatives':
   r=httpx.get('https://futures.kraken.com/derivatives/api/v3/tickers',timeout=15);r.raise_for_status();data=[{k:a.get(k) for k in ('symbol','markPrice','indexPrice','openInterest','fundingRate','volume24h')} for a in r.json()['tickers'] if a.get('symbol') in {'PF_'+('XBT' if a=='BTC' else a)+'USD' for a in ASSETS}]
  elif feed=='fundamentals':
   key=provider_key('COINGECKO_API_KEY');headers={'x-cg-demo-api-key':key} if key else {}
   r=httpx.get('https://api.coingecko.com/api/v3/coins/markets',params={'vs_currency':'usd','ids':','.join(v[1] for v in ASSET_CATALOG.values())},headers=headers,timeout=15);r.raise_for_status();data=[{k:a.get(k) for k in ('symbol','market_cap','circulating_supply','total_volume','last_updated')} for a in r.json()]
  else:
   key=provider_key('FRED_API_KEY')
   if not key:return {'data':[],'error':'Set FRED_API_KEY before server startup','retrieved_at':int(time.time())}
   data=[]
   for series in ('DFF','CPIAUCSL','UNRATE','DGS10','VIXCLS'):
    try:
     r=httpx.get('https://api.stlouisfed.org/fred/series/observations',params={'series_id':series,'api_key':key,'file_type':'json','sort_order':'desc','limit':10},timeout=8);r.raise_for_status();a=next(x for x in r.json()['observations'] if x['value']!='.');data.append({'series':series,'date':a['date'],'value':a['value']})
    except Exception as e:data.append({'series':series,'error':type(e).__name__})
  captured=int(time.time())
  store_snapshot(feed,data,captured)
  return {'data':data,'error':None,'retrieved_at':captured}
 except Exception as e:return {'data':[],'error':type(e).__name__+': provider request failed','retrieved_at':int(time.time())}

class Repair(BaseModel):
 forecast:int
@app.post('/api/repair')
def repair(b:Repair):
 with db() as c:f=c.execute('SELECT * FROM forecasts WHERE id=?',(b.forecast,)).fetchone()
 if not f:raise HTTPException(404,'Unknown forecast')
 if f['target']>int(time.time()):raise HTTPException(400,'Forecast has not matured')
 try:collect(f['asset'],f['step'],end=f['target']);return {'evaluated':evaluate()}
 except Exception as e:raise HTTPException(502,'Historical provider request failed') from e

# The original v1.1 records remain intact. Advanced tables are additive.
def refresh_signals():
 """Research-screening signals only; prospective non-overlapping results required."""
 now=int(time.time())
 with db() as c:
  pending=c.execute('SELECT f.*,m.kind FROM forecasts f JOIN models m ON f.model=m.id JOIN deployments d ON d.model=m.id AND d.enabled=1 WHERE f.actual IS NULL AND f.target>? AND NOT EXISTS(SELECT 1 FROM signals WHERE forecast=f.id) ORDER BY f.issued DESC LIMIT 500',(now,)).fetchall()
  for f in pending:
   hist=c.execute('SELECT f.* FROM forecasts f JOIN forecast_evaluations e ON e.forecast=f.id WHERE f.model=? AND f.actual IS NOT NULL AND f.target<=? AND e.evaluated<=? ORDER BY f.origin,f.target',(f['model'],f['issued'],f['issued'])).fetchall();usable=[];last=0
   for r in hist:
    if last<=r['origin']<=r['issued']<r['target']:usable.append(r);last=r['target']
   count=len(usable);err=sum(abs(r['predicted']-r['actual'])/r['reference'] for r in usable)/count if count else None;base=sum(abs(r['reference']-r['actual'])/r['reference'] for r in usable)/count if count else None
   predicted=f['predicted']/f['reference']-1
   # A fixed screening rule, not statistical proof or a trade recommendation.
   gate=count>=30 and err is not None and base is not None and err<base
   status='Research candidate' if gate and predicted>.01 else 'Monitor' if gate else 'Insufficient evidence'
   riskrow=c.execute('SELECT details FROM forecast_risk WHERE forecast=?',(f['id'],)).fetchone();risk=json.loads(riskrow[0]) if riskrow else None
   if risk:
    kr=[(json.loads(k['details']),k['outcome']) for h in usable for k in c.execute('SELECT k.details,k.outcome FROM forecast_risk k JOIN risk_evaluations e ON e.forecast=k.forecast WHERE k.forecast=? AND k.outcome IS NOT NULL AND e.evaluated<=?',(h['id'],f['issued']))]
    kr=[(p,y) for p,y in kr if p.get('calibrator')==risk.get('calibrator')]
    risk_beats_prior=len(kr)>=30 and sum(-math.log(max(1e-9,p['probabilities'].get(y,0))) for p,y in kr)<sum(-math.log(max(1e-9,p['prior'].get(y,0))) for p,y in kr)
    if not risk_beats_prior or risk['probabilities']['loss']>=.4 or risk['probabilities']['profit']<=.4:status='Monitor' if gate else status
   detail={'model':f['model'],'origin':f['origin'],'target':f['target'],'reference':f['reference'],'predicted':f['predicted'],'estimated_return':predicted,'nonoverlap_samples':count,'mae':err,'baseline_mae':base,'screening_passed':gate,'risk_probability':risk['probabilities']['loss'] if risk else None,'risk':risk,'note':'Screening only. Risk probabilities, when present, are experimental model estimates, not guaranteed or calibrated investment outcomes.'}
   c.execute('INSERT OR IGNORE INTO signals VALUES(?,?,?,?,?)',(f['id'],now,f['asset'],status,json.dumps(detail)))
   if status=='Research candidate':c.execute('UPDATE ai_alerts SET triggered=?,forecast=? WHERE asset=? AND triggered IS NULL AND min_return<=?',(now,f['id'],f['asset'],predicted))

def checkpoint_info(kind):
 with db() as c:r=c.execute('SELECT v FROM config WHERE k=?',('checkpoint:'+kind,)).fetchone()
 return json.loads(r[0]) if r else {}

class DownloadModel(BaseModel):
 kind:str;revision:str='main';confirm:bool=False
@app.get('/api/model-library')
def model_library():
 import importlib.util
 out=[]
 for kind,repo in REPOS.items():
  meta=checkpoint_info(kind);path=meta.get('checkpoint');mod='chronos' if kind=='chronos2' else 'timesfm3' if kind=='timesfm3' else 'timestral'
  out.append({'kind':kind,'repo':repo,'installed':bool(path and Path(path).exists()),'runtime':importlib.util.find_spec(mod) is not None,'revision':meta.get('revision'),'research_only':kind=='timesfm3'})
 return out
@app.post('/api/model-library/download')
def download_model(b:DownloadModel):
 if b.kind not in REPOS or not b.confirm:raise HTTPException(400,'Select known model and explicitly confirm download')
 if len(b.revision)>100 or not b.revision:raise HTTPException(400,'Invalid revision')
 if not LOCK.acquire(False,kind='Checkpoint download',algorithm=b.kind):raise HTTPException(409,'Another model job is running')
 try:
  from extensions import worker
  import shutil
  DATA.mkdir(exist_ok=True,parents=True)
  if shutil.disk_usage(DATA).free<3*1024**3:raise HTTPException(409,'At least 3 GB free disk recommended for model download')
  d=worker('download',{'kind':b.kind,'revision':b.revision,'cache':str((DATA/'checkpoints').resolve())},timeout=1800);meta={'checkpoint':d['path'],'revision':d['revision'],'repo':REPOS[b.kind]}
  with db() as c:
   c.execute('INSERT OR REPLACE INTO config VALUES(?,?)',('checkpoint:'+b.kind,json.dumps(meta)))
   for m in c.execute('SELECT id,metrics FROM models WHERE kind=?',(b.kind,)).fetchall():
    old=json.loads(m['metrics'])
    if old.get('revision')==meta['revision'] and old.get('repo')==meta['repo']:
     old['checkpoint']=meta['checkpoint'];c.execute('UPDATE models SET metrics=? WHERE id=?',(json.dumps(old),m['id']))
  log('System Events',f'Downloaded {b.kind} revision {d["revision"]}');return {'kind':b.kind,'revision':d['revision']}
 except HTTPException:raise
 except Exception as e:raise HTTPException(503,'Download failed: '+str(e))
 finally:LOCK.release()

@app.delete('/api/model-library/{kind}')
def remove_checkpoint(kind:str):
 if kind not in REPOS:raise HTTPException(400,'Unknown checkpoint')
 if not LOCK.acquire(False,kind='Checkpoint removal',algorithm=kind):raise HTTPException(409,'Another model job is running')
 try:
  meta=checkpoint_info(kind)
  if not meta:raise HTTPException(404,'No app-managed checkpoint')
  with db() as c:
   for m in c.execute('SELECT metrics FROM models'):
    if json.loads(m['metrics']).get('checkpoint')==meta['checkpoint']:raise HTTPException(409,'Checkpoint referenced by a registered model; retained for reproducibility')
  from huggingface_hub import scan_cache_dir
  cache=(DATA/'checkpoints').resolve();revision=meta['revision'];cache_info=scan_cache_dir(cache)
  # Only manage this application's cache, not the user's global Hugging Face cache.
  cache_info.delete_revisions(revision).execute()
  with db() as c:c.execute('DELETE FROM config WHERE k=?',('checkpoint:'+kind,))
  return {'removed':True}
 except HTTPException:raise
 except Exception as e:raise HTTPException(503,'Unable to remove app-managed checkpoint: '+type(e).__name__)
 finally:LOCK.release()

class FineTune(BaseModel):
 model:str;cutoff:int;steps:int=Field(20,ge=1,le=500);device:str='cpu';confirm:bool=False
@app.post('/api/finetune')
def finetune(b:FineTune):
 if not b.confirm or b.device not in ('cpu','cuda'):raise HTTPException(400,'Confirm resource-intensive training and select CPU or CUDA')
 operations.resource_guard(sys.modules[__name__],training=True)
 with db() as c:m=c.execute('SELECT * FROM models WHERE id=?',(b.model,)).fetchone()
 if not m or m['kind']!='chronos2':raise HTTPException(400,'Select a registered Chronos-2 model')
 if not LOCK.acquire(False,kind='Fine-tuning',asset=m['asset'],model=b.model,algorithm=m['kind']):raise HTTPException(409,'Another model job is running')
 try:
  from extensions import worker
  import tempfile,uuid
  cutoff=min(b.cutoff,int(time.time()));rows=[r for r in candle_rows(m['asset'],m['step']) if r['t']+m['step']<=cutoff][-5000:]
  for i in range(len(rows)-1,0,-1):
   if rows[i]['t']-rows[i-1]['t']!=m['step']:rows=rows[i:];break
  if len(rows)<max(200,m['horizon']+128):raise HTTPException(400,'At least 200 consecutive training candles required')
  checkpoint=json.loads(m['metrics']).get('checkpoint',REPOS['chronos2']);mid=uuid.uuid4().hex;output=(DATA/'finetuned'/mid).resolve()
  with tempfile.TemporaryDirectory() as work:
   LOCK.phase('Fine-tuning checkpoint')
   worker('finetune',{'kind':'chronos2','checkpoint':checkpoint,'horizon':m['horizon'],'threads':config()['threads'],'values':[r['c'] for r in rows],'steps':b.steps,'device':b.device,'workdir':work,'output':str(output)},timeout=7200)
  LOCK.phase('Saving fine-tuned model')
  metrics={'checkpoint':str(output),'source_model':b.model,'status':'fine-tuned; not validated','steps':b.steps,'train_count':len(rows)}
  with db() as c:c.execute('INSERT INTO models VALUES(?,?,?,?,?,?,?)',(mid,m['asset'],m['step'],m['horizon'],'chronos2_ft',cutoff,json.dumps(metrics)))
  log('Training Jobs',f'Chronos-2 fine-tuned {mid}');return {'id':mid}
 except HTTPException:raise
 except Exception as e:raise HTTPException(503,'Fine-tuning failed: '+str(e))
 finally:LOCK.release()

@app.get('/api/system/model-job')
def model_job():return LOCK.snapshot()

@app.get('/api/system/resources')
def resources():
 import shutil,platform
 d=shutil.disk_usage(DATA);out={'platform':platform.platform(),'cpu_count':os.cpu_count(),'disk_free':d.free,'model_busy':LOCK.locked()}
 try:
  import psutil
  mem=psutil.virtual_memory();out.update(ram_total=mem.total,ram_available=mem.available,cpu_percent=psutil.cpu_percent(interval=.1));bat=psutil.sensors_battery();out['battery']=None if bat is None else {'percent':bat.percent,'plugged':bat.power_plugged}
 except (ImportError,AttributeError,NotImplementedError,OSError):pass
 return out
@app.get('/api/snapshots')
def snapshots():
 with db() as c:return [dict(r) for r in c.execute('SELECT feed,COUNT(*) count,MAX(retrieved) last FROM snapshots GROUP BY feed')]

def store_snapshot(feed,data,stamp=None):
 with db() as c:c.execute('INSERT INTO snapshots(feed,retrieved,payload) VALUES(?,?,?)',(feed,stamp or int(time.time()),json.dumps(data,allow_nan=False)))

@app.get('/api/risk-accuracy')
def risk_accuracy():
 with db() as c:rows=[dict(r) for r in c.execute('SELECT f.model,f.origin,f.target,f.issued,k.details,k.outcome,e.evaluated FROM forecast_risk k JOIN forecasts f ON f.id=k.forecast LEFT JOIN risk_evaluations e ON e.forecast=f.id WHERE k.outcome IS NOT NULL')]
 for r in rows:r['evaluated']=r['evaluated'] or 0
 return model_validation.risk_scores(rows)

@app.get('/api/model-review')
def model_review():return operations.review_models(sys.modules[__name__])+lifecycle.policy_rows(sys.modules[__name__])+maintenance.retrain_rows(sys.modules[__name__])
class Retrain(BaseModel):
 model:str;cutoff:int;start:int|None=None
@app.post('/api/retrain')
def retrain(b:Retrain):
 with db() as c:m=c.execute('SELECT * FROM models WHERE id=?',(b.model,)).fetchone()
 if not m or m['kind'] in FOUNDATION|{'hybrid'}:raise HTTPException(400,'Select a saved custom model')
 meta=json.loads(m['metrics']);spec=meta.get('feature_spec',{});start=b.start if b.start is not None else meta.get('training_start',0)
 if b.cutoff<=m['cutoff']:raise HTTPException(400,'Retraining cutoff must extend the previous cutoff')
 return train(Train(asset=m['asset'],step=m['step'],horizon=m['horizon'],kind=m['kind'],cutoff=b.cutoff,start=start,profile=spec.get('profile','technical'),feeds=spec.get('feeds',[]),cross=spec.get('cross',False),profit_barrier=meta.get('profit_barrier',.03),loss_barrier=meta.get('loss_barrier',.02)))
@app.post('/api/calendar/import-bls')
def import_bls():
 url='https://www.bls.gov/schedule/news_release/bls.ics'
 try:r=httpx.get(url,headers={'User-Agent':'CryptoLab research calendar contact local-user'},timeout=20);r.raise_for_status();events=operations.parse_ics(r.text)
 except Exception as e:raise HTTPException(502,'BLS calendar unavailable: '+type(e).__name__)
 if not events:raise HTTPException(502,'No supported event times found; check BLS access and timezone support (tzdata on Windows)')
 count=0
 with db() as c:
  for event in events:
   if not c.execute('SELECT 1 FROM local_events WHERE title=? AND t=? AND source=?',(event['title'],event['t'],url)).fetchone():c.execute('INSERT INTO local_events(title,t,source) VALUES(?,?,?)',(event['title'],event['t'],url));count+=1
 return {'imported':count}
advanced.install(sys.modules[__name__])
lifecycle.install(sys.modules[__name__])
vintages.install(sys.modules[__name__])
maintenance.install(sys.modules[__name__])
intelligence_history.install(sys.modules[__name__])
model_validation.install(sys.modules[__name__])
release15.install(sys.modules[__name__])
