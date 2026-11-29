import numpy as np

def features(rows,horizon):
 X=[];y=[];idx=[]
 for i in range(24,len(rows)-horizon):
  window=rows[i-24:i+1+horizon];step=rows[i]['step']
  if any(b['t']-a['t']!=step for a,b in zip(window,window[1:])):continue
  X.append(vector(rows[i-24:i+1]));y.append(rows[i+horizon]['c']/rows[i]['c']-1);idx.append(i)
 return np.asarray(X),np.asarray(y),np.asarray(idx)
def vector(rows):
 p=np.array([r['c'] for r in rows]);v=np.array([r['v'] for r in rows]);return [p[-1]/p[-2]-1,p[-1]/p[-6]-1,p[-1]/p[-13]-1,p[-1]/p[0]-1,np.std(np.diff(np.log(p))),p[-1]/p.mean()-1,v[-1]/max(v.mean(),1e-12), (rows[-1]['h']-rows[-1]['l'])/p[-1]]
