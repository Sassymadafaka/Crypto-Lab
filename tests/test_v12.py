import io,json,math,time,unittest,zipfile
from unittest.mock import patch
import test_core,app,financial,operations

class V12(unittest.TestCase):
 setUp=test_core.Core.setUp
 tearDown=test_core.Core.tearDown
 seed=test_core.Core.seed
 def test_paper_ledger_and_validation(self):
  self.seed();self.assertEqual(self.client.post('/api/portfolio/capital',json={'cash':5000}).status_code,200)
  b={'asset':'BTC','side':'buy','quantity':1,'fee_bps':20};r=self.client.post('/api/portfolio/trade',json=b);self.assertEqual(r.status_code,200,r.text);d=r.json();price=d['positions'][0]['price'];self.assertAlmostEqual(d['cash'],5000-price*1.002)
  self.assertEqual(self.client.post('/api/portfolio/trade',json=b|{'side':'sell','quantity':2}).status_code,400)
  d=self.client.post('/api/portfolio/trade',json=b|{'side':'sell'}).json();self.assertFalse(d['positions']);self.assertAlmostEqual(d['cash'],5000-price*.004);self.assertEqual(self.client.post('/api/portfolio/capital',json={'cash':1}).status_code,409)
 def test_paper_equity_history_with_missing_marks(self):
  midnight=int(time.time())//86400*86400
  with app.db() as c:
   c.executemany('INSERT INTO paper_trades(t,asset,side,qty,price,fee,cash_after) VALUES(?,?,?,?,?,?,?)',[
    (midnight-2*86400-60,'BTC','buy',1,100,1,9899),
    (midnight-86400,'BTC','sell',1,120,1,10018)])
   c.execute('INSERT INTO candles VALUES(?,?,?,?,?,?,?,?)',('BTC',3600,midnight-2*86400-3600,110,110,110,110,1))
  rows=self.client.get('/api/portfolio?history=true').json()['history']
  self.assertEqual([row['equity'] for row in rows],[10009,None,10018])
  self.assertEqual([row['cash'] for row in rows],[9899,9899,10018])
 def test_validation_labels_end_before_final_holdout(self):
  end=self.seed()
  horizon=6
  result=self.client.post('/api/research',json={'mode':'features','horizon':horizon,'cutoff':end}).json()
  labels=400-24-horizon
  expected=int(labels*.8)-int(labels*.4)-horizon
  self.assertEqual([row['count'] for row in result['results']],[expected]*3)
 def test_model_review_excludes_late_forecasts(self):
  now=int(time.time())
  origin=now-7200
  with app.db() as c:
   c.execute('INSERT INTO models VALUES(?,?,?,?,?,?,?)',('review','BTC',3600,1,'ridge',0,'{}'))
   c.executemany('INSERT INTO forecasts(model,asset,step,issued,origin,target,reference,predicted,actual) VALUES(?,?,?,?,?,?,?,?,?)',[
    ('review','BTC',3600,origin,origin,origin+3600,100,105,105),
    ('review','BTC',3600,now,origin+3600,now,100,105,105)])
  review=self.client.get('/api/model-review').json()[0]
  self.assertEqual(review['samples'],1)
 def test_opt_in_model_promotion_uses_prospective_pairs(self):
  start=int(time.time())-40*3600
  with app.db() as c:
   for model in ('incumbent','challenger'):
    c.execute('INSERT INTO models VALUES(?,?,?,?,?,?,?)',(model,'BTC',3600,1,'ridge',0,'{}'))
    c.execute('INSERT INTO deployments VALUES(?,1)',(model,))
  body={'incumbent':'incumbent','challenger':'challenger'}
  with patch('app.time.time',return_value=start):
   r=self.client.post('/api/promotion-trials',json=body)
   self.assertEqual(r.status_code,200,r.text)
   self.assertEqual(self.client.post('/api/promotion-trials',json=body).status_code,409)
  def outcomes(hours):
   with app.db() as c:
    for hour in hours:
     origin=start+hour*3600
     for model,price in (('incumbent',102),('challenger',104)):
      c.execute('INSERT INTO forecasts(model,asset,step,issued,origin,target,reference,predicted,actual) VALUES(?,?,?,?,?,?,?,?,?)',
                (model,'BTC',3600,origin,origin,origin+3600,100,price,105))
  outcomes(range(-1,29))
  operations.evaluate_promotion_trials(app)
  self.assertEqual(self.client.get('/api/promotion-trials').json()[0]['status'],'active')
  outcomes((29,))
  operations.evaluate_promotion_trials(app)
  self.assertEqual(self.client.get('/api/promotion-trials').json()[0]['status'],'promoted')
  self.assertEqual(self.client.get('/api/state').json()['deployments'],['challenger'])
 def test_macro_backfill_preserves_vintage_release_boundaries(self):
  from datetime import datetime,timezone
  rows=[
   {'date':'2023-12-01','realtime_start':'2024-01-01','realtime_end':'2024-01-01','value':'100'},
   {'date':'2023-12-01','realtime_start':'2024-01-02','realtime_end':'2024-01-02','value':'200'}]
  with patch('app.provider_key',return_value='test-key'),patch('app.httpx.get') as fetch:
   fetch.return_value.json.return_value={'observations':rows,'count':len(rows)}
   body={'start':'2024-01-01','end':'2024-01-02'}
   for _ in range(2):
    result=self.client.post('/api/macro-vintages/backfill',json=body)
    self.assertEqual(result.status_code,200,result.text)
    self.assertEqual(result.json()['complete_days'],2)
   self.assertEqual(fetch.call_args.kwargs['params']['realtime_end'],'2024-01-02')
  records=self.client.get('/api/snapshots').json()
  self.assertEqual(records[0]['count'],2)
  builder=financial.FeatureBuilder(app,'BTC',3600,'external',['macro_vintage'])
  first=int(datetime(2024,1,2,12,tzinfo=timezone.utc).timestamp())
  def values(origin):
   base=[{'t':origin-(25-i)*3600,'c':100,'h':101,'l':99,'v':1} for i in range(25)]
   return builder.at(base)
  self.assertIsNone(values(first-3600))
  self.assertEqual(values(first)[-5:],[100]*5)
  self.assertEqual(values(first+23*3600)[-5:],[100]*5)
  self.assertEqual(values(first+24*3600)[-5:],[200]*5)
 def test_hybrid_forecast(self):
  self.seed();a=self.client.post('/api/pretrained',json={}).json()['id'];b=self.client.post('/api/pretrained',json={}).json()['id'];r=self.client.post('/api/hybrid',json={'first':a,'second':b,'weight':.25});self.assertEqual(r.status_code,200,r.text);mid=r.json()['id']
  with patch('extensions.chronos_price',side_effect=[(120,130,140),(140,150,160)]):p=self.client.post('/api/predict',json={'model':mid});self.assertEqual(p.status_code,200,p.text);self.assertEqual(p.json()['predicted'],145)
  f=self.client.get('/api/state').json()['forecasts'][0];self.assertIsNone(f['low'])
 def test_library_and_explicit_download(self):
  r=self.client.get('/api/model-library');self.assertEqual(r.status_code,200,r.text);self.assertEqual(len(r.json()),6);self.assertEqual(self.client.post('/api/model-library/download',json={'kind':'chronos2'}).status_code,400);self.assertEqual(self.client.post('/api/pretrained',json={'kind':'timestral28'}).status_code,409)
  with patch('extensions.worker',return_value={'path':str(app.DATA/'weights'),'revision':'abc123'}),patch('shutil.disk_usage',return_value=type('Disk',(),{'free':10**12})()):
   r=self.client.post('/api/model-library/download',json={'kind':'timestral28','confirm':True});self.assertEqual(r.status_code,200,r.text)
  self.seed();r=self.client.post('/api/pretrained',json={'kind':'timestral28'});self.assertEqual(r.status_code,200,r.text)
  with patch('extensions.foundation_price',return_value=(130,140,150)) as f:
   p=self.client.post('/api/predict',json={'model':r.json()['id']});self.assertEqual(p.status_code,200,p.text);f.assert_called_once()
 def test_research_real_folds(self):
  end=self.seed();r=self.client.post('/api/research',json={'asset':'BTC','step':3600,'horizon':1,'mode':'features','cutoff':end});self.assertEqual(r.status_code,200,r.text);d=r.json();self.assertEqual(len(d['results']),3);self.assertTrue(all(x['folds']==4 and x['count']>0 for x in d['results']));self.assertGreater(d['reserved_test_count'],0);self.assertEqual(len(self.client.get('/api/research').json()),1)
 def test_observed_snapshots_no_leakage(self):
  end=self.seed();rows=app.candle_rows('BTC',3600);orig=rows[-1]['t']+3600
  app.store_snapshot('sentiment',[{'timestamp':str(orig-3600),'value':'25'}],orig+1)
  builder=financial.FeatureBuilder(app,'BTC',3600,'external',['sentiment']);self.assertIsNone(builder.at(rows[-25:]))
  app.store_snapshot('sentiment',[{'timestamp':str(orig-3600),'value':'45'}],orig-1)
  builder=financial.FeatureBuilder(app,'BTC',3600,'external',['sentiment']);self.assertAlmostEqual(builder.at(rows[-25:])[-1],.45)
 def test_higher_timeframe_uses_only_completed_candles(self):
  end=self.seed();rows=app.candle_rows('BTC',3600)
  with app.db() as c:
   for step in (14400,86400):
    base=end//step*step-30*step
    for i in range(31):
     p=100+i;c.execute('INSERT INTO candles VALUES(?,?,?,?,?,?,?,?)',('BTC',step,base+i*step,p,p+1,p-1,p,100))
  b=financial.FeatureBuilder(app,'BTC',3600,'multi');v=b.at(rows[-25:]);self.assertEqual(len(v),24)
  with app.db() as c:c.execute('UPDATE candles SET c=99999 WHERE step=86400 AND t+step>?',(end,))
  self.assertEqual(v,financial.FeatureBuilder(app,'BTC',3600,'multi').at(rows[-25:]))
 def test_barrier_labels_and_exact_evaluation(self):
  self.assertEqual(financial.barrier_outcome([{'o':100,'h':106,'l':94}],100,.05,.05),'ambiguous');self.assertEqual(financial.barrier_outcome([{'o':106,'h':106,'l':94}],100,.05,.05),'profit')
  end=self.seed();origin=end-2*3600
  with app.db() as c:
   c.execute('INSERT INTO forecasts(model,asset,step,issued,origin,target,reference,predicted) VALUES(?,?,?,?,?,?,?,?)',('test','BTC',3600,origin,origin,end,100,110));fid=c.execute('SELECT id FROM forecasts').fetchone()[0];risk={'up':.1,'down':.1,'probabilities':dict.fromkeys(financial.CLASSES,.25),'prior':dict.fromkeys(financial.CLASSES,.25)};c.execute('INSERT INTO forecast_risk VALUES(?,?,NULL)',(fid,json.dumps(risk)));c.execute('DELETE FROM candles WHERE t=?',(origin,))
  self.assertEqual(app.evaluate(),1);self.assertIsNone(self.client.get('/api/state').json()['forecasts'][0]['risk_outcome'])
  with app.db() as c:c.execute('INSERT INTO candles VALUES(?,?,?,?,?,?,?,?)',('BTC',3600,origin,100,111,99,110,100))
  app.evaluate();self.assertEqual(self.client.get('/api/state').json()['forecasts'][0]['risk_outcome'],'profit');self.assertEqual(self.client.get('/api/risk-accuracy').json()[0]['count'],1)
 def test_financial_training_and_inference(self):
  # Controlled alternating market regimes, not real performance evidence.
  step=3600;end=int(time.time())//step*step
  with app.db() as c:
   for i in range(500):
    v=100+10*math.sin(i*.37);c.execute('INSERT INTO candles VALUES(?,?,?,?,?,?,?,?)',('BTC',step,end-(500-i)*step,v,v+.25,v-.25,v,100+i%17))
  r=self.client.post('/api/train',json={'asset':'BTC','step':step,'horizon':3,'kind':'financial','cutoff':end-step,'profit_barrier':.02,'loss_barrier':.02});self.assertEqual(r.status_code,200,r.text);mid=r.json()['id'];p=self.client.post('/api/predict',json={'model':mid});self.assertEqual(p.status_code,200,p.text);f=self.client.get('/api/state').json()['forecasts'][0];self.assertLessEqual(f['low'],f['predicted']);self.assertLessEqual(f['predicted'],f['high']);self.assertAlmostEqual(sum(json.loads(f['risk_details'])['probabilities'].values()),1)
 def test_signal_requires_prospective_evidence(self):
  end=self.seed();mid=self.client.post('/api/pretrained',json={}).json()['id'];self.client.put('/api/deployment',json={'model':mid,'enabled':True});self.client.post('/api/ai-alerts',json={'asset':'BTC','min_return':.01})
  with patch('extensions.chronos_price',return_value=(150,160,170)):self.client.post('/api/predict',json={'model':mid})
  r=self.client.get('/api/signals').json();self.assertEqual(r[0]['status'],'Insufficient evidence');self.assertIsNone(self.client.get('/api/ai-alerts').json()[0]['triggered'])
 def test_settings_and_backup_no_secrets(self):
  with patch.dict(app.SESSION_KEYS,{},clear=True):
   self.client.put('/api/credentials',json={'fred':'not-a-real-key-test'});self.assertTrue(self.client.get('/api/credentials').json()['fred']);self.assertNotIn('not-a-real-key-test',self.client.get('/api/state').text)
   r=self.client.get('/api/backup');self.assertEqual(r.status_code,200,r.text[:50]);z=zipfile.ZipFile(io.BytesIO(r.content));self.assertIn('data/lab.sqlite',z.namelist());self.assertNotIn(b'not-a-real-key-test',z.read('data/lab.sqlite'))
 def test_event_calendar(self):
  ics='BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART:20261130T133000Z\nSUMMARY:Employment report\nEND:VEVENT\nEND:VCALENDAR'
  response=type('Response',(),{'text':ics,'raise_for_status':lambda self:None})()
  with patch('app.httpx.get',return_value=response):
   self.assertEqual(self.client.post('/api/calendar/import-bls').json()['imported'],1);self.assertEqual(self.client.post('/api/calendar/import-bls').json()['imported'],0)
  self.assertEqual(self.client.get('/api/events').json()[0]['title'],'Employment report')
 def test_upgrade_database(self):
  self.seed();app.init();app.init();self.assertEqual(len(app.candle_rows('BTC',3600)),400);self.assertEqual(self.client.get('/api/portfolio').json()['cash'],10000)
 def test_one_time_final_holdout(self):
  end=self.seed();b={'mode':'features','cutoff':end,'score_final':True};r=self.client.post('/api/research',json=b);self.assertEqual(r.status_code,200,r.text);self.assertIn('final_test',r.json());self.assertEqual(self.client.post('/api/research',json=b).status_code,409)
 def test_4h_aggregation(self):
  end=self.seed();aligned=end//14400*14400
  with patch('app.httpx.get',side_effect=RuntimeError('not called')):
   # Feed an aligned hourly data fixture through the aggregation path without external requests.
   original=app.collect
   def collect_or_stub(asset,step,batches=1,end=None):
    if step==3600:return 0
    return original(asset,step,batches,end)
   with patch('app.collect',side_effect=collect_or_stub):n=app.collect('BTC',14400,end=aligned)
  self.assertGreater(n,0);rows=app.candle_rows('BTC',14400);self.assertTrue(all(r['t']%14400==0 and r['t']+14400<=aligned for r in rows));last=rows[-1];hourly=[r for r in app.candle_rows('BTC',3600) if last['t']<=r['t']<last['t']+14400];self.assertEqual(last['c'],hourly[-1]['c']);self.assertEqual(last['v'],sum(r['v'] for r in hourly))
 def test_desktop_optional_custom_models(self):
  import importlib.util
  end=self.seed()
  for kind in ('forest','xgboost','lightgbm'):
   if kind!='forest' and not importlib.util.find_spec(kind):continue
   with self.subTest(kind=kind):
    r=self.client.post('/api/train',json={'kind':kind,'cutoff':end-3600});self.assertEqual(r.status_code,200,r.text);p=self.client.post('/api/predict',json={'model':r.json()['id']});self.assertEqual(p.status_code,200,p.text)
 def test_offline_restore(self):
  from pathlib import Path
  from restore import restore
  self.seed();r=self.client.get('/api/backup');archive=app.DATA/'export.zip';archive.write_bytes(r.content);target=app.DATA/'restore-test';self.assertIsNone(restore(archive,target));self.assertTrue((target/'lab.sqlite').exists());self.assertIsNotNone(restore(archive,target))
