import tempfile,time,unittest,math
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import app
class Core(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.p=patch.object(app,'DATA',Path(self.tmp.name));self.p.start();app.init();self.client=TestClient(app.app)
 def tearDown(self):self.p.stop();self.tmp.cleanup()
 def seed(self):
  step=3600;end=int(time.time())//step*step;start=end-400*step
  with app.db() as c:
   for i in range(400):
    p=100+i*.1+math.sin(i/5);c.execute('INSERT INTO candles VALUES(?,?,?,?,?,?,?,?)',('BTC',step,start+i*step,p,p+1,p-1,p,100+i%10))
  return end
 def test_settings(self):
  s=self.client.get('/api/state').json()['settings'];s['theme']='dark';self.assertEqual(self.client.put('/api/settings',json=s).status_code,200);self.assertEqual(app.config()['theme'],'dark')
 def test_invalid_asset(self):self.assertEqual(self.client.get('/api/market/ZZZ').status_code,400)
 def test_training_and_inference(self):
  end=self.seed();r=self.client.post('/api/train',json={'asset':'BTC','step':3600,'horizon':1,'kind':'ridge','cutoff':end-3600});self.assertEqual(r.status_code,200,r.text);mid=r.json()['id'];p=self.client.post('/api/predict',json={'model':mid});self.assertEqual(p.status_code,200,p.text);self.assertEqual(p.json()['target'],end+3600);self.client.post('/api/predict',json={'model':mid});self.assertEqual(len(self.client.get('/api/state').json()['forecasts']),1);self.assertEqual(app.evaluate(),0)
 def test_evaluation_exact_timestamp(self):
  end=self.seed();target=end-3600
  with app.db() as c:c.execute('INSERT INTO forecasts(model,asset,step,issued,origin,target,reference,predicted) VALUES(?,?,?,?,?,?,?,?)',('test','BTC',3600,target-3601,target-3600,target,100,110))
  self.assertEqual(app.evaluate(),1);f=self.client.get('/api/state').json()['forecasts'][0];self.assertEqual(f['actual'],app.candle_rows('BTC',3600)[-2]['c']);self.assertEqual(app.evaluate(),0)
 def test_collection_filters(self):
  end=int(time.time())//3600*3600
  class Response:
   def raise_for_status(self):pass
   def json(self):return [[end-3600,9,12,10,11,4],[end,9,12,10,11,4],[end-7200,12,9,10,11,4]]
  with patch('app.httpx.get',return_value=Response()):self.assertEqual(app.collect('BTC',3600),1);app.collect('BTC',3600)
  self.assertEqual(len(app.candle_rows('BTC',3600)),1)
 def test_home(self):self.assertEqual(self.client.get('/').status_code,200);self.assertEqual(self.client.get('/static/app.js').status_code,200)
if __name__=='__main__':unittest.main()
