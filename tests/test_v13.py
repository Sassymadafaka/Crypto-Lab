import time,unittest
from unittest.mock import patch
import app,lifecycle,test_core
class V13(unittest.TestCase):
 setUp=test_core.Core.setUp
 tearDown=test_core.Core.tearDown
 seed=test_core.Core.seed
 def test_equity_exact_marks(self):
  end=self.seed();t=end-7200
  with app.db() as c:
   c.execute("INSERT INTO paper_trades(t,asset,side,qty,price,fee,cash_after) VALUES(?,?,?,?,?,?,?)",(t,'BTC','buy',2,100,1,9799));c.execute('DELETE FROM candles WHERE t=?',(end-7200,))
  d=lifecycle.equity_history(app,90,end);self.assertIsNone(d['points'][1]['equity']);self.assertEqual(d['missing'],1);self.assertAlmostEqual(d['points'][-1]['equity'],9799+2*app.candle_rows('BTC',3600)[-1]['c'])
 def test_promotion_gate(self):
  end=self.seed()
  with app.db() as c:
   for m in ('a','b'):
    c.execute('INSERT INTO models VALUES(?,?,?,?,?,?,?)',(m,'BTC',3600,1,'ridge',0,'{}'));c.execute('INSERT INTO deployments VALUES(?,1)',(m,))
  body={'champion':'a','challenger':'b','confirm':True}
  self.assertEqual(self.client.post('/api/model-promotion',json=body).status_code,409)
  with app.db() as c:
   for i in range(30):
    origin=end-(31-i)*3600;target=origin+3600
    for m,p in [('a',104),('b',109)]:
     cur=c.execute('INSERT INTO forecasts(model,asset,step,issued,origin,target,reference,predicted,actual) VALUES(?,?,?,?,?,?,?,?,?)',(m,'BTC',3600,origin,origin,target,100,p,110));c.execute('INSERT INTO forecast_evaluations VALUES(?,?)',(cur.lastrowid,target))
  self.assertEqual(self.client.post('/api/model-promotion',json=body|{'confirm':False}).status_code,400)
  r=self.client.post('/api/model-promotion',json=body);self.assertEqual(r.status_code,200,r.text);self.assertEqual(self.client.get('/api/state').json()['deployments'],['b']);self.assertEqual(len(self.client.get('/api/model-promotion').json()),1)
 def test_repair_skips_throttled_targets_and_risk_only(self):
  end=self.seed()
  with app.db() as c:
   for i in range(7):
    target=end-(500+i)*3600;cur=c.execute('INSERT INTO forecasts(model,asset,step,issued,origin,target,reference,predicted,actual) VALUES(?,?,?,?,?,?,?,?,?)',(str(i),'BTC',3600,target-3600,target-3600,target,100,110,100 if i==0 else None))
    if i==0:c.execute('INSERT INTO forecast_risk VALUES(?,?,NULL)',(cur.lastrowid,'{}'))
  attempts={('BTC',3600,end-(500+i)*3600):int(time.time()) for i in range(2,7)}
  with patch.dict(app.REPAIR_ATTEMPTS,attempts,clear=True),patch('app.collect') as collect,patch('app.refresh_signals'),patch('app.evaluate'),patch('app.check_alerts'):
   app.cycle();targets={x.kwargs.get('end') for x in collect.call_args_list};self.assertIn(end-500*3600,targets);self.assertIn(end-501*3600,targets)
 def test_vintage_availability_and_dedup(self):
  import financial,json,datetime
  end=self.seed();origin=end
  day=datetime.datetime.fromtimestamp(end,datetime.timezone.utc).date()-datetime.timedelta(days=2);ds=day.isoformat()
  class R:
   def raise_for_status(self):pass
   def json(self):return {'observations':[{'date':ds,'realtime_start':ds,'realtime_end':ds,'value':'5'}]}
  with patch.dict(app.SESSION_KEYS,{'FRED_API_KEY':'test'}),patch('app.httpx.get',return_value=R()) as get:
   b={'start':ds,'end':ds};r=self.client.post('/api/macro-vintages',json=b);self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['inserted'],1);self.assertEqual(get.call_count,5);self.assertEqual(get.call_args.kwargs['params']['realtime_end'],ds);self.assertEqual(self.client.post('/api/macro-vintages',json=b).json()['skipped'],1)
  with app.db() as c:r=dict(c.execute('SELECT * FROM macro_vintages').fetchone());self.assertGreater(r['retrieved'],r['available'])
  rows=app.candle_rows('BTC',3600);builder=financial.FeatureBuilder(app,'BTC',3600,'external',['macro']);self.assertIsNotNone(builder.at(rows[-25:]));prior=[x for x in rows if x['t']+3600<r['available']];self.assertIsNone(builder.at(prior[-25:]))
 def test_automatic_policy_requires_consent_and_evidence(self):
  end=self.seed()
  with app.db() as c:
   for m in ('a','b'):
    c.execute('INSERT INTO models VALUES(?,?,?,?,?,?,?)',(m,'BTC',3600,1,'ridge',0,'{}'));c.execute('INSERT INTO deployments VALUES(?,1)',(m,))
  body={'champion':'a','challenger':'b','enabled':True}
  self.assertEqual(self.client.put('/api/model-promotion-policy',json=body).status_code,400)
  self.assertEqual(self.client.put('/api/model-promotion-policy',json=body|{'confirm':True}).status_code,200)
  lifecycle.run_policies(app);self.assertEqual(set(self.client.get('/api/state').json()['deployments']),{'a','b'})
  with app.db() as c:
   for i in range(30):
    origin=end-(31-i)*3600;target=origin+3600
    for m,p in [('a',104),('b',109)]:
     cur=c.execute('INSERT INTO forecasts(model,asset,step,issued,origin,target,reference,predicted,actual) VALUES(?,?,?,?,?,?,?,?,?)',(m,'BTC',3600,origin,origin,target,100,p,110));c.execute('INSERT INTO forecast_evaluations VALUES(?,?)',(cur.lastrowid,target))
   c.execute('UPDATE promotion_policies SET last_checked=0')
  lifecycle.run_policies(app);self.assertEqual(self.client.get('/api/state').json()['deployments'],['b']);self.assertFalse(self.client.get('/api/model-promotion-policy').json()[0]['enabled']);self.assertEqual(self.client.get('/api/model-promotion').json()[0]['detail']['mode'],'automatic')
