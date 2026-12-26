'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {once}=require('node:events');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),https=require('node:https');
const {execFileSync}=require('node:child_process');
const {clean,compose,start,renewalInfo}=require('./server');
const sample=(name,value,label='')=>({name,value,label});
function state(now){return {receivedAt:now,metrics:clean({metrics:[sample('wc_monitor_export_ok',1),
 sample('wc_agent_seen_seconds',now),sample('wc_web_passes',2,'WAN1'),sample('wc_rate_down_mbps',80,'WAN1'),
 sample('wc_er605_checked_seconds',now),sample('wc_er605_link_mbps',1000,'P1'),
 sample('wc_lan_checked_seconds',now),sample('wc_lan_replies_pct',100,'Deco A'),
 sample('wc_es208g_checked_seconds',now),sample('wc_es208g_port_up',1,'P1'),
 sample('wc_es208g_link_mbps',1000,'P1'),sample('wc_es208g_port_up',0,'P8')]})};}
test('expired or future observations cannot masquerade as live/healthy',()=>{
 const s=state(1000);assert.equal(compose(s,1000,{}).wans[0].down,80);
 assert.equal(compose(s,1000,{}).switch.ports[0].mbps,1000);
 assert.equal(compose(s,1000,{}).switch.ports[7].up,false);
 for(const now of [900,1080]){const d=compose(s,now,{});assert.equal(d.pi.fresh,false);
  assert.equal(d.wans[0].webPasses,null);assert.equal(d.wans[0].down,null);assert.equal(d.router.ports[0].mbps,null);}
 const d=compose({...s,receivedAt:1042},1042,{});assert.equal(d.pi.fresh,true);
 s.metrics['wc_lan_checked_seconds|']=500;
 assert.equal(compose(s,1000,{}).lan[0].replies,null);
});
test('fixed numeric allowlist discards identifiers and invalid values',()=>{
 const m=clean({metrics:[sample('wc_cpu_pct',12),sample('password',42),
  sample('wc_rate_down_mbps',90,'private device'),sample('wc_mem_pct',NaN)]});
 assert.deepEqual(m,{'wc_cpu_pct|':12});assert.throws(()=>clean({metrics:[]}));
});
test('renewal dates use India calendar days and reject impossible dates',()=>{
 const now=Date.parse('2026-12-21T20:00:00Z')/1000;
 assert.deepEqual(renewalInfo({WAN1:{renewalDate:'2026-12-22'}},now)[0],{wan:'WAN1',date:'2026-12-22',days:0});
 assert.equal(renewalInfo({WAN1:{renewalDate:'2026-02-30'}},now)[0].date,null);
 assert.equal(renewalInfo({},now)[1].date,null);
});
test('Vivo needs matching before and after traces on all three original sockets',async()=>{
 const {consensus,runner}=require('./wifi');
 const ip='192.0.2.7',streams=[1,2,3].map(()=>({before:ip,after:ip}));
 assert.equal(consensus(streams),ip);
 assert.equal(consensus(streams.slice(1)),null);
 for(const change of [{after:null},{before:'192.0.2.8'},{changed:true}]){
  assert.equal(consensus([streams[0],streams[1],{...streams[2],...change}]),null);
 }
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'wifi-route-'));
 try{
  const run=runner(dir,async()=>({down:100,egress:ip}));
  assert.equal((await run('local'))[1].egress,ip);
  assert.deepEqual(JSON.parse(fs.readFileSync(path.join(dir,'phone-speed.json'))),{down:100});
 }finally{fs.rmSync(dir,{recursive:true,force:true});}
});
test('Vivo binds Wi-Fi, reserves budget and preserves the last good sample',async()=>{
 const {address,runner}=require('./wifi');
 const local='192.0.2.5',row={address:local,family:'IPv4'};
 assert.throws(()=>address(local,{rmnet0:[row]}));
 assert.equal(address(local,{wlan0:[row]}),local);
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'wifi-test-'));
 try{
  let now=100;
  const check=runner(dir,async()=>({at:now}),()=>now);
  const first=check(local);assert.equal((await check(local))[0],409);
  assert.equal((await first)[0],200);
  assert.equal((await check(local))[0],429);
  for(let n=1;n<24;n++){now+=61;assert.equal((await check(local))[0],200);}
  const last=now;now+=61;assert.equal((await check(local))[0],429);
  const fail=runner(dir,async()=>{throw Error();},()=>now);
  assert.equal((await fail(local))[0],429);
  now+=86401;assert.equal((await fail(local))[0],503);
  assert.equal(JSON.parse(fs.readFileSync(path.join(dir,'phone-speed.json'))).at,last);
 }finally{fs.rmSync(dir,{recursive:true,force:true});}
});
test('recovery receiver rejects the wrong role, unsafe sizes and corrupt uploads',async()=>{
 const {receiver}=require('./recovery');
 const receive=receiver({stateDir:os.tmpdir(),recoveryToken:'r'.repeat(48)},(x,y)=>x===y,(_res,status)=>status);
 const request=(auth,size)=>({method:'POST',headers:{authorization:'Bearer '+auth,'content-length':size},
  async *[Symbol.asyncIterator](){yield Buffer.alloc(size);}});
 assert.equal(await receive(request('wrong',520),{}),403);
 assert.equal(await receive(request('r'.repeat(48),128),{}),400);
 assert.equal(await receive(request('r'.repeat(48),70*1024*1024),{}),400);
 const errors=[];
 const handler=receiver({stateDir:os.tmpdir(),recoveryToken:'r'.repeat(48)},(x,y)=>x===y,(_res,status)=>errors.push(status));
 await handler(request('r'.repeat(48),520),{headersSent:false});
 assert.deepEqual(errors,[500]);
});
test('HTTPS validates certificates and isolates read/write credentials',async()=>{
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'homepanel-test-'));
 const openssl=process.env.OPENSSL_BIN||'openssl';
 const cert=path.join(dir,'cert.pem'),key=path.join(dir,'key.pem');
 execFileSync(openssl,['req','-x509','-newkey','rsa:2048','-nodes','-days','1',
  '-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost,IP:127.0.0.1','-keyout',key,'-out',cert],{stdio:'ignore'});
 const config={cert,key,stateDir:path.join(dir,'state'),automationCredentials:path.join(dir,'missing.json'),
  port:0,bind:'127.0.0.1',readToken:'r'.repeat(48),writeToken:'w'.repeat(48),speedToken:'s'.repeat(48)};
 const file=path.join(dir,'config.json');fs.writeFileSync(file,JSON.stringify(config));const server=start(file);
 await once(server,'listening');const port=server.address().port;
 function request(method,url,token,body,trust=true){return new Promise((resolve,reject)=>{
  const req=https.request({host:'127.0.0.1',port,path:url,method,ca:trust?fs.readFileSync(cert):undefined,
   headers:{Authorization:'Bearer '+token}},res=>{let text='';res.on('data',b=>text+=b);
   res.on('end',()=>resolve({code:res.statusCode,data:JSON.parse(text)}));});
  req.on('error',reject);req.end(body?JSON.stringify(body):undefined);
 });}
 try{
  await assert.rejects(request('GET','/v1/status',config.readToken,null,false));
  assert.equal((await request('GET','/v1/status','bad')).code,401);
  assert.equal((await request('POST','/v1/metrics',config.readToken,{metrics:[]})).code,401);
  assert.equal((await request('GET','/v1/status',config.writeToken)).code,401);
  assert.equal((await request('POST','/v1/wifi',config.readToken)).code,401);
  assert.equal((await request('POST','/v1/wifi',config.writeToken)).code,401);
  assert.equal((await request('GET','/v1/status',config.speedToken)).code,401);
  assert.equal((await request('GET','/v1/local',config.readToken)).code,401);
  assert.equal((await request('POST','/v1/recovery',config.speedToken)).code,404);
  const count=await new Promise((resolve,reject)=>{
   https.get({host:'127.0.0.1',port,path:'/v1/local',ca:fs.readFileSync(cert),
     headers:{Authorization:'Bearer '+config.speedToken}},res=>{
    let n=0;res.on('data',b=>n+=b.length);res.on('end',()=>resolve(n));
   }).on('error',reject);
  });
  assert.equal(count,2097152);
  assert.equal((await request('GET','/v1/local',config.speedToken)).code,429);
  const now=Date.now()/1000;
  assert.equal((await request('POST','/v1/metrics',config.writeToken,{metrics:[
   sample('wc_monitor_export_ok',1),sample('wc_agent_seen_seconds',now),sample('wc_rate_down_mbps',77,'WAN1')]})).code,200);
  const live=await request('GET','/v1/status',config.readToken);
  assert.equal(live.data.pi.fresh,true);assert.equal(live.data.wans[0].down,77);
  assert.equal((await request('GET','/admin',config.readToken)).code,404);
  assert.equal((await request('POST','/v1/metrics',config.writeToken,{metrics:[]})).code,400);
 }finally{await new Promise(resolve=>server.close(resolve));fs.rmSync(dir,{recursive:true,force:true});}
});
