// Rendering smoke test with a minimal DOM stub. Not a real browser test.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const nodes=new Map(),element=()=>({textContent:'',innerHTML:'',classList:{toggle(){},remove(){},add(){}},querySelectorAll:()=>[]});
const context=vm.createContext({console,document:{hidden:false,body:element(),getElementById(id){if(!nodes.has(id))nodes.set(id,element());return nodes.get(id)},querySelectorAll:()=>[]},fetch:()=>new Promise(()=>{}),setInterval:()=>0,alert(){},confirm:()=>false});
vm.runInContext(fs.readFileSync('static/advanced.js','utf8'),context);vm.runInContext(fs.readFileSync('static/app.js','utf8'),context);
let result=vm.runInContext(`{

nav=()=>{};loadExtra=()=>{};bind=()=>{};
state={settings:{watchlist:['BTC','ETH','ADA'],theme:'light',monitor:false,threads:2,auto_predict:false,refresh_seconds:300,intelligence_monitor:false,pause_on_battery:true,min_free_ram_mb:0,browser_notifications:false,inference_device:'cpu'},coverage:[],models:[],forecasts:[],deployments:[],alerts:[],ai_alerts:[],quotes:[],experiments:[],storage_bytes:0,logs:[]};
let count=0,fail=[];
function fixture(route){if(route==='/api/portfolio')return {cash:10000,initial_cash:10000,equity:10000,return:0,positions:[],trades:[]};if(route==='/api/credentials')return {coingecko:false,fred:false,coinglass:false};if(route==='/api/system/resources')return {disk_free:1024,cpu_count:4,model_busy:false};if(route?.includes('/api/intelligence/')||route==='/api/sentiment')return {data:[],error:'Test fixture: provider unavailable',retrieved_at:1};if(route?.includes('/api/technical/'))return {close:100,sma20:100,rsi14_simple:50,return_24_candles:0,last_close:1,consecutive:true};return []}
for(let [p,ts] of Object.entries(pages))for(let t of ts){page=p;tab=t;extraData=fixture(extraRoute());extraError='';try{render();let h=$('content').innerHTML;if(!h||h.includes('Planned capability'))throw Error('Unimplemented render branch');count++}catch(e){fail.push(p+' / '+t+': '+e.message)}}
({count,fail});
}`,context);console.log(result);assert.equal(result.count,64);assert.equal(result.fail.length,0);
const chartChecks=vm.runInContext(`{

chartRange=300;chartOffset=0;chartType='line';step=3600;
let fixtureRows=[{t:3600,step:3600,o:.12345,h:.125,l:.12,c:.12345},{t:7200,step:3600,o:.124,h:.126,l:.123,c:.124},{t:18000,step:3600,o:.125,h:.127,l:.123,c:.125},{t:21600,step:3600,o:0,h:0,l:0,c:0}];
let line=chart(fixtureRows);chartType='candles';let candle=chart(fixtureRows);let flat=chart([fixtureRows[0]]);({line,candle,flat});
}`,context);
assert(chartChecks.line.includes('2 missing intervals'));assert(chartChecks.line.includes('<polyline'));assert(chartChecks.line.includes('<circle'));assert(!chartChecks.line.includes('NaN'));assert(chartChecks.candle.includes('0.12345'));assert.equal((chartChecks.candle.match(/class="candle-hit"/g)||[]).length,3);assert(!chartChecks.flat.includes('NaN'));console.log('Chart gap, precision, OHLC and flat-range checks passed');

