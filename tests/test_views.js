// Rendering smoke test with a minimal DOM stub. Not a real browser test.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const nodes=new Map(),element=()=>({textContent:'',innerHTML:'',classList:{toggle(){},remove(){},add(){}},querySelectorAll:()=>[]});
const context=vm.createContext({console,document:{hidden:false,body:element(),getElementById(id){if(!nodes.has(id))nodes.set(id,element());return nodes.get(id)},querySelectorAll:()=>[]},fetch:()=>new Promise(()=>{}),setInterval:()=>0,alert(){},confirm:()=>false});
vm.runInContext(fs.readFileSync('static/advanced.js','utf8'),context);vm.runInContext(fs.readFileSync('static/app.js','utf8'),context);
let result=vm.runInContext(`
nav=()=>{};loadExtra=()=>{};bind=()=>{};
state={settings:{watchlist:['BTC','ETH','ADA'],theme:'light',monitor:false,threads:2,auto_predict:false,refresh_seconds:300,intelligence_monitor:false,pause_on_battery:true,min_free_ram_mb:0,browser_notifications:false,inference_device:'cpu'},coverage:[],models:[],forecasts:[],deployments:[],alerts:[],ai_alerts:[],quotes:[],experiments:[],storage_bytes:0,logs:[]};
let count=0,fail=[];
function fixture(route){if(route?.startsWith('/api/portfolio'))return {cash:10000,initial_cash:10000,equity:10000,return:0,positions:[],trades:[],history:[{t:86400,cash:10000,equity:null,return:null}]};if(route==='/api/credentials')return {coingecko:false,fred:false,coinglass:false};if(route==='/api/system/resources')return {disk_free:1024,cpu_count:4,model_busy:false};if(route?.includes('/api/intelligence/')||route==='/api/sentiment')return {data:[],error:'Test fixture: provider unavailable',retrieved_at:1};if(route?.includes('/api/technical/'))return {close:100,sma20:100,rsi14_simple:50,return_24_candles:0,last_close:1,consecutive:true};return []}
for(let [p,ts] of Object.entries(pages))for(let t of ts){page=p;tab=t;extraData=fixture(extraRoute());extraError='';try{render();let h=$('content').innerHTML;if(!h||h.includes('Planned capability'))throw Error('Unimplemented render branch');count++}catch(e){fail.push(p+' / '+t+': '+e.message)}}
({count,fail});`,context);console.log(result);assert.equal(result.count,63);assert.equal(result.fail.length,0);
