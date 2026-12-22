'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {create,parse,urls}=require('./weather');
const city={city:'Example',latitude:19,longitude:74};
const now=Date.parse('2026-06-09T00:10:00+05:30')/1000;
function forecast(){
 return {utc_offset_seconds:19800,current:{time:'2026-06-09T00:00',temperature_2m:22,weather_code:2,is_day:0},
  hourly:{time:['2026-06-09T00:00','2026-06-09T01:00'],temperature_2m:[22,23],precipitation_probability:[0,null]},
  daily:{time:['2026-06-09'],temperature_2m_min:[21],temperature_2m_max:[30],weather_code:[2],
    sunrise:['2026-06-09T06:00'],sunset:['2026-06-09T18:30'],precipitation_probability_max:[80]}};
}
test('requires a configured city, rounds coordinates and uses fixed hosts',()=>{
 assert.equal(urls(),null);assert.equal(urls({...city,latitude:91}),null);
 const link=urls({...city,latitude:19.12345}).forecast;
 assert.match(link,/^https:\/\/api.open-meteo.com.+19\.12&/);
 assert.ok(!link.includes('Example'));
});
test('honors India midnight, zero rain, missing samples and invalid times',()=>{
 const d=parse(forecast(),'forecast',now);
 assert.equal(d.at,now-600);assert.equal(d.hours[0].rain,0);assert.equal(d.hours[1].rain,null);
 assert.equal(d.days[0].rise,now-600+21600);
 for(const t of [now-1800,now+6000])assert.throws(()=>parse(forecast(),'forecast',t));
 assert.throws(()=>parse({...forecast(),utc_offset_seconds:0},'forecast',now));
 assert.throws(()=>parse(forecast(),'air',now));
});
test('partial failures, overlapping requests, cache restart, expiry and location changes',async()=>{
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'weather-test-'));
 try{
  let count=0,t=now;
  const client=create(city,dir,async url=>{
   count++;
   if(url.includes('air-quality'))throw Error();
   return forecast();
  },()=>t);
  await Promise.all([client.refresh(),client.refresh()]);
  assert.equal(count,2);assert.equal(client.snapshot().air,undefined);
  const restored=create(city,dir,async url=>{
   if(!url.includes('air-quality'))throw Error();
   return {utc_offset_seconds:19800,current:{time:'2026-06-08T23:30',us_aqi:60,pm2_5:14.1}};
  },()=>t);
  await restored.refresh();
  assert.equal(restored.snapshot().forecast.temp,22);assert.equal(restored.snapshot().air.aqi,60);
  assert.equal(create({...city,latitude:7},dir,undefined,()=>now).snapshot().forecast,undefined);
  t+=87000;assert.deepEqual(restored.snapshot(),{city:'Example'});
 }finally{fs.rmSync(dir,{recursive:true,force:true});}
});