const dashboardChecks=vm.runInContext(`{

page='Dashboard';tab='Market Overview';dashboardLoading=false;dashboardLoaded=Date.now();dashboardEdit=false;
dashboardLayout=[{id:'watch',x:0,y:0,w:6,h:8},{id:'market',x:6,y:0,w:8,h:6},{id:'news',x:14,y:0,w:10,h:8},{id:'signals',x:6,y:8,w:8,h:6},{id:'outlook',x:14,y:8,w:10,h:6}];dashSave();state.settings.watchlist=['BTC','ADA'];state.quotes=[{asset:'ADA',price:.123456,marked_at:1700000000}];
state.forecasts=[{asset:'ADA',model:'test-model',origin:1700000000,target:Date.now()/1000+7200,issued:1700000000,reference:.1,predicted:.12,actual:null}];
dashboardData={sentiment:{error:'Provider unavailable'},signals:{value:[]},accuracy:{value:[]},portfolio:{value:{equity:10000,cash:10000,return:0,positions:[]}},news:{value:{data:[{title:'<script>unsafe</script>',domain:'test',seendate:'fixture'}]}},events:{value:[]},resources:{value:{model_busy:false,cpu_count:4}},jobs:{value:[]}};
render();let all=$('content').innerHTML;dashboardLayout=dashboardLayout.slice(0,2);dashSave();render();let custom=$('content').innerHTML;dashboardEdit=true;render();let edit=$('content').innerHTML;
({all,custom,edit});
}`,context);
assert(dashboardChecks.all.includes('0.123456'));assert(dashboardChecks.all.includes('Provider unavailable'));assert(dashboardChecks.all.includes('&lt;script&gt;unsafe&lt;/script&gt;'));assert(!dashboardChecks.all.includes('<script>unsafe</script>'));assert(dashboardChecks.all.includes('No active forecasts pass the research gate'));assert(dashboardChecks.all.includes('AI market outlook'));assert(!dashboardChecks.custom.includes('AI market outlook'));assert(dashboardChecks.custom.indexOf('Watchlist')<dashboardChecks.custom.indexOf('Market intelligence'));assert(dashboardChecks.edit.includes('Layout editor'));console.log('Dashboard real-data, empty-state, escaping and customization rendering checks passed');

const monitorChecks=vm.runInContext(`{

executionData={active:{kind:'Training',asset:'ADA',algorithm:'ridge',stage:'Fitting model',elapsed_seconds:65,started_at:1,status:'running'},last:null};
executionConfig={interval:2,showLast:true,showDetails:true};let running=executionHtml();
executionData={active:null,last:{kind:'Prediction',status:'failed',elapsed_seconds:3}};let failed=executionHtml();
executionConfig.showLast=false;let idle=executionHtml();let settings=widgetSettingsHtml();
({running,failed,idle,settings});
}`,context);
assert(monitorChecks.running.includes('Running · Training'));assert(monitorChecks.running.includes('ADA'));assert(monitorChecks.running.includes('0h 1m 5s'));assert(monitorChecks.running.includes('Progress percentage unavailable'));assert(monitorChecks.failed.includes('Prediction failed'));assert(monitorChecks.idle.includes('No active model operation'));assert(monitorChecks.settings.includes('executionInterval'));console.log('Execution monitor rendering checks passed');

const errorChecks=vm.runInContext(`{
({provider:errorHint('HTTPStatusError: provider request failed','provider'),execution:errorHint('Not Found','execution'),escaped:errorHint('<script>bad</script>'),rate:friendlyError('429 Too Many Requests')})
}`,context);assert(errorChecks.provider.includes('Market information is temporarily unavailable.'));assert(errorChecks.provider.includes('data-error-detail="HTTPStatusError: provider request failed"'));assert(errorChecks.execution.includes('Restart Crypto Lab after updating.'));assert(!errorChecks.escaped.includes('<script>'));assert(errorChecks.rate.includes('Too many requests'));console.log('Friendly error and technical tooltip checks passed');

const layoutChecks=vm.runInContext(`{

dashboardLayout=dashDefaults();dashSave();dashboardEdit=false;dashFocus=null;
let defaults=dashValid(dashboardLayout),options=Object.values(dashSizes).every(a=>a.length>=2),collision=!dashFits(dashboardLayout,{id:'news',x:0,y:0,w:8,h:8}),boundary=!dashFits([],{id:'news',x:23,y:13,w:8,h:8});
let invalid=!dashValid([...dashboardLayout,dashboardLayout[0]]);let beforeMove=JSON.stringify(dashboardLayout);dashUpdate('chart','move',{x:8,y:6});let rejected=dashValid(dashboardLayout);
dashUpdate('chart','remove');dashUpdate('watch','add');let after=dashValid(dashboardLayout)&&dashboardPrefs.includes('watch');dashFocus='watch';render();let expanded=$('content').innerHTML.includes('Close expanded widget');
({defaults,options,collision,boundary,invalid,rejected,after,expanded});
}`,context);
assert(Object.values(layoutChecks).every(Boolean),JSON.stringify(layoutChecks));console.log('Bounded layout, size options, collision and expanded view checks passed');

assert(!/\btitle=/.test(errorChecks.provider));assert(errorChecks.provider.includes('<svg'));assert(errorChecks.provider.includes('aria-expanded="false"'));console.log('Single custom tooltip and accessible icon markup checks passed');

