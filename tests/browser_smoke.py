"""Optional real Chromium smoke test. Synthetic fixture database only; no provider traffic.
Run: python -m pip install playwright ; python -m playwright install chromium ; python tests/browser_smoke.py
Set CRYPTOLAB_BROWSER_EXECUTABLE to use an already installed Chromium binary.
"""
import os,sys,tempfile,time,threading,math,socket,re,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app,httpx,uvicorn
from playwright.sync_api import sync_playwright,expect
from fastapi.testclient import TestClient

def main():
 with tempfile.TemporaryDirectory() as tmp,patch.object(app,'DATA',Path(tmp)),patch('app.collect',return_value=0),patch('app.httpx.get',side_effect=httpx.ConnectError('Provider intentionally disabled in browser test')):
  app.init();end=int(time.time())//3600*3600
  with app.db() as c:
   for asset,base in [('BTC',60000),('ADA',.24),('ETH',3000)]:
    for i in range(400):
     if i==380:continue
     price=base*(1+i*.0001+math.sin(i/7)*.008);c.execute('INSERT INTO candles VALUES(?,?,?,?,?,?,?,?)',(asset,3600,end-(400-i)*3600,price*.999,price*1.003,price*.997,price,100))
  sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close()
  server=uvicorn.Server(uvicorn.Config(app.app,host='127.0.0.1',port=port,log_level='error'));thread=threading.Thread(target=server.run,daemon=True);thread.start()
  try:
   for _ in range(100):
    if server.started:break
    time.sleep(.05)
   assert server.started,'Uvicorn did not start'
   with sync_playwright() as p:
    executable=os.getenv('CRYPTOLAB_BROWSER_EXECUTABLE');browser=p.chromium.launch(headless=True,**({'executable_path':executable} if executable else {}),args=['--no-sandbox','--disable-dev-shm-usage']);page=browser.new_page(viewport={'width':1365,'height':900});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    if os.getenv('CRYPTOLAB_TEST_INPROCESS'):
     client=TestClient(app.app)
     def request(url,options):
      if not str(url).startswith('/api/'):return {'ok':False,'data':{'detail':'Unexpected test request'}}
      r=client.request(options.get('method','GET'),url,content=options.get('body'),headers=options.get('headers',{}));return {'ok':r.is_success,'data':r.json()}
     page.expose_function('testBackendRequest',request)
     html=(app.ROOT/'static/index.html').read_text();html=re.sub(r'<script src="[^"]+"></script>','',html);page.set_content(html)
     page.evaluate("window.fetch=async(url,options={})=>{const r=await window.testBackendRequest(url,options);return {ok:r.ok,json:async()=>r.data}}")
     page.add_script_tag(path=str(app.ROOT/'static/advanced.js'));page.add_script_tag(path=str(app.ROOT/'static/app.js'))
    else:page.goto(f'http://127.0.0.1:{port}',wait_until='domcontentloaded')
    expect(page.locator('#status')).to_have_text('Local server online');expect(page.locator('.price-chart')).to_be_visible(timeout=15000)
    page.locator('#chartType').select_option('candles');expect(page.locator('.candle-hit').first).to_be_visible();page.locator('#chartRange').select_option('30');expect(page.locator('.candle-hit')).to_have_count(30)
    latest=page.locator('#chartReadout').inner_text();page.locator('#chartOlder').click();assert page.locator('#chartReadout').inner_text()!=latest;page.locator('#chartLatest').click();expect(page.locator('#chartReadout')).to_have_text(latest)
    page.locator('.candle-hit').first.hover();assert 'close · O' in page.locator('#chartReadout').inner_text()
    page.locator('button[data-page="Markets"]').click();page.locator('#asset').select_option('ADA');expect(page.locator('#content h2').first).to_have_text('ADA / USD');expect(page.locator('.price-chart')).to_be_visible(timeout=15000);assert '$0.' in page.locator('#chartReadout').inner_text()
    page.locator('#chartRange').select_option('120');expect(page.locator('.candle-hit')).to_have_count(120)
    shot=os.getenv('CRYPTOLAB_TEST_SCREENSHOT');
    if shot:page.screenshot(path=shot,full_page=True)
    page.locator('button[data-page="Data Centre"]').click();page.locator('#tabs button').get_by_text('Historical Data',exact=True).click();expect(page.locator('#startHistory')).to_be_visible();expect(page.locator('#extraRefresh')).to_be_visible()
    # Full browser navigation, allowing provider failures as explicit states.
    names=page.locator('button[data-page]').evaluate_all('(xs)=>xs.map(x=>x.dataset.page)');count=0
    for name in names:
     page.locator(f'button[data-page="{name}"]').click();tabs=page.locator('#tabs button').all_text_contents()
     for tab in tabs:
      page.locator('#tabs button').get_by_text(tab,exact=True).click();page.wait_for_timeout(40);assert 'Planned capability' not in page.locator('#content').inner_text(),(name,tab);count+=1
    assert count==63,count;assert not errors,errors
    page.set_viewport_size({'width':390,'height':844});page.evaluate("page='Markets';tab='Price Chart';render();loadMarket()");expect(page.locator('.price-chart')).to_be_visible(timeout=15000);assert page.locator('.price-chart-scroll').evaluate('(x)=>x.scrollWidth>=x.clientWidth');assert not errors,errors
    print(f'Chromium: {count} tabs, chart range/pan/hover, asset switch, mobile scroll, bulk history controls passed; no page errors')
    browser.close()
  finally:server.should_exit=True;thread.join(timeout=5)
if __name__=='__main__':main()
