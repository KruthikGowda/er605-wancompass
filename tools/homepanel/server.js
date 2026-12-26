#!/usr/bin/env node
'use strict';
const https = require('https');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const FAMILIES = new Set(['wc_monitor_export_ok','wc_agent_seen_seconds','wc_wired_pc_connected',
 'wc_wired_pc_seen_seconds','wc_wired_pc_ethernet_ready','wc_cpu_pct','wc_mem_pct','wc_web_passes',
 'wc_loss_pct','wc_rtt_ms','wc_jitter_ms','wc_rate_down_mbps','wc_rate_up_mbps',
 'wc_today_down_bytes','wc_today_up_bytes','wc_wired_down_mbps','wc_wired_up_mbps',
 'wc_wired_idle_ms','wc_wired_loaded_ms','wc_wired_timestamp_seconds','wc_er605_link_mbps',
 'wc_er605_checked_seconds','wc_lan_checked_seconds','wc_lan_replies_pct','wc_lan_rtt_ms',
 'wc_pi_available_mib','wc_pi_free_gib','wc_pi_temp_c','wc_es208g_port_up','wc_es208g_link_mbps',
 'wc_es208g_checked_seconds']);
const LABELS = new Set(['','WAN1','WAN2','P1','P2','P3','P4','P5','P6','P7','P8','Deco A','Deco B','ES208G']);
function equal(a,b) {
 const x=Buffer.from(String(a||'')), y=Buffer.from(String(b||''));
 return x.length===y.length && crypto.timingSafeEqual(x,y);
}
function clean(input) {
 if(!input || !Array.isArray(input.metrics) || input.metrics.length>128) throw Error('Invalid sample');
 const result={};
 for(const item of input.metrics) {
  if(!item || !FAMILIES.has(item.name) || !LABELS.has(item.label||'') ||
     typeof item.value!=='number' || !Number.isFinite(item.value) || item.value<0 || item.value>1e18) continue;
  result[item.name+'|'+(item.label||'')]=item.value;
 }
 if(!Object.keys(result).length) throw Error('Empty sample');
 return result;
}
function compose(state, now, automation, phoneSpeed) {
 const m=state.metrics||{}, get=(name,label='')=>Object.prototype.hasOwnProperty.call(m,name+'|'+label)?m[name+'|'+label]:null;
 const source=get('wc_agent_seen_seconds');
 const receivedAge=state.receivedAt?Math.max(0,now-state.receivedAt):null;
 const age=typeof source==='number'?now-source:null;
 const fresh=receivedAge!==null && receivedAge<=40 && age!==null && age>=-5 && age<=70 && get('wc_monitor_export_ok')===1;
 const recent=(name,limit)=>{const t=get(name);return fresh&&t!==null&&now-t>=-5&&now-t<=limit;};
 const lanFresh=recent('wc_lan_checked_seconds',115);
 const switchFresh=recent('wc_es208g_checked_seconds',150);
 const wan=name=>({name,webPasses:fresh?get('wc_web_passes',name):null,
  loss:fresh?get('wc_loss_pct',name):null,rtt:fresh?get('wc_rtt_ms',name):null,
  jitter:fresh?get('wc_jitter_ms',name):null,down:fresh?get('wc_rate_down_mbps',name):null,
  up:fresh?get('wc_rate_up_mbps',name):null,dailyDown:fresh?get('wc_today_down_bytes',name):null,
  dailyUp:fresh?get('wc_today_up_bytes',name):null,
  wired:{down:get('wc_wired_down_mbps',name),up:get('wc_wired_up_mbps',name),
   at:get('wc_wired_timestamp_seconds',name),idle:get('wc_wired_idle_ms',name)}});
 return {version:1,generatedAt:now,pi:{fresh,age:age===null?null:Math.max(0,age),
  receivedAge,temp:fresh?get('wc_pi_temp_c'):null,available:fresh?get('wc_pi_available_mib'):null,
  storage:fresh?get('wc_pi_free_gib'):null},wans:['WAN1','WAN2'].map(wan),
  pc:{online:fresh&&get('wc_wired_pc_connected')===1,seen:get('wc_wired_pc_seen_seconds')},
  router:{cpu:fresh?get('wc_cpu_pct'):null,memory:fresh?get('wc_mem_pct'):null,
   ports:['P1','P2','P3','P4','P5'].map(label=>({name:label,
    mbps:recent('wc_er605_checked_seconds',1200)?get('wc_er605_link_mbps',label):null}))},
  switch:{fresh:switchFresh,ports:['P1','P2','P3','P4','P5','P6','P7','P8'].map(label=>{
   const status=switchFresh?get('wc_es208g_port_up',label):null;
   return {name:label,up:status===null?null:status===1,
    mbps:switchFresh&&status===1?get('wc_es208g_link_mbps',label):null};
  })},
  lan:['Deco A','Deco B','ES208G'].map(name=>({name,replies:lanFresh?get('wc_lan_replies_pct',name):null,
   rtt:lanFresh?get('wc_lan_rtt_ms',name):null})),
  automation,phoneSpeed:phoneSpeed||null,history:(state.history||[]).filter(x=>now-x.t<=1200)};
}
function renewalInfo(plans,now) {
 return ['WAN1','WAN2'].map(wan=>{
  const date=plans?.[wan]?.renewalDate;
  if(typeof date!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(date))return {wan,date:null,days:null};
  // India-local calendar dates, independent of the collector's UTC clock.
  const day=Math.floor((now+19800)/86400), target=Date.parse(date+'T00:00:00Z')/86400000;
  if(!Number.isFinite(target)||new Date(target*86400000).toISOString().slice(0,10)!==date)return {wan,date:null,days:null};
  return {wan,date,days:target-day};
 });
}
function start(configPath) {
 const config=JSON.parse(fs.readFileSync(configPath));
 if(!config.readToken || config.readToken.length<32 || !config.writeToken || config.writeToken.length<32 ||
    equal(config.readToken,config.writeToken)) throw Error('Separate strong panel credentials required');
 fs.mkdirSync(config.stateDir,{recursive:true,mode:0o700});
 const weather=config.weather?require('./weather').create(config.weather,config.stateDir):null;
 const wifi=typeof config.speedToken==='string'&&config.speedToken.length>=32&&
  !equal(config.readToken,config.speedToken)&&!equal(config.writeToken,config.speedToken)?
  require('./wifi').runner(config.stateDir):null;
 const file=path.join(config.stateDir,'latest.json');
 let lastLocal=0;
 let state={}, automation={online:false,checkedAt:null}, phoneSpeed=null;
 try{state=JSON.parse(fs.readFileSync(file));}catch{}
 function automationCheck() {
  try {
   const c=JSON.parse(fs.readFileSync(config.automationCredentials));
   const req=https.get('https://127.0.0.1:1880/healthz',{
    ca:fs.readFileSync(config.cert),auth:c.monitorUsername+':'+c.monitorPassword,timeout:5000},res=>{
     let body='';res.on('data',b=>{body+=b;if(body.length>16384)res.destroy();});
     res.on('end',()=>{try{const d=JSON.parse(body);automation={online:res.statusCode===200&&d.status==='ok',
      checkedAt:Date.now()/1000,uptime:d.uptimeSeconds,rss:d.rssBytes/1048576};}catch{automation={online:false,checkedAt:Date.now()/1000};}});
    });
   req.on('timeout',()=>req.destroy());req.on('error',()=>{automation={online:false,checkedAt:Date.now()/1000};});
  } catch {automation={online:false,checkedAt:Date.now()/1000};}
 }
 automationCheck();const poll=setInterval(automationCheck,10000);poll.unref();
 function json(res,code,data) {
  const body=Buffer.from(JSON.stringify(data));res.writeHead(code,{'Content-Type':'application/json',
   'Content-Length':body.length,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});res.end(body);
 }
 const recovery=config.recoveryToken?.length>=48 &&
  ![config.speedToken,config.writeToken,config.readToken].some(x=>equal(x,config.recoveryToken))?
  require('./recovery').receiver(config,equal,json):null;
 const server=https.createServer({cert:fs.readFileSync(config.cert),key:fs.readFileSync(config.key),minVersion:'TLSv1.2'},(req,res)=>{
  const url=req.url;
  if(recovery&&url==='/v1/recovery')return recovery(req,res);
  if(wifi&&url==='/v1/local'){
   if(req.method!=='GET')return json(res,405,{error:'GET required'});
   if(!equal(req.headers.authorization,'Bearer '+config.speedToken))return json(res,401,{error:'Unauthorized'});
   const now=Date.now();
   if(now-lastLocal<60000)return json(res,429,{error:'Check again in a minute'});
   lastLocal=now;
   const bytes=2*1024*1024;
   res.writeHead(200,{'Content-Type':'application/octet-stream','Content-Length':bytes,'Cache-Control':'no-store'});
   res.end(Buffer.alloc(bytes));return;
  }
  if(wifi&&url==='/v1/wifi'){
   if(req.method!=='POST'||req.headers['content-length']!=='0')return json(res,400,{error:'Empty POST required'});
   if(!equal(req.headers.authorization,'Bearer '+config.speedToken))return json(res,401,{error:'Unauthorized'});
   wifi(req.socket.localAddress).then(([status,data])=>json(res,status,data));
   return;
  }
  if(url!=='/v1/status'&&url!=='/v1/metrics')return json(res,404,{error:'Not found'});
  const expected=req.method==='GET'&&url==='/v1/status'?config.readToken:
   req.method==='POST'&&url==='/v1/metrics'?config.writeToken:null;
  if(!expected)return json(res,405,{error:'Method not allowed'});
  if(!equal(req.headers.authorization,'Bearer '+expected))return json(res,401,{error:'Unauthorized'});
  if(req.method==='GET'){
   try {const d=JSON.parse(fs.readFileSync(path.join(config.stateDir,'phone-speed.json')));
    phoneSpeed=d&&d.source==='vivo_wifi'&&Number.isFinite(d.at)&&d.at<=Date.now()/1000+5&&
     Number.isFinite(d.down)&&d.down>=0&&d.down<=10000&&Number.isFinite(d.up)&&d.up>=0&&d.up<=10000?
     {source:d.source,at:d.at,down:d.down,up:d.up,wan:'unverified'}:null;}catch{phoneSpeed=null;}
   const now=Date.now()/1000,result=compose(state,now,automation,phoneSpeed);
   result.vivo={uptime:Math.floor(process.uptime()),rss:Math.round(process.memoryUsage().rss/1048576)};
   result.renewals=renewalInfo(config.plans,now);
   if(weather)result.weather=weather.snapshot();
   return json(res,200,result);
  }
  let body='',size=0;
  req.on('data',b=>{size+=b.length;if(size>65536){req.destroy();return;}body+=b;});
  req.on('end',()=>{
   try {
    const metrics=clean(JSON.parse(body)),now=Date.now()/1000;
    const point={t:now};for(const w of ['WAN1','WAN2'])for(const d of ['down','up']){
     point[(w==='WAN1'?'a':'b')+d]=metrics['wc_rate_'+d+'_mbps|'+w]??null;
    }
    const history=(state.history||[]).filter(x=>now-x.t<=1200).slice(-119);
    const seen=metrics['wc_agent_seen_seconds|'];
    if(metrics['wc_monitor_export_ok|']===1&&Number.isFinite(seen)&&now-seen>=-5&&now-seen<=70)history.push(point);
    state={metrics,receivedAt:now,history};
    const temporary=file+'.tmp';fs.writeFileSync(temporary,JSON.stringify(state),{mode:0o600});fs.renameSync(temporary,file);
    json(res,200,{accepted:true});
   }catch{json(res,400,{error:'Invalid numeric sample'});}
  });
 });
 server.requestTimeout=10000;server.headersTimeout=10000;
 if(weather){
  weather.refresh();
  const updates=setInterval(weather.refresh,15*60*1000);
  updates.unref();server.once('close',()=>clearInterval(updates));
 }
 server.listen(config.port??8443,config.bind||'0.0.0.0',()=>console.log('Read-only home panel API ready'));
 return server;
}
if(require.main===module)start(process.argv[2]);
module.exports={clean,compose,start,renewalInfo,FAMILIES,LABELS};