const editorChecks=vm.runInContext(`{
dashboardLayout=dashDefaults();dashSave();let before=dashEditor();dashUpdate('execution','remove');let removed=!dashboardPrefs.includes('execution')&&dashEditor().includes('data-dash-preset="execution"');dashboardLayout=[{id:'execution',x:0,y:0,w:8,h:4}];dashSave();dashUpdate('execution','resize',{w:10,h:6});let resized=dashboardLayout[0].w===10&&dashboardLayout[0].h===6;({before,removed,resized});
}`,context);assert(editorChecks.before.includes('data-dash-remove="execution"'));assert(editorChecks.before.includes('data-dash-preset="execution"'));assert(editorChecks.removed&&editorChecks.resized);console.log('Widget manager remove and resize checks passed');

const refineChecks=vm.runInContext(`{

dashboardLayout=[{id:'execution',x:0,y:0,w:8,h:6},{id:'portfolio',x:8,y:0,w:8,h:6}];dashSave();dashboardEdit=true;dashFocus=null;
dashUpdate('execution','move',{x:8,y:0});let moved=dashboardLayout[0].x===8&&dashboardLayout[1].x!==8&&dashValid(dashboardLayout);
let markup=dashCard('execution','Execution monitor','<button>Test</button>',dashLink('Activity Logs','System Events','Activity'));
let isolated=markup.includes('inert aria-hidden="true"')&&!markup.includes('data-dash-page')&&!markup.includes('data-dash-expand');
let icons=dashEditor().includes(dashTrash)&&dashControls('execution').includes(dashTrash);let shape=dashSizes.chart.every(([w,h])=>w>h)&&dashSizes.watch.some(([w,h])=>w===h);
({moved,isolated,icons,shape});
}`,context);assert(Object.values(refineChecks).every(Boolean),JSON.stringify(refineChecks));console.log('Widget reflow, editing isolation, trash icon and shape checks passed');

const directChecks=vm.runInContext(`{

dashboardLayout=[{id:'execution',x:6,y:4,w:8,h:4}];dashSave();dashboardEdit=true;
const a=dashboardLayout[0],east=dashSnapResize(a,'e',2,0),northwest=dashSnapResize(a,'nw',-2,-2);
const markup=dashCard('execution','Execution monitor','<button>Normal control</button>','');
const allPresets=dashboardWidgets.every(([id])=>dashSizes[id].every(([w,h])=>dashEditor().includes('data-dash-preset="'+id+'" data-w="'+w+'" data-h="'+h+'"')));
({allPresets,east:east.w===10&&east.h===4,northwest:northwest.w===10&&northwest.h===6&&northwest.x===4&&northwest.y===2,handles:(markup.match(/data-dash-edge=/g)||[]).length===8,noOldControls:!markup.includes('data-dash-grab')&&!markup.includes('data-dash-position'),minimum:Object.entries(dashSizes).every(([id,sizes])=>id==='chart'||sizes.every(([w,h])=>Math.max(w,h)>=6))});
}`,context);assert(Object.values(directChecks).every(Boolean),JSON.stringify(directChecks));console.log('Direct manipulation size preset, resize anchor and minimum axis checks passed');

const freeResizeChecks=vm.runInContext(`{

const item={id:'execution',x:6,y:4,w:8,h:4},e=dashSnapResize(item,'e',1,0),s=dashSnapResize(item,'s',0,1),w=dashSnapResize(item,'w',1,0),n=dashSnapResize(item,'n',0,-1),nw=dashSnapResize(item,'nw',-1,-1),big=dashSnapResize(item,'se',100,100),small=dashSnapResize(item,'se',-100,-100);
({intermediate:e.w===9&&e.h===4&&s.w===8&&s.h===5,anchor:w.x===7&&w.w===7&&n.y===3&&n.h===5&&nw.x===5&&nw.y===3&&nw.w===9&&nw.h===5,max:big.w===10&&big.h===6,min:Math.max(small.w,small.h)===6,valid:dashFits([],e)&&dashValid([nw]),invalid:!dashSizeAllowed('execution',5,5)&&!dashSizeAllowed('execution',11,6)&&!dashSizeAllowed('chart',11,8),allPresets:Object.entries(dashSizes).every(([id,sizes])=>sizes.every(([w,h])=>dashSizeAllowed(id,w,h)))});
}`,context);assert(Object.values(freeResizeChecks).every(Boolean),JSON.stringify(freeResizeChecks));console.log('Free resize, anchored edges and per-widget limits passed');

