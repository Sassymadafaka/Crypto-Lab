import os,json,time,unittest
from unittest.mock import patch
import app,release15,financial,execution,test_core

class V15(unittest.TestCase):
 setUp=test_core.Core.setUp
 tearDown=test_core.Core.tearDown
 seed=test_core.Core.seed
 def test_calibration_consent_holdout_and_future_only(self):
  now=int(time.time());p={'profit':.90,'loss':.06,'neither':.03,'ambiguous':.01}
  with app.db() as c:
   c.execute('INSERT INTO models VALUES(?,?,?,?,?,?,?)',('risk','BTC',3600,1,'financial',0,'{}'))
  self.assertEqual(self.client.post('/api/calibrators',json={'model':'risk','confirm':True}).status_code,409)
  with app.db() as c:
   for i in range(120):
    t=now-(121-i)*3600;f=c.execute('INSERT INTO forecasts(model,asset,step,issued,origin,target,reference,predicted,actual) VALUES(?,?,?,?,?,?,?,?,?)',('risk','BTC',3600,t,t,t+3600,100,105,101)).lastrowid
    c.execute('INSERT INTO forecast_risk VALUES(?,?,?)',(f,json.dumps({'probabilities':p}), 'profit' if i%2 else 'loss'));c.execute('INSERT INTO risk_evaluations VALUES(?,?)',(f,t+3600))
  self.assertEqual(self.client.post('/api/calibrators',json={'model':'risk'}).status_code,400)
  r=self.client.post('/api/calibrators',json={'model':'risk','confirm':True});self.assertEqual(r.status_code,200,r.text);d=r.json();self.assertTrue(d['eligible']);self.assertEqual(d['holdout'],36);self.assertLess(d['calibrated']['log_loss'],d['raw']['log_loss'])
  self.assertEqual(release15.apply(app,'risk',{'probabilities':p},now+2),{'probabilities':p})
  self.assertEqual(self.client.put('/api/calibrators',json={'id':d['id'],'enabled':True,'confirm':True}).status_code,200)
  a=release15.apply(app,'risk',{'probabilities':p},int(time.time())+2);self.assertEqual(a['raw_probabilities'],p);self.assertAlmostEqual(sum(a['probabilities'].values()),1);self.assertEqual(a['calibrator'],d['id']);self.assertNotIn('calibrator',release15.apply(app,'risk',{'probabilities':p},now-10))
  with app.db() as c:self.assertEqual(json.loads(c.execute('SELECT details FROM forecast_risk LIMIT 1').fetchone()[0])['probabilities'],p)
 def test_attested_history_availability_and_asset_isolation(self):
  end=self.seed();rows=app.candle_rows('BTC',3600);rec={'feed':'onchain_pit','asset':'BTC','observed':end-7200,'available':end-3600,'source':'https://example.test/original','values':[100,200]}
  self.assertEqual(self.client.post('/api/point-in-time',json={'records':[rec]}).status_code,400)
  self.assertEqual(self.client.post('/api/point-in-time',json={'records':[rec|{'available':end+86400}],'confirm':True}).status_code,400)
  self.assertEqual(self.client.post('/api/point-in-time',json={'records':[rec],'confirm':True}).json()['inserted'],1)
  self.assertEqual(self.client.post('/api/point-in-time',json={'records':[rec|{'values':[900,900]}],'confirm':True}).json()['duplicates'],1)
  b=financial.FeatureBuilder(app,'BTC',3600,'external',['onchain_pit']);self.assertIsNone(b.at(rows[:-2]));v=b.at(rows);self.assertAlmostEqual(v[-2],__import__('math').log1p(100));self.assertIsNone(financial.FeatureBuilder(app,'ETH',3600,'external',['onchain_pit']).at(rows))
  self.assertIsNone(financial.FeatureBuilder(app,'BTC',3600,'external',['onchain']).at(rows))
 def test_remote_opt_in_and_no_secret_echo(self):
  with patch.dict(os.environ,{'CRYPTOLAB_TELEGRAM_TOKEN':'123:secret-test','CRYPTOLAB_TELEGRAM_CHAT_ID':'456'}):
   self.assertEqual(self.client.put('/api/remote-notifications',json={'enabled':True}).status_code,400)
   self.assertEqual(self.client.put('/api/remote-notifications',json={'enabled':True,'confirm':True}).status_code,200)
   with app.db() as c:c.execute('INSERT INTO alerts(asset,threshold,direction,triggered,price) VALUES(?,?,?,?,?)',('BTC',100,'above',int(time.time()),101))
   with patch('release15.send') as send:release15.deliver(app);release15.deliver(app);send.assert_called_once()
   r=self.client.get('/api/remote-notifications');self.assertEqual(r.json()['deliveries'][0]['status'],'sent');self.assertNotIn('secret-test',r.text);self.assertNotIn('secret-test',self.client.get('/api/state').text)
 def test_execution_costs(self):
  self.assertAlmostEqual(execution.cost_fraction(.001,20,100,100,10000),.003)
  self.assertIsNone(execution.cost_fraction(.001,20,100,10001,10000))
  self.assertAlmostEqual(execution.cost_fraction(.001,0,0,100,0),.001)
 def test_execution_costs_in_real_backtest(self):
  end=self.seed();r=self.client.post('/api/train',json={'asset':'BTC','step':3600,'horizon':1,'kind':'ridge','cutoff':end-60*3600});self.assertEqual(r.status_code,200,r.text);m=r.json()['id']
  a=self.client.post('/api/backtest',json={'model':m,'min_return':0,'fee_bps':0,'slippage_bps':0});b=self.client.post('/api/backtest',json={'model':m,'min_return':0,'fee_bps':0,'slippage_bps':0,'spread_bps':20});self.assertEqual(a.status_code,200,a.text);self.assertEqual(b.status_code,200,b.text);self.assertGreater(a.json()['trade_count'],0);self.assertLess(b.json()['net_return'],a.json()['net_return'])
