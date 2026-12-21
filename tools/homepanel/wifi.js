'use strict';
// The phone measures its own Wi-Fi experience. Never assign this to an ISP.
const os=require('node:os'),https=require('node:https'),fs=require('node:fs'),path=require('node:path');
const {performance}=require('node:perf_hooks');

function address(local,interfaces=os.networkInterfaces()){
 const row=(interfaces.wlan0||[]).find(i=>i.family==='IPv4'&&!i.internal&&i.address===local);
 if(!row)throw Error('Not on home Wi-Fi');
 return row.address;
}

async function measure(local){
 const source=address(local),agent=new https.Agent({keepAlive:true,maxSockets:3});
 const control=new AbortController(),timer=setTimeout(()=>control.abort(),22000);
 const upload=Buffer.alloc(2000000,0x59);
 function one(bytes,up=false){
  return new Promise((resolve,reject)=>{
   const req=https.request({hostname:'speed.cloudflare.com',family:4,localAddress:source,
    method:up?'POST':'GET',path:up?'/__up':'/__down?bytes='+bytes,agent,signal:control.signal,
    headers:up?{'Content-Type':'application/octet-stream','Content-Length':upload.length}:{'Cache-Control':'no-cache'}
   },res=>{
    let n=0;
    if(res.statusCode!==200||res.socket.localAddress!==source){res.destroy();reject(Error('Path failed'));return;}
    res.on('data',chunk=>{n+=chunk.length;if(n>(up?65536:bytes))res.destroy(Error('Too large'));});
    res.on('error',reject);
    res.on('end',()=>res.complete&&(up||n===bytes)?resolve():reject(Error('Incomplete')));
   });
   req.on('error',reject);req.end(up?upload:undefined);
  });
 }
 async function timed(up){
  const n=up?2000000:4000000,start=performance.now();
  await Promise.all([0,1,2].map(async()=>{await one(n,up);await one(n,up);}));
  const value=6*n*8/1000/(performance.now()-start);
  if(!(value>0&&value<=10000))throw Error('Invalid time');
  return value;
 }
 try{
  await Promise.all([0,1,2].map(()=>one(64000)));
  const down=await timed(false),up=await timed(true);
  address(local);
  return {at:Math.floor(Date.now()/1000),down,up,source:'vivo_wifi',wan:'unverified'};
 }finally{clearTimeout(timer);control.abort();agent.destroy();}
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
   save(path.join(dir,'phone-speed.json'),sample);
   return [200,sample];
  }catch{return [503,{error:'Check Vivo Wi-Fi and Internet. No new result.'}];}
  finally{running=false;}
 };
}
module.exports={address,measure,runner};
