import unittest,time
from unittest.mock import patch
import test_core
import app
class Upgrade(unittest.TestCase):
 setUp=test_core.Core.setUp
 tearDown=test_core.Core.tearDown
 seed=test_core.Core.seed
 def test_pretrained_no_training_and_intervals(self):
  self.seed();r=self.client.post('/api/pretrained',json={'asset':'BTC','step':3600,'horizon':1});self.assertEqual(r.status_code,200);mid=r.json()['id']
  with patch('extensions.chronos_price',return_value=(130.,140.,150.)) as mock:
   p=self.client.post('/api/predict',json={'model':mid});self.assertEqual(p.status_code,200,p.text);self.client.post('/api/predict',json={'model':mid});self.assertEqual(mock.call_count,1)
  f=self.client.get('/api/state').json()['forecasts'][0];self.assertEqual((f['low'],f['predicted'],f['high']),(130,140,150))
 def test_deployment_and_auto_cycle(self):
  self.seed();mid=self.client.post('/api/pretrained',json={}).json()['id'];self.assertEqual(self.client.put('/api/deployment',json={'model':mid,'enabled':True}).status_code,200)
  s=app.config();s['auto_predict']=True;self.client.put('/api/settings',json=s)
  with patch('app.collect'),patch('extensions.chronos_price',return_value=(130.,140.,150.)):app.cycle();app.cycle()
  state=self.client.get('/api/state').json();self.assertEqual(state['deployments'],[mid]);self.assertEqual(len(state['forecasts']),1)
 def test_alert_quality_technical(self):
  end=self.seed();self.client.post('/api/alerts',json={'asset':'BTC','threshold':1,'direction':'above'});app.check_alerts();self.assertIsNotNone(self.client.get('/api/state').json()['alerts'][0]['triggered']);self.assertEqual(self.client.get('/api/quality').json()[0]['missing'],0);self.assertEqual(self.client.get('/api/technical/BTC').status_code,200)
  with app.db() as c:c.execute('DELETE FROM candles WHERE t=?',(end-100*3600,))
  self.assertEqual(self.client.get('/api/quality').json()[0]['missing'],1)
 def test_frozen_backtest(self):
  end=self.seed();cutoff=end-100*3600;r=self.client.post('/api/train',json={'asset':'BTC','step':3600,'horizon':2,'kind':'ridge','cutoff':cutoff});self.assertEqual(r.status_code,200,r.text)
  b=self.client.post('/api/backtest',json={'model':r.json()['id'],'min_return':0});self.assertEqual(b.status_code,200,b.text);d=b.json();self.assertGreater(d['first_origin'],cutoff);self.assertGreater(d['samples'],0);self.assertEqual(len(self.client.get('/api/state').json()['experiments']),1)
  self.assertTrue(all(a['target']<=b['origin'] for a,b in zip(d['trades'],d['trades'][1:])))
  self.assertTrue(d['trades'])
  self.assertTrue(all(t['entry_at']==t['origin'] for t in d['trades']))
  delayed=self.client.post('/api/backtest',json={'model':r.json()['id'],'min_return':0,'entry_delay_bars':1})
  self.assertEqual(delayed.status_code,200,delayed.text)
  dd=delayed.json()
  self.assertEqual(dd['entry_delay_bars'],1)
  self.assertTrue(dd['trades'])
  self.assertTrue(all(t['entry_at']==t['origin']+3600 and t['entry_at']<t['target'] for t in dd['trades']))
  self.assertEqual(self.client.post('/api/backtest',json={'model':r.json()['id'],'entry_delay_bars':2}).status_code,400)
 def test_accuracy_and_repair(self):
  end=self.seed();target=end-3600
  with app.db() as c:
   c.execute('INSERT INTO forecasts(model,asset,step,issued,origin,target,reference,predicted) VALUES(?,?,?,?,?,?,?,?)',('test','BTC',3600,target-3599,target-3600,target,100,110));fid=c.execute('SELECT id FROM forecasts').fetchone()[0];c.execute('INSERT INTO intervals VALUES(?,?,?)',(fid,90,200))
  with patch('app.collect') as coll:r=self.client.post('/api/repair',json={'forecast':fid});self.assertEqual(r.status_code,200);coll.assert_called_once_with('BTC',3600,end=target)
  a=self.client.get('/api/accuracy').json()[0];self.assertEqual(a['count'],1);self.assertEqual(a['coverage'],1)
 def test_missing_optional_model_dependency(self):
  self.seed();mid=self.client.post('/api/pretrained',json={}).json()['id']
  with patch('extensions.chronos_price',side_effect=ImportError('no torch')):self.assertEqual(self.client.post('/api/predict',json={'model':mid}).status_code,503)
  self.assertEqual(self.client.get('/api/state').json()['forecasts'],[])
 def test_provider_failure(self):
  with patch('app.httpx.get',side_effect=RuntimeError('offline')):
   self.assertEqual(self.client.get('/api/intelligence/news').json()['data'],[]);self.assertIsNotNone(self.client.get('/api/sentiment').json()['error'])
