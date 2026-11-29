"""Point-in-time feature construction and experimental financial target models.
No external snapshot is used before its recorded availability timestamp.
"""
from bisect import bisect_right
import math,json
from datetime import datetime,timezone

EXTERNAL_FEEDS={'sentiment':(1,3*86400),'macro':(5,14*86400),'derivatives':(3,2*3600),'onchain':(2,5*86400),'institutional':(1,7*86400),'news':(1,6*3600),'global':(2,2*3600),'derivatives_pit':(3,2*3600),'onchain_pit':(2,5*86400)}

def context_intervals(step):
 return [n for n in (300,900,3600,14400,86400) if n>step][:2]

def finite_float(x):
 try:
  v=float(x);return v if math.isfinite(v) else None
 except (TypeError,ValueError):return None

def observed_time(x):
 try:
  d=datetime.fromisoformat(str(x).replace('Z','+00:00'));return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()
 except (ValueError,TypeError):return None

def external_vector(feed,data,asset,origin):
 """Use actual snapshot fields, not guessed values. Return None for unavailable data."""
 try:
  if feed=='sentiment':
   rows=[r for r in data if float(r['timestamp'])<=origin];v=[float(max(rows,key=lambda r:float(r['timestamp']))['value'])/100] if rows else None
  elif feed=='macro':
   lookup={r.get('series'):r.get('value') for r in data if r.get('date') and (observed_time(r['date']) or float('inf'))<=origin}
   v=[finite_float(lookup.get(k)) for k in ('DFF','CPIAUCSL','UNRATE','DGS10','VIXCLS')]
  elif feed in ('derivatives','derivatives_pit'):
   symbol='PF_XBTUSD' if asset=='BTC' else 'PF_'+asset+'USD';r=next(r for r in data if r.get('symbol')==symbol)
   mark,index,oi,funding=(finite_float(r.get(k)) for k in ('markPrice','indexPrice','openInterest','fundingRate'))
   if mark is None or index is None or index<=0 or oi is None or oi<0:return None
   v=[mark/index-1,math.log1p(oi),funding]
  elif feed in ('onchain','onchain_pit'):
   rows=[r for r in data if str(r.get('asset')).upper()==asset and r.get('time') and (observed_time(r['time']) or float('inf'))<=origin]
   if not rows:return None
   r=max(rows,key=lambda r:r['time']);a,b=[finite_float(r.get(k)) for k in ('AdrActCnt','TxCnt')];v=[math.log1p(a),math.log1p(b)] if a is not None and b is not None and min(a,b)>=0 else None
  elif feed=='institutional':
   if asset!='BTC':return None
   rows=[r for r in data if r.get('timestamp') is not None and float(r['timestamp'])/1000<=origin and finite_float(r.get('flow_usd')) is not None]
   v=[float(max(rows,key=lambda r:float(r['timestamp']))['flow_usd'])/1e9] if rows else None
  elif feed=='news':
   # Provider returns a bounded recent article list, not full news volume or sentiment.
   v=[float(len(data))] if isinstance(data,list) else None
  elif feed=='global':
   cap,dom=finite_float(data.get('cap')),finite_float(data.get('dominance'));v=[math.log(cap),dom/100] if cap and cap>0 and dom is not None else None
  else:return None
  return v if v is not None and len(v)==EXTERNAL_FEEDS[feed][0] and all(x is not None and math.isfinite(x) for x in v) else None
 except (KeyError,TypeError,ValueError,StopIteration,OverflowError,AttributeError):return None

class FeatureBuilder:
 def __init__(self,core,asset,step,profile='technical',feeds=None,cross=False):
  self.asset=asset;self.step=step;self.profile=profile;self.feeds=list(dict.fromkeys(feeds or []));self.cross=bool(cross);self.context=[];self.snapshots=[]
  if profile not in ('technical','multi','external','multi_external'):raise ValueError('Unknown feature profile')
  if any(f not in EXTERNAL_FEEDS for f in self.feeds):raise ValueError('Unsupported external feature')
  if profile not in ('external','multi_external'):self.feeds=[]
  if profile in ('external','multi_external') and not self.feeds:raise ValueError('Select at least one point-in-time external feed')
  if profile in ('multi','multi_external'):
   for interval in context_intervals(step):self._series(core,asset,interval)
  if self.cross:self._series(core,'ETH' if asset=='BTC' else 'BTC',step)
  with core.db() as c:
   for feed in self.feeds:
    rs=[(r['retrieved'],json.loads(r['payload'])) for r in c.execute('SELECT retrieved,payload FROM snapshots WHERE feed=? ORDER BY retrieved,id',(feed,))]
    if feed in ('derivatives_pit','onchain_pit'):
     rs=[(r['available'],json.loads(r['payload'])) for r in c.execute('SELECT available,payload FROM point_in_time WHERE feed=? AND asset=? ORDER BY available,observed',(feed,asset))]
    if feed=='macro':
     historical=[(r['available'],json.loads(r['payload'])) for r in c.execute('SELECT available,payload FROM macro_vintages ORDER BY available')]
     rs=sorted(historical+rs,key=lambda r:r[0])
    self.snapshots.append((feed,[r[0] for r in rs],[r[1] for r in rs]))
 @property
 def spec(self):return {'profile':self.profile,'feeds':self.feeds,'cross':self.cross,'context':[{'asset':a,'step':s} for a,s,_,_ in self.context],'version':'point-in-time-v2'}
 def _series(self,core,asset,step):
  rows=core.candle_rows(asset,step);self.context.append((asset,step,[r['t']+step for r in rows],rows))
 def at(self,base):
  from engine import vector
  if len(base)<25:return None
  base=base[-25:];origin=base[-1]['t']+self.step
  if any(b['t']-a['t']!=self.step for a,b in zip(base,base[1:])):return None
  result=list(vector(base))
  for asset,step,times,rows in self.context:
   i=bisect_right(times,origin);w=rows[max(0,i-25):i]
   if len(w)<25 or times[i-1]!=origin//step*step or any(b['t']-a['t']!=step for a,b in zip(w,w[1:])):return None
   result.extend(vector(w))
  for feed,times,values in self.snapshots:
   i=bisect_right(times,origin)-1
   if i<0 or origin-times[i]>EXTERNAL_FEEDS[feed][1]:return None
   v=external_vector(feed,values[i],self.asset,origin)
   if v is None:return None
   result.extend(v)
  return result if all(math.isfinite(float(x)) for x in result) else None

