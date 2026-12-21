'use strict';
const fs=require('node:fs'),path=require('node:path'),https=require('node:https');
const offset=19800;
const local=t=>new Date((t+offset)*1000).toISOString();
const stamp=s=>typeof s==='string'&&/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(s)?Date.parse(s+':00+05:30')/1000:NaN;
const number=(n,lo,hi)=>Number.isFinite(n)&&n>=lo&&n<=hi?n:null;
const temp=n=>number(n,-90,65);
const rain=n=>number(n,0,100);
const code=n=>Number.isInteger(n)?number(n,0,99):null;
const clock=()=>Math.floor(Date.now()/1000);

function urls(c){
 if(!c||typeof c.city!=='string'||!c.city.trim()||c.city.length>32||
    number(c.latitude,-90,90)===null||number(c.longitude,-180,180)===null)return null;
 const where='latitude='+c.latitude.toFixed(2)+'&longitude='+c.longitude.toFixed(2)+'&timezone=Asia%2FKolkata';
 return {
  forecast:'https://api.open-meteo.com/v1/forecast?'+where+
    '&current=temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code,is_day,uv_index'+
    '&hourly=temperature_2m,precipitation_probability&daily=sunrise,sunset,temperature_2m_max,temperature_2m_min,weather_code,precipitation_probability_max&forecast_days=6',
  air:'https://air-quality-api.open-meteo.com/v1/air-quality?'+where+'&current=us_aqi,pm2_5&forecast_days=1'
 };
}

function parse(raw,kind,now){
 const c=raw.current,at=stamp(c.time);
 if(raw.utc_offset_seconds!==offset||!Number.isFinite(at)||at>now+300||now-at>(kind==='air'?10800:5400))throw Error('Old sample');
 if(kind==='air'){
  const aqi=number(c.us_aqi,0,999);
  if(aqi===null)throw Error('Missing AQI');
  return {at,aqi,pm:number(c.pm2_5,0,2000)};
 }
 if(temp(c.temperature_2m)===null||code(c.weather_code)===null)throw Error('Invalid conditions');
 const h=raw.hourly,d=raw.daily;
 const hours=h.time.slice(0,144).map((time,i)=>({at:stamp(time),temp:temp(h.temperature_2m[i]),rain:rain(h.precipitation_probability[i])}))
  .filter(t=>Number.isFinite(t.at)&&t.at>now-3600).slice(0,36);
 const days=d.time.slice(0,6).map((date,i)=>({date,low:temp(d.temperature_2m_min[i]),high:temp(d.temperature_2m_max[i]),
  code:code(d.weather_code[i]),rain:rain(d.precipitation_probability_max[i]),rise:stamp(d.sunrise[i]),set:stamp(d.sunset[i])}))
  .filter(t=>Number.isFinite(t.rise)&&Number.isFinite(t.set)&&t.set>t.rise&&local(t.rise).slice(0,10)===t.date);
 if(!days.some(d=>d.date===local(now).slice(0,10))||!hours.length)throw Error('Missing forecast');
 return {at,temp:c.temperature_2m,feels:temp(c.apparent_temperature),humidity:rain(c.relative_humidity_2m),
  wind:number(c.wind_speed_10m,0,500),uv:number(c.uv_index,0,40),code:c.weather_code,day:c.is_day===1,hours,days};
}

function fetchJson(url){
 return new Promise((resolve,reject)=>{
  const req=https.get(url,{family:4,signal:AbortSignal.timeout(12000)},res=>{
   if(res.statusCode!==200){res.resume();reject(Error('Provider unavailable'));return;}
   let body='';res.setEncoding('utf8');res.on('error',reject);
   res.on('data',part=>{body+=part;if(body.length>65536)res.destroy(Error('Too large'));});
   res.on('end',()=>{try{resolve(JSON.parse(body));}catch(e){reject(e);}});
  });
  req.on('error',reject);
 });
}

function create(config,dir,fetcher=fetchJson,now=clock){
 const endpoints=urls(config);
 if(!endpoints)return null;
 const file=path.join(dir,'weather.json'),key=JSON.stringify(endpoints);
 let cache={key},busy=false;
 try{const saved=JSON.parse(fs.readFileSync(file));if(saved.key===key)cache=saved;}catch{}
 async function refresh(){
  if(busy)return;
  busy=true;
  try{
   await Promise.allSettled(Object.entries(endpoints).map(async([kind,url])=>{
    const raw=await fetcher(url);
    const result=parse(raw,kind,now());
    if(!cache[kind]||cache[kind].at<=result.at||cache[kind].at>now()+300)cache[kind]=result;
   }));
   fs.writeFileSync(file+'.new',JSON.stringify(cache),{mode:0o600});
   fs.renameSync(file+'.new',file);
  }catch{/* Keep the memory cache usable if storage is unavailable. */}
  finally{busy=false;}
 }
 function snapshot(){
  const t=now(),out={city:config.city};
  for(const kind of ['forecast','air']){
   const item=cache[kind];
   if(item&&item.at<=t+300&&item.at>=t-86400)out[kind]=item;
  }
  return out;
 }
 return {refresh,snapshot};
}
module.exports={create,parse,urls};
