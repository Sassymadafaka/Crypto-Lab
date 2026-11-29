"""Additional local research, virtual trading and operational endpoints."""
import time, json, math, os, uuid, sqlite3, io, zipfile
import financial,operations
from datetime import datetime, timezone, timedelta
from pathlib import Path
from pydantic import BaseModel, Field
from fastapi import HTTPException
from fastapi.responses import StreamingResponse

def init_extra(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS paper_trades(id INTEGER PRIMARY KEY, t INTEGER, asset TEXT, side TEXT, qty REAL, price REAL, fee REAL, cash_after REAL); CREATE TABLE IF NOT EXISTS signals(forecast INTEGER PRIMARY KEY, t INTEGER, asset TEXT, status TEXT, detail TEXT); CREATE TABLE IF NOT EXISTS research_runs(id INTEGER PRIMARY KEY, t INTEGER, kind TEXT, result TEXT); CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY, feed TEXT, retrieved INTEGER, payload TEXT); CREATE TABLE IF NOT EXISTS ai_alerts(id INTEGER PRIMARY KEY, asset TEXT, min_return REAL, triggered INTEGER, forecast INTEGER); CREATE TABLE IF NOT EXISTS portfolio(k TEXT PRIMARY KEY, v REAL); CREATE TABLE IF NOT EXISTS local_events(id INTEGER PRIMARY KEY, title TEXT, t INTEGER, source TEXT); CREATE TABLE IF NOT EXISTS hybrid_members(model TEXT PRIMARY KEY, first TEXT, second TEXT, weight REAL);''')
 c.execute("INSERT OR IGNORE INTO portfolio VALUES('initial_cash',10000)")
 c.execute("INSERT OR IGNORE INTO portfolio VALUES('cash',10000)")

class PaperTrade(BaseModel):
 asset:str; side:str; quantity:float=Field(gt=0,allow_inf_nan=False); fee_bps:float=Field(20,ge=0,le=500,allow_inf_nan=False)
class PaperCapital(BaseModel):
 cash:float=Field(gt=0,le=100000000,allow_inf_nan=False)
class Research(BaseModel):
 asset:str='BTC'; step:int=3600; horizon:int=Field(1,ge=1,le=30); mode:str='benchmark'; cutoff:int=0; profile:str='technical'; feeds:list[str]=Field(default_factory=list); cross:bool=False; score_final:bool=False
class SignalAlert(BaseModel):
 asset:str; min_return:float=Field(.01,ge=0,le=1,allow_inf_nan=False)
class Event(BaseModel):
 title:str=Field(min_length=1,max_length=200); t:int; source:str=Field(min_length=1,max_length=300)
class Hybrid(BaseModel):
 first:str; second:str; weight:float=Field(.5,ge=0,le=1,allow_inf_nan=False)
class Credentials(BaseModel):
 coingecko:str|None=None; fred:str|None=None; coinglass:str|None=None

def research_run(rows,horizon,mode,threads,builder=None,score_final=False,can_score=None):
 import numpy as np
 from sklearn.linear_model import Ridge
 from sklearn.pipeline import make_pipeline
 from sklearn.preprocessing import StandardScaler
 from sklearn.ensemble import HistGradientBoostingRegressor,RandomForestRegressor
 from threadpoolctl import threadpool_limits
 from engine import features
 X,y,idx=financial.samples(rows,horizon,builder) if builder else features(rows,horizon)
 if len(y)<240:raise HTTPException(400,'Collect at least 240 valid labelled observations')
 # Last 20% reserved, never used in this candidate comparison.
 stop=int(len(y)*.8); starts=[int(len(y)*f) for f in (.4,.5,.6,.7)]; results=[]
 cols_all=list(range(X.shape[1]));candidates=[('ridge',lambda:make_pipeline(StandardScaler(),Ridge(alpha=1)),cols_all,None),('hist',lambda:HistGradientBoostingRegressor(max_iter=60,max_leaf_nodes=15,random_state=42),cols_all,None),('forest',lambda:RandomForestRegressor(n_estimators=60,max_depth=5,n_jobs=threads,random_state=42),cols_all,None)]
 if mode=='features':candidates=[('returns only',candidates[0][1],[0,1,2,3],None),('returns + volatility/trend',candidates[0][1],list(range(6)),None),('all OHLCV features',candidates[0][1],list(range(8)),None)]+([('all selected point-in-time features',candidates[0][1],cols_all,None)] if len(cols_all)>8 else [])
 elif mode=='window':candidates=[('expanding',candidates[0][1],cols_all,None),('rolling 120',candidates[0][1],cols_all,120),('rolling 240',candidates[0][1],cols_all,240)]
 elif mode=='walk':candidates=candidates[:2]
 else:
  try:
   from xgboost import XGBRegressor
   candidates.append(('xgboost',lambda:XGBRegressor(n_estimators=80,max_depth=3,n_jobs=threads,random_state=42),cols_all,None))
  except ImportError:pass
  try:
   from lightgbm import LGBMRegressor
   candidates.append(('lightgbm',lambda:LGBMRegressor(n_estimators=80,max_depth=4,n_jobs=threads,verbosity=-1,random_state=42),cols_all,None))
  except ImportError:pass
 for name,factory,cols,window in candidates:
  errs=[]; base=[]; directions=[]; folds=0; elapsed=time.monotonic()
  for a,b in zip(starts,starts[1:]+[stop]):
   # A validation label must mature before the first reserved origin.
   validation=np.flatnonzero(idx[a:b]+horizon<idx[stop])+a
   if not len(validation):continue
   train=np.flatnonzero(idx+horizon<idx[a]); train=train[-window:] if window else train
   if len(train)<60:continue
   model=factory()
   with threadpool_limits(limits=threads):model.fit(X[train][:,cols],y[train]);p=model.predict(X[validation][:,cols])
   errs.extend(abs(p-y[validation]));base.extend(abs(y[validation]));directions.extend(np.sign(p)==np.sign(y[validation]));folds+=1
  if errs:results.append({'candidate':name,'mae':float(np.mean(errs)),'baseline':float(np.mean(base)),'direction':float(np.mean(directions)),'count':len(errs),'folds':folds,'seconds':time.monotonic()-elapsed})
 import hashlib
 # Include exact features, labels and origin timestamps in the reproducibility fingerprint.
 digest=hashlib.sha256(X.tobytes()+y.tobytes()+np.asarray([rows[i]['t'] for i in idx],dtype=np.int64).tobytes()+str(horizon).encode()).hexdigest()
 result={'mode':mode,'results':results,'reserved_test_count':len(y)-stop,'dataset_hash':digest,'note':'Purged chronological validation. Final 20% is excluded from model selection. No automatic promotion.'}
 if score_final:
  if can_score and not can_score(digest):raise HTTPException(409,'Final holdout already scored for this exact dataset; keep it separate from tuning')
  if not results:raise HTTPException(400,'No eligible candidate')
  winner=min(results,key=lambda r:r['mae']);name,factory,cols,window=next(z for z in candidates if z[0]==winner['candidate']);train=np.flatnonzero(idx+horizon<idx[stop]);train=train[-window:] if window else train
  if len(train)<60:raise HTTPException(400,'Not enough final training examples')
  model=factory()
  with threadpool_limits(limits=threads):model.fit(X[train][:,cols],y[train]);pred=model.predict(X[stop:][:,cols])
  result['final_test']={'candidate':name,'count':len(pred),'mae':float(np.mean(abs(pred-y[stop:]))),'baseline':float(np.mean(abs(y[stop:]))),'direction':float(np.mean(np.sign(pred)==np.sign(y[stop:]))),'first_origin':rows[idx[stop]]['t']+rows[idx[stop]]['step']}
 return result

def paper_equity_history(connection, trades, initial_cash, now):
 if not trades:
  return []
 # Value the ledger immediately before each UTC midnight using the candle
 # that closed at midnight. Orders placed at midnight enter the next day.
 day=86400
 first=trades[0]['t']//day*day+day
 last=now//day*day
 marks={(row['asset'],row['t']+3600):row['c'] for row in connection.execute(
  'SELECT asset,t,c FROM candles WHERE step=3600 AND t BETWEEN ? AND ? AND (t+3600)%86400=0',
  (first-3600,last-3600))}
 cash=initial_cash
 quantities={}
 history=[]
 index=0
 for timestamp in range(first,last+1,day):
  while index<len(trades) and trades[index]['t']<timestamp:
   trade=trades[index]
   asset=trade['asset']
   change=trade['qty'] if trade['side']=='buy' else -trade['qty']
   quantities[asset]=quantities.get(asset,0)+change
   cash=trade['cash_after']
   index+=1
  prices=[(quantity,marks.get((asset,timestamp))) for asset,quantity in quantities.items() if quantity>1e-10]
  equity=cash+sum(quantity*price for quantity,price in prices) if all(price is not None for _,price in prices) else None
  history.append({'t':timestamp,'cash':cash,'equity':equity,'return':equity/initial_cash-1 if equity is not None else None})
 return history

def install(core):
 app=core.app;db=core.db;check=core.check
 @app.get('/api/portfolio')
 def portfolio(history:bool=False):
  with db() as c:
   c.execute('BEGIN')
   vals={r['k']:r['v'] for r in c.execute('SELECT * FROM portfolio')}; trades=[dict(r) for r in c.execute('SELECT * FROM paper_trades ORDER BY id')]; positions=[]
   for a in core.ASSETS:
    q=sum(r['qty']*(1 if r['side']=='buy' else -1) for r in trades if r['asset']==a)
    if q<=1e-10:continue
    r=c.execute('SELECT c,t FROM candles WHERE asset=? AND step=3600 ORDER BY t DESC LIMIT 1',(a,)).fetchone();positions.append({'asset':a,'quantity':q,'price':r['c'] if r else None,'marked_at':r['t']+3600 if r else None,'value':q*r['c'] if r else None})
   equity=vals['cash']+sum(p['value'] for p in positions) if all(p['value'] is not None for p in positions) else None
   result=vals|{'positions':positions,'trades':trades,'equity':equity,'return':equity/vals['initial_cash']-1 if equity is not None else None}
   if history:
    result['history']=paper_equity_history(c,trades,vals['initial_cash'],int(time.time()))
   return result

 @app.post('/api/portfolio/capital')
 def capital(b:PaperCapital):
  with db() as c:
   c.execute('BEGIN IMMEDIATE')
   if c.execute('SELECT 1 FROM paper_trades LIMIT 1').fetchone():raise HTTPException(409,'Starting capital is locked after first trade')
   c.execute('UPDATE portfolio SET v=?',(b.cash,))
  return portfolio()
 @app.post('/api/portfolio/trade')
 def trade(b:PaperTrade):
  check(b.asset,3600)
  if b.side not in ('buy','sell'):raise HTTPException(400,'Invalid side')
  now=int(time.time())
  with db() as c:
   c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT c,t FROM candles WHERE asset=? AND step=3600 ORDER BY t DESC LIMIT 1',(b.asset,)).fetchone()
   if not r or r['t']+3600!=now//3600*3600:raise HTTPException(409,'Refresh hourly market data first; latest completed candle required')
   cash=c.execute("SELECT v FROM portfolio WHERE k='cash'").fetchone()[0];q=c.execute("SELECT COALESCE(SUM(CASE side WHEN 'buy' THEN qty ELSE -qty END),0) FROM paper_trades WHERE asset=?",(b.asset,)).fetchone()[0];price=r['c'];gross=price*b.quantity;fee=gross*b.fee_bps/10000
   if not math.isfinite(gross+fee):raise HTTPException(400,'Invalid notional')
   if b.side=='buy' and gross+fee>cash+1e-8:raise HTTPException(400,'Insufficient virtual cash')
   if b.side=='sell' and b.quantity>q+1e-10:raise HTTPException(400,'Insufficient virtual holdings')
   cash+=(-gross-fee if b.side=='buy' else gross-fee);c.execute("UPDATE portfolio SET v=? WHERE k='cash'",(cash,));c.execute('INSERT INTO paper_trades(t,asset,side,qty,price,fee,cash_after) VALUES(?,?,?,?,?,?,?)',(now,b.asset,b.side,b.quantity,price,fee,cash))
  return portfolio()
 @app.get('/api/signals')
 def signals():
  core.refresh_signals()
  with db() as c:return [dict(r)|{'detail':json.loads(r['detail'])} for r in c.execute('SELECT * FROM signals ORDER BY t DESC LIMIT 500')]
 @app.post('/api/ai-alerts')
 def alert(b:SignalAlert):
  check(b.asset,3600)
  with db() as c:c.execute('INSERT INTO ai_alerts(asset,min_return) VALUES(?,?)',(b.asset,b.min_return))
  return {'ok':True}
 @app.get('/api/ai-alerts')
 def alerts():
  core.refresh_signals()
  with db() as c:return [dict(r) for r in c.execute('SELECT * FROM ai_alerts ORDER BY id DESC')]
 @app.delete('/api/ai-alerts/{aid}')
 def remove_alert(aid:int):
  with db() as c:c.execute('DELETE FROM ai_alerts WHERE id=?',(aid,))
  return {'ok':True}
 @app.post('/api/research')
 def research(b:Research):
  check(b.asset,b.step)
  if b.mode not in ('benchmark','features','window','walk'):raise HTTPException(400,'Unknown experiment type')
  operations.resource_guard(core,training=True)
  if not core.LOCK.acquire(False):raise HTTPException(409,'Another model job is running')
  try:
   cutoff=min(b.cutoff or int(time.time()),int(time.time()));rows=[r for r in core.candle_rows(b.asset,b.step) if r['t']+b.step<=cutoff][-20000:];
   try:builder=financial.FeatureBuilder(core,b.asset,b.step,b.profile,b.feeds,b.cross)
   except ValueError as e:raise HTTPException(400,str(e))
   def can_score(digest):
    with db() as c:return not any(d.get('dataset_hash')==digest and d.get('final_test') for d in (json.loads(r[0]) for r in c.execute('SELECT result FROM research_runs')))
   result=research_run(rows,b.horizon,b.mode,core.config()['threads'],builder,b.score_final,can_score)|{'asset':b.asset,'step':b.step,'horizon':b.horizon,'cutoff':cutoff,'feature_spec':builder.spec}
   with db() as c:c.execute('INSERT INTO research_runs(t,kind,result) VALUES(?,?,?)',(int(time.time()),b.mode,json.dumps(result)))
   core.log('Training Jobs',f'Research {b.mode} completed for {b.asset}');return result
  finally:core.LOCK.release()
 @app.get('/api/research')
 def history():
  with db() as c:return [dict(r)|{'result':json.loads(r['result'])} for r in c.execute('SELECT * FROM research_runs ORDER BY id DESC LIMIT 30')]
 @app.post('/api/hybrid')
 def hybrid(b:Hybrid):
  with db() as c:
   rows=[c.execute('SELECT * FROM models WHERE id=?',(x,)).fetchone() for x in (b.first,b.second)]
   if any(x is None for x in rows) or b.first==b.second:raise HTTPException(400,'Select two different existing models')
   a,z=rows
   if a['kind']=='hybrid' or z['kind']=='hybrid' or (a['asset'],a['step'],a['horizon'])!=(z['asset'],z['step'],z['horizon']):raise HTTPException(400,'Models must be non-hybrid and share asset, interval and horizon')
   mid=uuid.uuid4().hex;c.execute('INSERT INTO models VALUES(?,?,?,?,?,?,?)',(mid,a['asset'],a['step'],a['horizon'],'hybrid',max(a['cutoff'],z['cutoff']),json.dumps({'status':'fixed-weight experimental blend','weight':b.weight})));c.execute('INSERT INTO hybrid_members VALUES(?,?,?,?)',(mid,b.first,b.second,b.weight))
  return {'id':mid}
 @app.get('/api/events')
 def events():
  with db() as c:return [dict(r) for r in c.execute('SELECT * FROM local_events ORDER BY t')]
 @app.post('/api/events')
 def event(b:Event):
  with db() as c:c.execute('INSERT INTO local_events(title,t,source) VALUES(?,?,?)',(b.title,b.t,b.source))
  return {'ok':True}
 @app.delete('/api/events/{eid}')
 def delete_event(eid:int):
  with db() as c:c.execute('DELETE FROM local_events WHERE id=?',(eid,))
  return {'ok':True}
 @app.get('/api/credentials')
 def keys():return {'coingecko':bool(core.provider_key('COINGECKO_API_KEY')),'fred':bool(core.provider_key('FRED_API_KEY')),'coinglass':bool(core.provider_key('COINGLASS_API_KEY'))}
 @app.put('/api/credentials')
 def save_keys(b:Credentials):
  # Session-only: never include secrets in DB, logs or backups.
  for k,v in [('COINGECKO_API_KEY',b.coingecko),('FRED_API_KEY',b.fred),('COINGLASS_API_KEY',b.coinglass)]:
   if v is not None:core.SESSION_KEYS[k]=v.strip()
  return keys()
 @app.get('/api/backup')
 def backup():
  if not core.LOCK.acquire(False):raise HTTPException(409,'Wait for model job to finish')
  import tempfile
  from fastapi.responses import FileResponse
  from starlette.background import BackgroundTask
  out=None
  try:
   fd,name=tempfile.mkstemp(prefix='cryptolab-',suffix='.zip');os.close(fd);out=Path(name)
   with tempfile.TemporaryDirectory() as tmp:
    dst=sqlite3.connect(str(Path(tmp)/'lab.sqlite'))
    with db() as src:src.backup(dst)
    dst.close()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
     z.write(Path(tmp)/'lab.sqlite','data/lab.sqlite')
     for p in (core.DATA/'models').glob('*.joblib'):z.write(p,'data/models/'+p.name)
     for p in (core.DATA/'finetuned').rglob('*'):
      if p.is_file():z.write(p,'data/'+p.relative_to(core.DATA).as_posix())
   return FileResponse(out,media_type='application/zip',filename='crypto-lab-backup.zip',background=BackgroundTask(out.unlink,missing_ok=True))
  except Exception:
   if out:out.unlink(missing_ok=True)
   raise
  finally:core.LOCK.release()
