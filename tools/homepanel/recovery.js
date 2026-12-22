'use strict';
// Only sealed archives move between machines. There is no restore or file browser API.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {execFile}=require('node:child_process');
const run=require('node:util').promisify(execFile);
const digest=data=>crypto.createHash('sha256').update(data).digest('hex');
const max=64*1024*1024;
async function seal(home,cert){
 const entries=['.config/homepanel/config.json','.config/homepanel/server.js','.config/homepanel/wifi.js',
  '.config/homepanel/weather.js','.config/homepanel/recovery.js','.node-red/flows.json','.node-red/settings.js',
  '.node-red/package.json','.node-red/.config.runtime.json','.termux/boot/20-vivo-server',
  '.config/vivo-server/credentials.json','.config/vivo-server/server.crt','.config/vivo-server/server.key'];
 for(const f of ['.node-red/flows_cred.json','.node-red/package-lock.json'])
  if(fs.existsSync(path.join(home,f)))entries.push(f);
 const options={cwd:home,encoding:'buffer',maxBuffer:8*1024*1024,timeout:12000};
 const tar=await run('tar',['-czf','-',...entries],options);
 const job=run('openssl',['cms','-encrypt','-binary','-aes256','-outform','DER',cert],options);
 job.child.stdin.on('error',()=>{});
 job.child.stdin.end(tar.stdout);
 const result=await job;
 if(result.stdout.length<512)throw Error('No archive');
 return result.stdout;
}
function receiver(config,equal,json){
 const dir=path.join(config.stateDir,'recovery');
 let busy=false,last=0;
 return async(req,res)=>{
  if(req.method!=='POST'||!equal(req.headers.authorization,'Bearer '+config.recoveryToken))
   return json(res,403,{error:'Denied'});
  const size=Number(req.headers['content-length']);
  if(!(size>512&&size<=max)||req.headers['transfer-encoding'])return json(res,400,{error:'Size'});
  if(busy||Date.now()-last<3600000)return json(res,429,{error:'Later'});
  busy=true;
  try{
   const parts=[];
   for await(const part of req)parts.push(part);
   const body=Buffer.concat(parts);
   if(body.length!==size||digest(body)!==req.headers['x-sha256'])throw Error('Incomplete');
   const phone=await seal(process.env.HOME,path.join(__dirname,'recovery.crt'));
   fs.mkdirSync(dir,{mode:0o700,recursive:true});
   const day=new Date(Date.now()+19800000).toISOString().slice(0,10);
   for(const [id,data] of [['pi',body],['vivo',phone]]){
    const dest=path.join(dir,id+'-'+day+'.cms');
    fs.writeFileSync(dest+'.new',data,{mode:0o600});fs.renameSync(dest+'.new',dest);
    for(const old of fs.readdirSync(dir).filter(f=>new RegExp('^'+id+'-[0-9]{4}-[0-9]{2}-[0-9]{2}[.]cms$').test(f)).sort().slice(0,-7))
     fs.unlinkSync(path.join(dir,old));
   }
   last=Date.now();
   res.writeHead(200,{'Content-Type':'application/octet-stream','Content-Length':phone.length,
    'Cache-Control':'no-store','X-SHA256':digest(phone),'X-Received':digest(body)});
   res.end(phone);
  }catch{if(!res.headersSent)json(res,500,{error:'Archive unavailable'});}
  finally{busy=false;}
 };
}
module.exports={receiver,seal};