const autoFitChecks=vm.runInContext(`{

const layout=[{id:'chart',x:0,y:0,w:24,h:10},{id:'portfolio',x:0,y:10,w:10,h:4},{id:'alerts',x:10,y:10,w:7,h:4}];
const p=dashAutoPlace(layout,'market');
const exact=p&&p.x===17&&p.y===10&&p.w===7&&p.h===4;
const noPreset=dashSizes.market.every(([w,h])=>!dashPlace(layout,'market',w,h));
dashboardLayout=layout.map(a=>({...a}));dashSave();dashboardEdit=true;dashFocus=null;
const addButton=dashEditor().includes('data-dash-auto-add="market"');dashUpdate('market','add');
const inserted=dashValid(dashboardLayout)&&dashboardLayout.some(a=>a.id==='market'&&a.w===7&&a.h===4);
const unchanged=layout.every(a=>JSON.stringify(dashboardLayout.find(v=>v.id===a.id))===JSON.stringify(a));
const duplicate=dashAutoPlace(dashboardLayout,'market')===null;
const blocked=dashAutoPlace(dashboardLayout,'execution')===null;
({exact,noPreset,addButton,inserted,unchanged,duplicate,blocked});
}`,context);assert(Object.values(autoFitChecks).every(Boolean),JSON.stringify(autoFitChecks));console.log('Automatic custom widget fitting passed');

const polishChecks=vm.runInContext(`{
page='Dashboard';tab='Market Overview';dashboardEdit=true;dashLibraryOpen=false;let collapsed=dashEditor();dashLibraryOpen=true;let opened=dashEditor();page='Predictions';tab='Forecast Calibration';let calibration=release15Panel();page='Markets';tab='On-chain';let pit=release15Panel();({count:assets.length,unique:new Set(assets.map(a=>a[0])).size,shib:assets.some(a=>a[0]==='SHIB'),cap:compactUsd(2052999275395.43),volume:compactUsd(108600000000),missing:compactUsd(null),zero:compactUsd(0),collapsed:collapsed.includes('id="dashLibrary" hidden'),opened:opened.includes('aria-expanded="true"'),calibration:calibration.includes('toolbar form-actions'),pit:pit.includes('class="form-field"')&&pit.includes('toolbar form-actions')});
}`,context);assert.equal(polishChecks.count,20);assert.equal(polishChecks.unique,20);assert(polishChecks.shib);assert.equal(polishChecks.cap,'$2.05T');assert.equal(polishChecks.volume,'$108.60B');assert.equal(polishChecks.missing,'—');assert.equal(polishChecks.zero,'$0.00');assert(polishChecks.collapsed&&polishChecks.opened&&polishChecks.calibration&&polishChecks.pit);console.log('Asset catalog, compact metrics and form/editor markup passed');

const resilienceChecks=vm.runInContext(`{
extraError='';extraData={unexpected:true};dashboardData.bad={value:{unexpected:true}};({extra:extra(d=>d.map(x=>x)),dash:dashRemote('bad',d=>d.map(x=>x)),good:dashRemote('bad',()=>'<p>OK</p>')});
}`,context);assert(resilienceChecks.extra.includes('Unable to load this information'));assert(resilienceChecks.dash.includes('Unable to load this information'));assert(resilienceChecks.good.includes('OK'));console.log('Malformed response isolation passed');

const chartLayoutChecks=vm.runInContext(`{
chartType='line';chartRange=120;chartOffset=0;
const chartMarkup=chart([{t:3600,step:3600,o:100,h:102,l:99,c:101},{t:7200,step:3600,o:101,h:103,l:100,c:102}]);
({responsive:chartMarkup.includes('preserveAspectRatio="none"'),paging:chartMarkup.includes('class="chart-paging"'),summary:chartMarkup.includes('chart-window-summary'),readout:chartMarkup.includes('chart-readout'),footnote:chartMarkup.includes('chart-footnote'),hits:(chartMarkup.match(/class="candle-hit"/g)||[]).length===2});
}`,context);assert(Object.values(chartLayoutChecks).every(Boolean),JSON.stringify(chartLayoutChecks));console.log('Responsive chart markup and controls passed');
