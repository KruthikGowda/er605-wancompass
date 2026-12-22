'use strict';
// Keep route evidence in memory only. The Pi matches it against both WANs.
const os=require('node:os'),https=require('node:https'),fs=require('node:fs'),path=require('node:path');
const {performance}=require('node:perf_hooks');

function address(local,interfaces=os.networkInterfaces()){
 const row=(interfaces.wlan0||[]).find(i=>i.family==='IPv4'&&!i.internal&&i.address===local);
 if(!row)throw Error('Not on home Wi-Fi');
 return row.address;
}

function consensus(streams){
 if(streams.length!==3)return null;
 const first=streams[0].before;
 return require('node:net').isIPv4(first)&&streams.every(s=>!s.changed&&s.before===first&&s.after===first)?first:null;
}

async function measure(local){
 const source=address(local),candidates=Array.from({length:12},()=>({
  agent:new https.Agent({keepAlive:true,maxSockets:1}),socket:null,changed:false
 }));
 const streams=[];
 const control=new AbortController(),timer=setTimeout(()=>control.abort(),22000);
 const upload=Buffer.alloc(2000000,0x59);
 function one(stream,bytes,up=false){
  const trace=bytes===0;
  return new Promise((resolve,reject)=>{
   const req=https.request({hostname:'speed.cloudflare.com',family:4,localAddress:source,
    method:up?'POST':'GET',path:trace?'/cdn-cgi/trace':up?'/__up':'/__down?bytes='+bytes,
    agent:stream.agent,signal:trace?AbortSignal.any([control.signal,AbortSignal.timeout(2500)]):control.signal,
    headers:up?{'Content-Type':'application/octet-stream','Content-Length':upload.length}:{'Cache-Control':'no-cache'}
   },res=>{
    let n=0,body='';
    if(res.statusCode!==200||res.socket.localAddress!==source){res.destroy();reject(Error('Path failed'));return;}
    if(!stream.socket)stream.socket=res.socket;
    else if(stream.socket!==res.socket)stream.changed=true;
    res.on('data',chunk=>{
     n+=chunk.length;
     if(n>((up||trace)?65536:bytes)){res.destroy(Error('Too large'));return;}
     if(trace)body+=chunk.toString('ascii');
    });
    res.on('error',reject);
    res.on('end',()=>{
     if(!res.complete||(!up&&!trace&&n!==bytes)){reject(Error('Incomplete'));return;}
     resolve(trace?body.match(/^ip=([0-9.]+)$/m)?.[1]:undefined);
    });
   });
   req.on('error',reject);req.end(up?upload:undefined);
  });
 }
 async function identify(key){
  await Promise.all(streams.map(async stream=>{
   try{stream[key]=await one(stream,0);}catch{stream.changed=true;}
  }));
 }
 async function timed(up){
  const n=up?2000000:4000000,start=performance.now();
  await Promise.all(streams.map(async s=>{await one(s,n,up);await one(s,n,up);}));
  const value=6*n*8/1000/(performance.now()-start);
  if(!(value>0&&value<=10000))throw Error('Invalid time');
  return value;
 }
 try{
  // A slow TLS handshake must not eat the whole transfer window. Only the
  // selected three matching connections can carry the measured payload.
  const groups=new Map();
  for(let i=0;i<candidates.length&&streams.length===0;i+=6){
   await Promise.all(candidates.slice(i,i+6).map(async s=>{
    try{
     s.before=await one(s,0);
     if(!require('node:net').isIPv4(s.before))return;
     if(!groups.has(s.before))groups.set(s.before,[]);
     const group=groups.get(s.before);
     group.push(s);
     if(group.length===3&&!streams.length)streams.push(...group);
    }catch{/* An unsuccessful probe is never a measurement socket. */}
   }));
  }
  if(streams.length!==3)throw Error('No consistent Wi-Fi path');
  for(const s of candidates)if(!streams.includes(s))s.agent.destroy();
  await Promise.all(streams.map(s=>one(s,64000)));
  const down=await timed(false),up=await timed(true);
  await identify('after');
  address(local);
  return {at:Math.floor(Date.now()/1000),down,up,source:'vivo_wifi',wan:'unverified',egress:consensus(streams)};
 }finally{clearTimeout(timer);control.abort();for(const s of candidates)s.agent.destroy();}
}

function runner(dir,test=measure,clock=()=>Math.floor(Date.now()/1000)){
 const budget=path.join(dir,'wifi-budget.json');
 let running=false;
 function save(file,data){
  fs.writeFileSync(file+'.new',JSON.stringify(data),{mode:0o600});fs.renameSync(file+'.new',file);
 }
 return async function run(local){
  if(running)return [409,{error:'A Wi-Fi check is running.'}];
  running=true;
  try{
   const now=clock(),recent=(fs.existsSync(budget)?JSON.parse(fs.readFileSync(budget)):[]).filter(t=>now-t<86400);
   if(recent.length>=24||recent.some(t=>now-t<60))return [429,{error:'Allow one minute between Wi-Fi tests, up to 24 in 24 hours.'}];
   save(budget,[...recent,now]);
   const sample=await test(local);
   const {egress,...publicSample}=sample;
   save(path.join(dir,'phone-speed.json'),publicSample);
   return [200,sample];
  }catch{return [503,{error:'Check Vivo Wi-Fi and Internet. No new result.'}];}
  finally{running=false;}
 };
}
module.exports={address,measure,runner,consensus};
