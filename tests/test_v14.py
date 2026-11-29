import unittest,time,json,datetime
from unittest.mock import patch
import app,maintenance,execution,financial,model_validation,test_core

class V14(unittest.TestCase):
 setUp=test_core.Core.setUp
 tearDown=test_core.Core.tearDown
 seed=test_core.Core.seed
 def test_cached_market_limit_and_complete_candles(self):
  end=self.seed()
  with app.db() as c:c.execute('INSERT INTO candles VALUES(?,?,?,?,?,?,?,?)',('BTC',3600,end,100,101,99,100,1))
  with patch('app.collect') as collect:
   r=self.client.get('/api/market/BTC?step=3600&limit=25&refresh=false');self.assertEqual(r.status_code,200,r.text);d=r.json();self.assertEqual(len(d['candles']),25);self.assertEqual(d['candles'][-1]['t'],end-3600);self.assertEqual(d['asset'],'BTC');self.assertTrue(d['cached']);collect.assert_not_called()
  self.assertEqual(self.client.get('/api/market/BTC?limit=3001').status_code,400)
 def test_gap_repair(self):
  end=self.seed();missing=end-3*3600
  with app.db() as c:c.execute('DELETE FROM candles WHERE t=?',(missing,))
  def collect(asset,step,batches,end):
   self.assertEqual(end,missing+step)
   with app.db() as c:c.execute('INSERT INTO candles VALUES(?,?,?,?,?,?,?,?)',(asset,step,missing,100,101,99,100,1))
   return 1
  with patch('app.collect',side_effect=collect):r=self.client.post('/api/gap-repair',json={'asset':'BTC','step':3600})
  self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['remaining'],0);self.assertEqual(r.json()['windows'],1)
 def test_history_pause_resume_and_skip_complete(self):
  end=self.seed();body={'asset':'BTC','step':3600,'start':end-400*3600,'end':end}
  with patch('maintenance.start_job'):
   r=self.client.post('/api/history-jobs',json=body);self.assertEqual(r.status_code,200,r.text);mid=r.json()['id'];self.assertEqual(self.client.post('/api/history-jobs',json=body).status_code,409);self.assertEqual(self.client.post('/api/history-jobs/'+mid+'/pause').status_code,200)
   maintenance.worker(app,mid);self.assertEqual(maintenance.job_rows(app)[0]['status'],'paused');self.assertEqual(self.client.post('/api/history-jobs/'+mid+'/resume').status_code,200)
  with patch('app.collect') as collect:maintenance.worker(app,mid);collect.assert_not_called()
  d=maintenance.job_rows(app)[0];self.assertEqual(d['status'],'complete');self.assertEqual(d['stored'],400);self.assertEqual(d['windows'],2)
 def test_history_failed_cursor_resumes(self):
  end=self.seed();mid=maintenance.create_job(app,maintenance.HistoryRequest(start=end-500*3600,end=end))
  with patch('app.collect',side_effect=TimeoutError):maintenance.worker(app,mid)
  d=maintenance.job_rows(app)[0];self.assertEqual(d['status'],'failed');self.assertEqual(d['cursor'],end-299*3600)
  with patch('maintenance.start_job'):maintenance.change_job(app,mid,'resume')
  maintenance.recover_interrupted(app);self.assertEqual(maintenance.job_rows(app)[0]['status'],'paused')
 def test_conditional_training_consent_and_evidence(self):
  end=self.seed();cutoff=end-200*3600
  with app.db() as c:
   c.execute('INSERT INTO models VALUES(?,?,?,?,?,?,?)',('champ','BTC',3600,1,'ridge',cutoff,'{}'));c.execute('INSERT INTO deployments VALUES(?,1)',('champ',))
  body={'model':'champ','enabled':True};self.assertEqual(self.client.put('/api/retrain-policy',json=body).status_code,400);self.assertEqual(self.client.put('/api/retrain-policy',json=body|{'confirm':True}).status_code,200)
  with patch('app.retrain') as train:maintenance.run_retrain(app);train.assert_not_called()
  with app.db() as c:
   c.execute('UPDATE retrain_policies SET last_checked=0')
   for i in range(30):
    t=end-(31-i)*3600;cur=c.execute('INSERT INTO forecasts(model,asset,step,issued,origin,target,reference,predicted,actual) VALUES(?,?,?,?,?,?,?,?,?)',('champ','BTC',3600,t,t,t+3600,100,90,110));c.execute('INSERT INTO forecast_evaluations VALUES(?,?)',(cur.lastrowid,t+3600))
  with patch('app.retrain',return_value={'id':'new-candidate'}) as train:maintenance.run_retrain(app);train.assert_called_once();self.assertEqual(train.call_args.args[0].cutoff,end)
  policy=self.client.get('/api/retrain-policy').json()[0];self.assertEqual(policy['candidate'],'new-candidate');self.assertFalse(policy['enabled']);self.assertEqual(self.client.get('/api/state').json()['deployments'],['champ'])
 def test_model_check_no_live_forecast(self):
  end=self.seed();r=self.client.post('/api/train',json={'asset':'BTC','step':3600,'horizon':3,'kind':'ridge','cutoff':end-60*3600});self.assertEqual(r.status_code,200,r.text);mid=r.json()['id']
  self.assertEqual(self.client.post('/api/model-checks',json={'model':mid}).status_code,400)
  r=self.client.post('/api/model-checks',json={'model':mid,'mode':'historical','confirm':True,'samples':5});self.assertEqual(r.status_code,200,r.text);d=r.json();self.assertEqual(d['status'],'passed',d);self.assertEqual(len(d['samples']),5);self.assertTrue(all(a['target']<=b['origin'] for a,b in zip(d['samples'],d['samples'][1:])));self.assertEqual(self.client.get('/api/state').json()['forecasts'],[])
 def test_risk_reliability_bins(self):
  p={'profit':.7,'loss':.1,'neither':.1,'ambiguous':.1};prior=dict.fromkeys(financial.CLASSES,.25);rows=[{'model':'m','origin':i*10,'target':i*10+20,'issued':i*10,'evaluated':i*10+20,'details':json.dumps({'probabilities':p,'prior':prior}),'outcome':'profit'} for i in range(1,5)]
  r=model_validation.risk_scores(rows)[0];self.assertEqual(r['count'],4);self.assertEqual(r['nonoverlap_count'],2);b=next(x for x in r['bins'] if x['class']=='profit');self.assertEqual(b['observed_fraction'],1);self.assertFalse(b['adequate_sample'])
 def test_execution_conservative(self):
  self.assertEqual(execution.exit_trade([{'o':100,'h':110,'l':90,'c':105}],100,.05,.05),(0,95,'ambiguous: stop first'))
  self.assertEqual(execution.exit_trade([{'o':90,'h':100,'l':89,'c':99}],100,.05,.05),(0,90,'stop gap'))
  self.assertEqual(execution.exit_trade([{'o':100,'h':110,'l':90,'c':105}],100,0,0),(0,105,'horizon close'))
 def test_provider_history_not_backdated(self):
  end=int(time.time())//86400*86400;start=end-2*86400;iso=datetime.datetime.fromtimestamp(start,datetime.timezone.utc).isoformat()
  class R:
   def raise_for_status(self):pass
   def json(self):return {'data':[{'asset':'btc','time':iso,'AdrActCnt':'100','TxCnt':'20'}]}
  with patch('app.httpx.get',return_value=R()):r=self.client.post('/api/historical-metrics',json={'feed':'onchain','asset':'BTC','start':start,'end':end})
  self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['received'],2);self.assertEqual(len(self.client.get('/api/historical-metrics?feed=onchain&asset=BTC').json()),2)
  with app.db() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM snapshots').fetchone()[0],0)
 def test_headline_classification_explicit_and_validated(self):
  app.store_snapshot('news',[{'title':'Test fixture headline','domain':'example.test'}]);self.assertEqual(self.client.post('/api/headline-review',json={'model':'local'}).status_code,400)
  class R:
   def raise_for_status(self):pass
   def json(self):return {'message':{'content':json.dumps({'items':[{'id':0,'tone':'neutral','topic':'market'}]})}}
  with patch('app.httpx.post',return_value=R()) as post:r=self.client.post('/api/headline-review',json={'model':'local','confirm':True})
  self.assertEqual(r.status_code,200,r.text);self.assertEqual(post.call_args.args[0],'http://127.0.0.1:11434/api/chat');self.assertEqual(r.json()['items'][0]['tone'],'neutral');self.assertEqual(len(self.client.get('/api/headline-review').json()),1)
