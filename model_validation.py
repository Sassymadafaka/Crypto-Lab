"""Explicit runtime checks and historical model evaluations; never write live forecasts."""
import json,math,time
from fastapi import HTTPException
from pydantic import BaseModel,Field
import operations,financial

def init(c):
 c.execute('CREATE TABLE IF NOT EXISTS model_checks(id INTEGER PRIMARY KEY,t INTEGER,model TEXT,mode TEXT,result TEXT)')

class ValidateModel(BaseModel):
 model:str;mode:str='runtime';samples:int=Field(5,ge=1,le=20);confirm:bool=False

def run(core,b):
 if b.mode not in ('runtime','historical') or not b.confirm:raise HTTPException(400,'Confirm a runtime check or historical evaluation')
 with core.db() as c:m=c.execute('SELECT * FROM models WHERE id=?',(b.model,)).fetchone()
 if not m:raise HTTPException(404,'Model not found')
 operations.resource_guard(core)
 if not core.LOCK.acquire(False):raise HTTPException(409,'Another model job is running')
 started=time.monotonic();result={'status':'failed','model':b.model,'kind':m['kind'],'mode':b.mode,'samples':[]}
 try:
  rows=core.candle_rows(m['asset'],m['step']);step=m['step'];h=m['horizon'];now=int(time.time());rows=[r for r in rows if r['t']+step<=now];foundation=m['kind'] in core.FOUNDATION or m['kind']=='hybrid';context=256 if foundation else 25
  if b.mode=='runtime':indices=[len(rows)-1] if len(rows)>=25 else []
  else:
   # Use post-cutoff, non-overlapping targets. Select the most recent eligible windows without inspecting the labels.
   indices=[];prior=None
   for i in range(len(rows)-h-1,23,-1):
    origin=rows[i]['t']+step
    if origin<=m['cutoff'] or (prior is not None and origin+h*step>prior):continue
    window=rows[i-24:i+h+1]
    if len(window)!=25+h or any(z['t']-a['t']!=step for a,z in zip(window,window[1:])):continue
    indices.append(i);prior=origin
    if len(indices)>=b.samples:break
   indices.reverse()
  if not indices:raise HTTPException(409,'Collect at least 25 complete consecutive candles; historical checks require post-cutoff targets')
  for i in indices:
   w=rows[max(0,i-context+1):i+1]
   for j in range(len(w)-1,0,-1):
    if w[j]['t']-w[j-1]['t']!=step:w=w[j:];break
   if len(w)<25 or w[-1]['t']+step<m['cutoff']:raise HTTPException(409,'Insufficient consecutive post-cutoff context')
   price,bounds,risk=core.model_price(m,w);ref=w[-1]['c'];origin=w[-1]['t']+step;d={'origin':origin,'target':origin+h*step,'reference':ref,'predicted':price,'lower':bounds[0] if bounds else None,'upper':bounds[1] if bounds else None}
   if b.mode=='historical':d['actual']=rows[i+h]['c']
   result['samples'].append(d)
  result['status']='passed'
  if b.mode=='historical':
   rs=result['samples'];result['mae_return']=sum(abs(x['predicted']-x['actual'])/x['reference'] for x in rs)/len(rs);result['baseline_mae_return']=sum(abs(x['actual']-x['reference'])/x['reference'] for x in rs)/len(rs)
 except Exception as e:
  result['error']=str(e.detail if isinstance(e,HTTPException) else type(e).__name__)[:350]
 finally:
  result['seconds']=round(time.monotonic()-started,3);result['note']='Dry run; no live forecast or deployment is changed. Historical foundation evaluation may overlap unknown pretraining periods; it is not prospective evidence.'
  try:
   with core.db() as c:c.execute('INSERT INTO model_checks(t,model,mode,result) VALUES(?,?,?,?)',(int(time.time()),b.model,b.mode,json.dumps(result,allow_nan=False)))
  finally:core.LOCK.release()
 return result

def risk_scores(rows):
 groups={}
 for r in rows:groups.setdefault(r['model'],[]).append(r)
 out=[]
 for mid,rs in groups.items():
  valid=[]
  for r in sorted(rs,key=lambda r:(r['origin'],r['target'])):
   try:
    d=json.loads(r['details']);p=d['probabilities'];prior=d['prior'];y=r['outcome']
    if y not in financial.CLASSES or any(not math.isfinite(x[k]) or not 0<=x[k]<=1 for x in (p,prior) for k in financial.CLASSES) or any(abs(sum(x[k] for k in financial.CLASSES)-1)>1e-5 for x in (p,prior)):continue
    valid.append((r,p,prior,y))
   except (KeyError,TypeError,ValueError,OverflowError):continue
  if not valid:continue
  # Keep the all-outcome metrics, but use non-overlapping genuine prospective outcomes for reliability bins.
  n=len(valid);ll=lambda x,y:-math.log(max(1e-9,x[y]));bs=lambda x,y:sum((x[k]-(k==y))**2 for k in financial.CLASSES)
  eligible=[];last=0
  for r,p,prior,y in valid:
   if r['origin']>=last and r['origin']<=r['issued']<r['target']<=r['evaluated']:
    eligible.append((p,prior,y));last=r['target']
  bins=[]
  for k in financial.CLASSES:
   for i in range(5):
    selected=[(p[k],y==k) for p,_,y in eligible if min(4,int(p[k]*5))==i]
    if selected:
     count=len(selected);pred=sum(x[0] for x in selected)/count;obs=sum(x[1] for x in selected)/count;bins.append({'class':k,'lower':i/5,'upper':(i+1)/5,'count':count,'mean_probability':pred,'observed_fraction':obs,'adequate_sample':count>=20})
  out.append({'model':mid,'count':n,'log_loss':sum(ll(p,y) for _,p,_,y in valid)/n,'prior_log_loss':sum(ll(prior,y) for _,_,prior,y in valid)/n,'brier':sum(bs(p,y) for _,p,_,y in valid)/n,'prior_brier':sum(bs(prior,y) for _,_,prior,y in valid)/n,'nonoverlap_count':len(eligible),'bins':bins,'note':'Small bins are descriptive only. No probability recalibration is performed.'})
 return out

def install(core):
 @core.app.get('/api/model-checks')
 def checks():
  with core.db() as c:return [dict(r)|{'result':json.loads(r['result'])} for r in c.execute('SELECT * FROM model_checks ORDER BY id DESC LIMIT 30')]
 @core.app.post('/api/model-checks')
 def check(b:ValidateModel):return run(core,b)