def samples(rows,horizon,builder):
 import numpy as np
 X=[];y=[];idx=[]
 for i in range(24,len(rows)-horizon):
  w=rows[i-24:i+1+horizon]
  if any(b['t']-a['t']!=builder.step for a,b in zip(w,w[1:])):continue
  v=builder.at(w[:25])
  if v is None:continue
  X.append(v);y.append(rows[i+horizon]['c']/rows[i]['c']-1);idx.append(i)
 return np.asarray(X),np.asarray(y),np.asarray(idx,dtype=int)

def barrier_outcome(future,entry,up,down):
 """First-hit classification; both barriers in one OHLC candle can be ambiguous."""
 high=entry*(1+up);low=entry*(1-down)
 for r in future:
  if r['o']>=high:return 'profit'
  if r['o']<=low:return 'loss'
  hit_up=r['h']>=high;hit_down=r['l']<=low
  if hit_up and hit_down:return 'ambiguous'
  if hit_up:return 'profit'
  if hit_down:return 'loss'
 return 'neither'

CLASSES=('profit','loss','neither','ambiguous')

def probabilities(model,X):
 import numpy as np
 raw=model.predict_proba(X);p=np.full((len(raw),len(CLASSES)),1e-9)
 for j,label in enumerate(model.classes_):p[:,CLASSES.index(label)]=raw[:,j]
 return p/p.sum(axis=1,keepdims=True)

def fit_bundle(X,y,labels,train,test,threads,up,down):
 import numpy as np
 from sklearn.ensemble import HistGradientBoostingRegressor,HistGradientBoostingClassifier,GradientBoostingRegressor
 from threadpoolctl import threadpool_limits
 counts={k:int(np.sum(labels[train]==k)) for k in CLASSES}
 if min(counts['profit'],counts['loss'])<5:raise ValueError('Need at least five profit-first and five loss-first training examples; adjust barriers or collect more data')
 classifier=HistGradientBoostingClassifier(max_iter=80,max_leaf_nodes=15,random_state=42)
 mean=HistGradientBoostingRegressor(max_iter=80,max_leaf_nodes=15,random_state=42)
 quantiles=[GradientBoostingRegressor(loss='quantile',alpha=q,n_estimators=60,max_depth=2,random_state=42) for q in (.1,.5,.9)]
 with threadpool_limits(limits=threads):
  classifier.fit(X[train],labels[train]);mean.fit(X[train],y[train])
  for q in quantiles:q.fit(X[train],y[train])
  pred=np.sort(np.column_stack([q.predict(X[test]) for q in quantiles]),axis=1);probs=probabilities(classifier,X[test]);mean_pred=mean.predict(X[test])
 actual_idx=[CLASSES.index(a) for a in labels[test]];priors=np.array([counts[k]+1 for k in CLASSES],dtype=float);priors/=priors.sum();loss=float(-np.log(probs[np.arange(len(actual_idx)),actual_idx]).mean());baseline=float(-np.log(priors[actual_idx]).mean())
 metrics={'mae_return':float(np.mean(abs(pred[:,1]-y[test]))),'baseline_mae_return':float(np.mean(abs(y[test]))),'mean_return_mae':float(np.mean(abs(mean_pred-y[test]))),'risk_log_loss':loss,'risk_baseline_log_loss':baseline,'risk_classes':counts,'risk_prior':dict(zip(CLASSES,priors.tolist())),'interval_coverage':float(np.mean((pred[:,0]<=y[test])&(y[test]<=pred[:,2]))),'profit_barrier':up,'loss_barrier':down}
 return {'mean':mean,'quantiles':quantiles,'classifier':classifier,'up':up,'down':down,'prior':metrics['risk_prior']},metrics

def bundle_predict(model,X,reference):
 import numpy as np
 q=sorted(float(m.predict(X)[0]) for m in model['quantiles']);p=probabilities(model['classifier'],X)[0];vals=[reference*(1+r) for r in q]
 if not all(math.isfinite(v) and v>0 for v in vals):raise ValueError('Invalid forecast interval')
 return vals[1],(vals[0],vals[2]),{'probabilities':dict(zip(CLASSES,p.tolist())),'prior':model['prior'],'up':model['up'],'down':model['down'],'mean_return':float(model['mean'].predict(X)[0])}
