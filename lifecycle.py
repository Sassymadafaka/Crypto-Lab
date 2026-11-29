"""Bounded historical portfolio valuation and evidence-gated deployment promotion."""
import math,time,json
from fastapi import HTTPException
from pydantic import BaseModel,Field

def equity_history(core,days=90,now=None):
 now=int(time.time() if now is None else now); end=now//3600*3600
 with core.db() as c:
  initial=c.execute("SELECT v FROM portfolio WHERE k='initial_cash'").fetchone()[0]
  trades=[dict(r) for r in c.execute('SELECT * FROM paper_trades WHERE t<=? ORDER BY t,id',(end,))]
  if not trades:return {'points':[],'missing':0,'max_drawdown':None,'note':'No completed hourly portfolio history yet.'}
  start=max((trades[0]['t']+3599)//3600*3600,end-days*86400)
  assets={r['asset'] for r in trades}; marks={}
  for asset in assets:
   marks[asset]={r['t']+3600:r['c'] for r in c.execute('SELECT t,c FROM candles WHERE asset=? AND step=3600 AND t>=? AND t<?',(asset,start-3600,end))}
 cash=initial;holdings={};i=0;points=[];missing=0;peak=None;dd=0
 for t in range(start,end+1,3600):
  while i<len(trades) and trades[i]['t']<=t:
   r=trades[i];holdings[r['asset']]=holdings.get(r['asset'],0)+r['qty']*(1 if r['side']=='buy' else -1);cash=r['cash_after'];i+=1
  held={a:q for a,q in holdings.items() if q>1e-10}; absent=[a for a in held if t not in marks[a]]
  value=None if absent else cash+sum(q*marks[a][t] for a,q in held.items())
  if value is None:missing+=1
  else:peak=max(peak if peak is not None else initial,value);dd=max(dd,1-value/peak)
  points.append({'t':t,'equity':value,'cash':cash,'missing_assets':absent})
 return {'points':points,'missing':missing,'max_drawdown':dd if any(p['equity'] is not None for p in points) else None,'note':'Hourly marks from exact stored candle closes; gaps are not forward-filled. Drawdown is sampled, not intrabar.'}

class Promotion(BaseModel):
 champion:str;challenger:str;confirm:bool=False

def promote(core,b,automatic=False):
 if not b.confirm:raise HTTPException(400,'Explicit promotion confirmation required')
 if b.champion==b.challenger:raise HTTPException(400,'Select different models')
 if not core.LOCK.acquire(False,kind='Model promotion',model=b.challenger):raise HTTPException(409,'Another model job is running')
 try:
  with core.db() as c:
   c.execute('BEGIN IMMEDIATE')
   a,z=[c.execute('SELECT * FROM models WHERE id=?',(x,)).fetchone() for x in (b.champion,b.challenger)]
   if not a or not z or tuple(a[k] for k in ('asset','step','horizon'))!=tuple(z[k] for k in ('asset','step','horizon')):raise HTTPException(400,'Models must share asset, resolution and horizon')
   if a['kind']=='financial' or z['kind']=='financial':raise HTTPException(409,'Financial-risk models require separate risk-calibration review; use manual deployment controls')
   if automatic and not c.execute('SELECT 1 FROM promotion_policies WHERE champion=? AND challenger=? AND enabled=1',(b.champion,b.challenger)).fetchone():raise HTTPException(409,'Automatic policy is disabled')
   enabled={r[0] for r in c.execute('SELECT model FROM deployments WHERE enabled=1')}
   if not {b.champion,b.challenger}<=enabled:raise HTTPException(409,'Both models must be deployed for prospective comparison')
   rows=c.execute('''SELECT a.origin,a.target,a.reference,a.actual,a.predicted ap,z.predicted zp FROM forecasts a JOIN forecasts z ON a.origin=z.origin AND a.target=z.target AND a.reference=z.reference AND a.actual=z.actual JOIN forecast_evaluations ea ON ea.forecast=a.id JOIN forecast_evaluations ez ON ez.forecast=z.id WHERE a.model=? AND z.model=? AND a.actual IS NOT NULL AND a.reference>0 AND a.issued>=a.origin AND z.issued>=z.origin AND a.issued<a.target AND z.issued<z.target AND ea.evaluated>=a.target AND ez.evaluated>=z.target AND a.target<=? ORDER BY a.origin,a.target''',(b.champion,b.challenger,int(time.time()))).fetchall()
   usable=[];last=0
   for r in rows:
    if r['origin']>=last:usable.append(r);last=r['target']
   usable=usable[-60:];n=len(usable)
   if n<30:raise HTTPException(409,'Require at least 30 matched non-overlapping prospective outcomes')
   aerr=sum(abs(r['ap']-r['actual'])/r['reference'] for r in usable)/n;zerr=sum(abs(r['zp']-r['actual'])/r['reference'] for r in usable)/n;base=sum(abs(r['reference']-r['actual'])/r['reference'] for r in usable)/n
   wins=sum(abs(r['zp']-r['actual'])<abs(r['ap']-r['actual']) for r in usable)
   if not (zerr<base and zerr<aerr*.95 and wins/n>=.6):raise HTTPException(409,'Challenger must beat baseline, reduce champion MAE by >5%, and win at least 60% of matched samples')
   detail={'samples':n,'champion_mae':aerr,'challenger_mae':zerr,'baseline_mae':base,'win_fraction':wins/n,'mode':'automatic' if automatic else 'approved','note':'Price-only heuristic gate, not statistical proof'}
   c.execute('UPDATE promotion_policies SET enabled=0,status=? WHERE champion=? OR challenger=?',('Superseded by promotion',b.champion,b.champion))
   c.execute('UPDATE deployments SET enabled=0 WHERE model=?',(b.champion,));c.execute('INSERT INTO model_promotions(t,champion,challenger,detail) VALUES(?,?,?,?)',(int(time.time()),b.champion,b.challenger,json.dumps(detail)))
  return detail
 finally:core.LOCK.release()

class Policy(Promotion):
 enabled:bool=True

def set_policy(core,b):
 if b.champion==b.challenger:raise HTTPException(400,'Select different models')
 if b.enabled and not b.confirm:raise HTTPException(400,'Explicit automatic promotion consent required')
 with core.db() as c:
  c.execute('BEGIN IMMEDIATE')
  if b.enabled:
   a,z=[c.execute('SELECT * FROM models WHERE id=?',(x,)).fetchone() for x in (b.champion,b.challenger)]
   if not a or not z or tuple(a[k] for k in ('asset','step','horizon'))!=tuple(z[k] for k in ('asset','step','horizon')):raise HTTPException(400,'Models must share asset, interval and horizon')
   if a['kind']=='financial' or z['kind']=='financial':raise HTTPException(400,'Financial-risk model automatic promotion not supported')
   if c.execute('SELECT COUNT(*) FROM deployments WHERE model IN (?,?) AND enabled=1',(b.champion,b.challenger)).fetchone()[0]!=2:raise HTTPException(409,'Deploy both models first')
   # One policy per champion, and no chained or cyclic policies.
   if c.execute('SELECT 1 FROM promotion_policies WHERE enabled=1 AND NOT (champion=? AND challenger=?) AND (champion IN (?,?) OR challenger IN (?,?))',(b.champion,b.challenger,b.champion,b.challenger,b.champion,b.challenger)).fetchone():raise HTTPException(409,'Disable overlapping promotion policy first')
  c.execute('INSERT INTO promotion_policies(champion,challenger,enabled,last_checked,status) VALUES(?,?,?,0,?) ON CONFLICT(champion,challenger) DO UPDATE SET enabled=excluded.enabled,last_checked=0,status=excluded.status',(b.champion,b.challenger,int(b.enabled),'Awaiting evaluation' if b.enabled else 'Disabled'))
 return {'enabled':b.enabled}

def run_policies(core):
 now=int(time.time())
 with core.db() as c: rows=[dict(r) for r in c.execute('SELECT * FROM promotion_policies WHERE enabled=1 AND last_checked<=? ORDER BY last_checked LIMIT 1',(now-3600,))]
 for r in rows:
  try:
   promote(core,Promotion(champion=r['champion'],challenger=r['challenger'],confirm=True),automatic=True);status='Promoted'
  except HTTPException as e:status=str(e.detail)
  except Exception as e:status='Evaluation failed: '+type(e).__name__
  with core.db() as c:c.execute('UPDATE promotion_policies SET last_checked=?,status=? WHERE champion=? AND challenger=?',(now,status,r['champion'],r['challenger']))

def policy_rows(core):
 with core.db() as c:return [dict(r)|{'type':'policy'} for r in c.execute('SELECT * FROM promotion_policies ORDER BY enabled DESC,last_checked DESC')]

def install(core):
 @core.app.get('/api/portfolio/history')
 def history(days:int=90):
  if not 1<=days<=365:raise HTTPException(400,'Choose 1–365 days')
  return equity_history(core,days)
 @core.app.put('/api/model-promotion-policy')
 def policy(b:Policy):return set_policy(core,b)
 @core.app.get('/api/model-promotion-policy')
 def policies():return policy_rows(core)
 @core.app.post('/api/model-promotion')
 def promotion(b:Promotion):return promote(core,b)
 @core.app.get('/api/model-promotion')
 def history_promotions():
  with core.db() as c:return [dict(r)|{'detail':json.loads(r['detail'])} for r in c.execute('SELECT * FROM model_promotions ORDER BY id DESC LIMIT 100')]
