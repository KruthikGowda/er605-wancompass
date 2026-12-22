package org.wancompass.homepanel;

import android.content.Context;
import android.graphics.*;
import android.view.View;
import java.text.SimpleDateFormat;
import java.util.*;
import org.json.*;

/** Two views of the same dated, city-level observation. No device location permission. */
final class WeatherView extends View {
    private static final int INK=0xfff2efe7,MUTE=0xffa5bdc4,SEA=0xff70e1c3,BLUE=0xff95cfff,
        SUN=0xffffca79,PANEL=0xff14232a,LINE=0xff2e444d,ALERT=0xffff9478;
    private final Typeface regular,bold;
    private final boolean small;
    private final Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path=new Path();
    private JSONObject data,w,air;
    private final ArrayList<JSONObject> hours=new ArrayList<>(),days=new ArrayList<>();
    private String place,brief,light,rainLine;
    private boolean fresh,airFresh;
    private long now;

    WeatherView(Context context,Typeface regular,Typeface bold,boolean small){
        super(context);this.regular=regular;this.bold=bold;this.small=small;
    }
    private String time(long t,String pattern){
        if(t<=0)return "—";
        SimpleDateFormat f=new SimpleDateFormat(pattern,Locale.ENGLISH);
        f.setTimeZone(TimeZone.getTimeZone("Asia/Kolkata"));
        return f.format(new Date(t*1000));
    }
    private boolean valid(JSONObject item,long ttl){
        if(item==null)return false;
        long age=now-item.optLong("at");
        return age>=-300&&age<=ttl;
    }
    private String value(JSONObject item,String key,String suffix){
        return item==null||item.isNull(key)?"—":Math.round(item.optDouble(key))+suffix;
    }
    private String sky(int code){
        if(code==0)return "Clear";
        if(code==1)return "Mostly clear";
        if(code==2)return "Partly cloudy";
        if(code==3)return "Overcast";
        if(code==45||code==48)return "Fog";
        if(code>=51&&code<=57)return "Drizzle";
        if(code>=61&&code<=67)return "Rain";
        if(code>=71&&code<=77)return "Snow";
        if(code>=80&&code<=82)return "Showers";
        if(code>=95)return "Thunderstorms";
        return "—";
    }
    private String airLabel(){
        int n=(int)Math.round(air.optDouble("aqi"));
        return n<=50?"Good":n<=100?"Moderate":n<=150?"Unhealthy for sensitive groups":
            n<=200?"Unhealthy":n<=300?"Very unhealthy":"Hazardous";
    }
    void update(JSONObject sample){
        data=sample;now=System.currentTimeMillis()/1000;
        place=data==null?"Local weather":data.optString("city","Local weather");
        w=data==null?null:data.optJSONObject("forecast");
        air=data==null?null:data.optJSONObject("air");
        if(!valid(w,86400))w=null;
        fresh=valid(w,5400);airFresh=valid(air,10800);
        hours.clear();days.clear();
        String date=time(now,"yyyy-MM-dd");
        if(w!=null){
            JSONArray h=w.optJSONArray("hours"),d=w.optJSONArray("days");
            for(int i=0;h!=null&&i<h.length()&&hours.size()<6;i++){
                JSONObject x=h.optJSONObject(i);if(x!=null&&x.optLong("at")>now)hours.add(x);
            }
            for(int i=0;d!=null&&i<d.length()&&days.size()<5;i++){
                JSONObject x=d.optJSONObject(i);if(x!=null&&x.optString("date").compareTo(date)>=0)days.add(x);
            }
        }
        light="Daylight unavailable";
        if(!days.isEmpty()){
            long rise=days.get(0).optLong("rise"),set=days.get(0).optLong("set");
            if(now<rise)light="Sunrise "+time(rise,"HH:mm");
            else if(now<set)light="Sunset "+time(set,"HH:mm");
            else if(days.size()>1)light="Sunrise "+time(days.get(1).optLong("rise"),"HH:mm");
        }
        int peak=-1;
        if(hours.size()>=3){
            for(int i=0;i<3;i++){
                if(hours.get(i).isNull("rain")){peak=-1;break;}
                peak=Math.max(peak,hours.get(i).optInt("rain"));
            }
        }
        rainLine=peak<0?"Rain chance unavailable":"Rain up to "+peak+"% in 3h";
        brief=w==null?"Waiting for weather":(fresh?"":"Saved  ")+value(w,"temp","°C")+"   "+sky(w.optInt("code"));
        setContentDescription(place+"   "+brief+(fresh?"   "+rainLine+"   "+light:"")+
            (airFresh?"   US AQI "+value(air,"aqi","")+"   "+airLabel():"")+(small?"   Toggle forecast":""));
        invalidate();
    }
    private void text(Canvas c,String s,float x,float y,float size,int color,boolean display,float width){
        p.setTypeface(display?bold:regular);p.setStyle(Paint.Style.FILL);p.setTextSize(size);p.setColor(color);
        float measured=p.measureText(s);
        if(measured>width)p.setTextSize(size*width/measured);
        c.drawText(s,x,y,p);
    }
    private void rect(Canvas c,float x,float y,float r,float b,float radius,int color){
        p.setStyle(Paint.Style.FILL);p.setColor(color);c.drawRoundRect(x,y,r,b,radius,radius,p);
    }
    private void line(Canvas c,float x,float y,float r,float b,float sw,int color){
        p.setColor(color);p.setStrokeWidth(sw);p.setStrokeCap(Paint.Cap.ROUND);c.drawLine(x,y,r,b,p);
    }
    private void icon(Canvas c,float x,float y,float size,int code,boolean daylight){
        c.save();c.translate(x,y);c.scale(size/64,size/64);
        p.setStyle(Paint.Style.FILL);
        if(code<=2){
            float cx=code==0?32:24,cy=code==0?32:23;
            if(daylight){
                for(int i=0;i<8;i++){
                    line(c,cx,cy-20,cx,cy-25,3,SUN);c.rotate(45,cx,cy);
                }
                p.setColor(SUN);c.drawCircle(cx,cy,15,p);
            }else{
                path.reset();path.moveTo(cx+13,cy+7);
                path.cubicTo(cx-2,cy+12,cx-12,cy-7,cx,cy-18);
                path.cubicTo(cx-28,cy-12,cx-15,cy+31,cx+13,cy+7);
                p.setColor(INK);c.drawPath(path,p);c.drawCircle(cx+12,cy-10,2.1f,p);
            }
        }
        if(code>0){
            int shade=code>=51?0xffa6cbe5:0xffdef0f3;
            float base=code>=45?36:45;
            p.setColor(shade);c.drawCircle(20,base-5,10,p);c.drawCircle(35,base-11,15,p);
            c.drawCircle(49,base-5,10,p);rect(c,20,base-9,49,base+5,2,shade);
            if(code>=95){
                path.reset();path.moveTo(34,35);path.lineTo(25,49);path.lineTo(33,49);
                path.lineTo(30,62);path.lineTo(44,43);path.lineTo(36,43);path.lineTo(40,35);
                p.setColor(SUN);c.drawPath(path,p);
            }else if(code>=51){
                for(int i=0;i<3;i++)line(c,24+12*i,48,20+12*i,56,3,BLUE);
            }else if(code>=45){line(c,13,49,51,49,3,MUTE);line(c,22,56,58,56,3,MUTE);}
        }
        c.restore();
    }
    @Override protected void onDraw(Canvas c){
        super.onDraw(c);
        if(place==null)return;
        c.save();c.scale(getWidth()/(small?456f:1080f),getHeight()/(small?58f:480f));
        if(small){
            rect(c,0,0,456,58,8,PANEL);
            if(w!=null)icon(c,8,4,48,w.optInt("code"),w.optBoolean("day"));
            text(c,place+"   ·   "+brief,65,24,19,INK,true,302);
            text(c,fresh?rainLine+"    ·    "+light:w==null?"Forecast unavailable":"Updated "+time(w.optLong("at"),"d MMM, HH:mm"),
                 65,45,13,fresh?MUTE:SUN,false,285);
            text(c,airFresh?"US AQI "+value(air,"aqi",""):"Forecast",360,34,15,
                airFresh&&air.optInt("aqi")>100?SUN:SEA,true,74);
            text(c,"›",437,35,21,MUTE,false,15);
        }else{
            rect(c,0,0,570,194,10,PANEL);rect(c,0,206,570,480,10,PANEL);
            rect(c,582,0,1080,298,10,PANEL);rect(c,582,310,1080,480,10,PANEL);
            if(w==null){
                text(c,"Weather unavailable",22,56,28,INK,true,510);
                text(c,"The Vivo will retry automatically.",22,91,16,MUTE,false,490);
            }else{
                current(c);hourly(c);forecast(c);
            }
            quality(c);
        }
        c.restore();
    }
    private void current(Canvas c){
        int top=w.optBoolean("day")?0xff214d58:0xff223551;
        p.setShader(new LinearGradient(0,0,500,190,top,0xff13272e,Shader.TileMode.CLAMP));
        c.drawRoundRect(0,0,570,194,10,10,p);p.setShader(null);
        text(c,place+"   /   "+(fresh?"Now":"Saved weather"),22,32,18,INK,false,320);
        text(c,time(w.optLong("at"),"d MMM  ·  HH:mm"),412,31,14,fresh?MUTE:SUN,false,143);
        icon(c,13,45,90,w.optInt("code"),w.optBoolean("day"));
        text(c,value(w,"temp","°C"),119,111,60,INK,true,119);
        text(c,sky(w.optInt("code")),255,83,28,INK,true,280);
        text(c,"Feels like "+value(w,"feels","°C")+"   ·   "+light,255,111,15,MUTE,false,300);
        line(c,22,139,548,139,1,LINE);
        text(c,"Humidity  "+value(w,"humidity","%"),22,173,16,INK,false,157);
        text(c,"Wind  "+value(w,"wind"," km/h"),201,173,16,INK,false,175);
        text(c,"UV index  "+value(w,"uv",""),402,173,16,INK,false,146);
    }
    private void hourly(Canvas c){
        text(c,"Next six hours",22,246,25,INK,true,238);
        text(c,fresh?rainLine:"Saved forecast",333,245,15,fresh?BLUE:SUN,false,215);
        float lo=100,hi=-100;
        for(JSONObject h:hours)if(!h.isNull("temp")){
            float t=(float)h.optDouble("temp");lo=Math.min(lo,t);hi=Math.max(hi,t);
        }
        float lastY=0;
        for(int i=0;i<hours.size();i++){
            JSONObject h=hours.get(i);
            float x=57+i*91;
            text(c,time(h.optLong("at"),"HH:mm"),x-21,284,14,MUTE,false,60);
            if(!h.isNull("temp")){
                float y=336-((float)h.optDouble("temp")-(hi+lo)/2)*54/Math.max(hi-lo,3);
                if(lastY>0)line(c,x-91,lastY,x,y,2.5f,SEA);
                p.setColor(SEA);c.drawCircle(x,y,4.6f,p);
                text(c,value(h,"temp","°"),x-12,y+30,19,INK,true,55);lastY=y;
            }else lastY=0;
            text(c,value(h,"rain","%"),x-12,432,16,BLUE,false,65);
        }
        line(c,22,405,548,405,1,LINE);
        text(c,"Chance of rain each hour",22,463,13,MUTE,false,485);
    }
    private void forecast(Canvas c){
        text(c,"Five days",604,38,25,INK,true,150);
        text(c,"Rain",833,36,14,MUTE,false,67);
        text(c,"Low   /   High",947,36,14,MUTE,false,109);
        for(int i=0;i<days.size();i++){
            JSONObject d=days.get(i);float y=83+i*47;
            if(i>0)line(c,604,y-29,1058,y-29,1,LINE);
            text(c,i==0?"Today":time(d.optLong("rise"),"EEE d"),604,y,16,INK,false,70);
            if(!d.isNull("code"))icon(c,678,y-25,31,d.optInt("code"),true);
            text(c,sky(d.optInt("code",-1)),716,y,13,MUTE,false,103);
            text(c,value(d,"rain","%"),835,y,16,BLUE,false,62);
            text(c,value(d,"low","°"),951,y,18,MUTE,true,40);
            text(c,value(d,"high","°"),1015,y,18,INK,true,40);
        }
    }
    private void quality(Canvas c){
        text(c,"Air quality",604,349,24,INK,true,170);
        if(!airFresh){text(c,"No recent air quality estimate",604,399,17,MUTE,false,430);return;}
        text(c,"Estimated at "+time(air.optLong("at"),"HH:mm"),900,346,14,MUTE,false,161);
        int n=(int)Math.round(air.optDouble("aqi"));
        int color=n<=50?SEA:n<=100?SUN:ALERT;
        text(c,"US AQI  "+n,604,405,32,color,true,145);
        text(c,airLabel(),767,402,17,INK,false,291);
        text(c,"PM2.5   "+value(air,"pm"," µg/m³")+"     ·     Regional air model",604,451,15,MUTE,false,442);
    }
}
