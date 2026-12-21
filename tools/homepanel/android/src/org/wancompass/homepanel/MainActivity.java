package org.wancompass.homepanel;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.AlertDialog;
import android.app.DatePickerDialog;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.BatteryManager;
import android.os.Bundle;
import android.os.Handler;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.net.URL;
import java.security.KeyStore;
import java.security.cert.CertificateFactory;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.Calendar;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.TrustManagerFactory;
import org.json.JSONArray;
import org.json.JSONObject;

public final class MainActivity extends Activity {
    private final int BG=Color.rgb(12,23,29), PANEL=Color.rgb(20,35,42), LINE=Color.rgb(46,65,74);
    private final int INK=Color.rgb(239,235,220), MUTED=Color.rgb(147,166,173);
    private final int GREEN=Color.rgb(100,216,180), AMBER=Color.rgb(245,185,101), RED=Color.rgb(244,130,124);
    private Typeface body, display;
    private final Handler handler=new Handler();
    private final ExecutorService executor=Executors.newSingleThreadExecutor();
    private JSONObject data=new JSONObject();
    private volatile long speedPoll;
    private final JSONObject[] latest=new JSONObject[2];
    private String server="", token="";
    private SSLContext tls;
    private boolean foreground=false, fetching=false, connected=false, dimmed=false;
    private long receivedAt=0;
    private SharedPreferences prefs;
    private LinearLayout root, nav, pages;
    private TextView clock, date, banner, source, automation, piHealth, tablet, pc, ports, lan, services, tests;
    private WeatherView outlook, weather;
    private TextView foot;
    private static final String NETWORK_KEY="Green = working   ·   Amber = needs attention   ·   Using now is traffic, not your connection's maximum speed";
    private final ArrayList<WanBlock> wanBlocks=new ArrayList<WanBlock>();
    private final ArrayList<View> pageViews=new ArrayList<View>();
    private final ArrayList<TextView> tabs=new ArrayList<TextView>();
    private int activePage=0;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN,WindowManager.LayoutParams.FLAG_FULLSCREEN);
        body=Typeface.createFromAsset(getAssets(),"body.ttf");
        display=Typeface.createFromAsset(getAssets(),"display.ttf");
        prefs=getSharedPreferences("panel",MODE_PRIVATE);
        try {data=new JSONObject(prefs.getString("cache","{}"));receivedAt=prefs.getLong("receivedAt",0);}catch(Exception ignored){}
        try {
            JSONObject c=new JSONObject(read(new FileInputStream(new File(getFilesDir(),"config.json")),32768));
            server=c.getString("server");token=c.getString("readToken");
            URL url=new URL(server);
            if(!"https".equals(url.getProtocol()) || url.getUserInfo()!=null || token.length()<32)throw new Exception();
            KeyStore store=KeyStore.getInstance(KeyStore.getDefaultType());store.load(null,null);
            InputStream cert=getAssets().open("panel.crt");
            store.setCertificateEntry("panel",CertificateFactory.getInstance("X.509").generateCertificate(cert));cert.close();
            TrustManagerFactory tm=TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());tm.init(store);
            tls=SSLContext.getInstance("TLS");tls.init(null,tm.getTrustManagers(),null);
        }catch(Exception error){server="";token="";}
        build();render();
    }
    private int dp(float x){return Math.round(x*getResources().getDisplayMetrics().density);}
    private GradientDrawable box(int color,int stroke){
        GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(dp(5));
        if(stroke!=0)d.setStroke(dp(1),stroke);return d;
    }
    private LinearLayout column(){LinearLayout v=new LinearLayout(this);v.setOrientation(LinearLayout.VERTICAL);return v;}
    private LinearLayout row(){LinearLayout v=new LinearLayout(this);v.setOrientation(LinearLayout.HORIZONTAL);return v;}
    private LinearLayout.LayoutParams lp(int width,int height){return new LinearLayout.LayoutParams(width<0?width:dp(width),height<0?height:dp(height));}
    private TextView text(String value,float size,int color,boolean numeric){
        TextView v=new TextView(this);v.setText(value);v.setTextColor(color);v.setTextSize(size);v.setTypeface(numeric?display:body);
        v.setIncludeFontPadding(false);return v;
    }
    private TextView label(String value){TextView t=text(value,12,MUTED,false);t.setLetterSpacing(.10f);return t;}
    private LinearLayout card(String title){
        LinearLayout v=column();v.setPadding(dp(17),dp(15),dp(17),dp(15));v.setBackground(box(PANEL,LINE));
        v.addView(label(title),lp(-1,24));return v;
    }
    private void addGap(LinearLayout v,int value){View space=new View(this);v.addView(space,lp(value,value));}
    private void build(){
        root=column();root.setBackgroundColor(BG);root.setPadding(dp(24),dp(18),dp(24),dp(14));setContentView(root);
        LinearLayout header=row();header.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout brand=column();brand.addView(label("WANCOMPASS   /   HOME"));
        brand.addView(text("Your home, at a glance.",29,INK,true));header.addView(brand,new LinearLayout.LayoutParams(0,dp(66),1));
        outlook=new WeatherView(this,body,display,true);
        outlook.setFocusable(true);outlook.setOnClickListener(v->selectPage(activePage==3?0:3));
        header.addView(outlook,lp(456,58));addGap(header,22);
        LinearLayout time=column();time.setGravity(Gravity.RIGHT);clock=text("",30,INK,true);date=text("",12,MUTED,false);
        time.addView(clock);time.addView(date);header.addView(time,lp(116,60));
        TextView menu=text("\u22ee",30,MUTED,false);menu.setGravity(Gravity.CENTER);menu.setContentDescription("Dashboard settings");
        menu.setOnClickListener(v->menu());header.addView(menu,lp(50,56));root.addView(header,lp(-1,72));
        nav=row();String[] names={"Home","Internet","Services","Weather","Devices","Groups","Speed tests","Review"};
        for(int i=0;i<names.length;i++){
            final int page=i;TextView tab=text(names[i],15,MUTED,false);tab.setGravity(Gravity.CENTER);
            tab.setPadding(dp(6),0,dp(6),0);tab.setOnClickListener(v->{
                if(page<4)selectPage(page);
                else startActivity(new Intent(this,Controls.class).putExtra("page",page-4));
            });tab.setFocusable(true);tabs.add(tab);
            nav.addView(tab,lp(108,45));
        }
        source=text("Connecting",12,MUTED,false);source.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
        nav.addView(source,new LinearLayout.LayoutParams(0,dp(45),1));root.addView(nav,lp(-1,50));
        banner=text("",13,AMBER,false);banner.setPadding(dp(10),dp(6),dp(10),dp(6));banner.setBackground(box(Color.rgb(46,39,29),0));
        root.addView(banner,lp(-1,34));addGap(root,10);
        pages=column();root.addView(pages,new LinearLayout.LayoutParams(-1,0,1));
        overview();network();servicePage();
        weather=new WeatherView(this,body,display,false);pages.addView(weather,lp(-1,-1));pageViews.add(weather);
        foot=text(NETWORK_KEY,11,MUTED,false);selectPage(0);
        foot.setGravity(Gravity.CENTER_VERTICAL);root.addView(foot,lp(-1,26));immersive();
    }
    private void overview(){
        LinearLayout page=row(),left=column(),right=column();
        page.addView(left,new LinearLayout.LayoutParams(0,-1,2.2f));addGap(page,12);page.addView(right,new LinearLayout.LayoutParams(0,-1,1));
        LinearLayout wans=row();for(int i=0;i<2;i++){
            if(i==1)addGap(wans,12);WanBlock block=new WanBlock(i,false);wanBlocks.add(block);
            wans.addView(block.view,new LinearLayout.LayoutParams(0,-1,1));
        }
        left.addView(wans,new LinearLayout.LayoutParams(-1,0,1.55f));addGap(left,12);
        LinearLayout links=card("WI-FI & RENEWALS");lan=text("Waiting for home network checks",14,INK,false);links.addView(lan,new LinearLayout.LayoutParams(-1,0,1));
        ports=text("",12,MUTED,false);links.addView(ports,lp(-1,32));left.addView(links,new LinearLayout.LayoutParams(-1,0,.8f));
        LinearLayout a=card("SMART HOME  /  VIVO");automation=text("Connecting",18,INK,true);a.addView(automation,new LinearLayout.LayoutParams(-1,0,1));
        right.addView(a,new LinearLayout.LayoutParams(-1,0,1));addGap(right,12);
        LinearLayout p=card("HOME MONITOR  /  PI");piHealth=text("Connecting",18,INK,true);p.addView(piHealth,new LinearLayout.LayoutParams(-1,0,1));
        right.addView(p,new LinearLayout.LayoutParams(-1,0,1));addGap(right,12);
        LinearLayout t=card("THIS DISPLAY");tablet=text("",14,INK,false);t.addView(tablet,new LinearLayout.LayoutParams(-1,0,1));
        right.addView(t,new LinearLayout.LayoutParams(-1,0,.85f));pages.addView(page,new LinearLayout.LayoutParams(-1,-1));pageViews.add(page);
    }
    private void network(){
        LinearLayout page=column(),line=row();
        for(int i=0;i<2;i++){
            if(i==1)addGap(line,12);WanBlock block=new WanBlock(i,true);wanBlocks.add(block);
            line.addView(block.view,new LinearLayout.LayoutParams(0,-1,1));
        }
        page.addView(line,new LinearLayout.LayoutParams(-1,0,1));addGap(page,12);
        LinearLayout c=card("UNDERSTANDING YOUR SPEED");tests=text("",13,INK,false);c.addView(tests,lp(-1,72));
        page.addView(c,lp(-1,120));pages.addView(page,new LinearLayout.LayoutParams(-1,-1));pageViews.add(page);
    }
    private void servicePage(){
        LinearLayout page=column();LinearLayout c=card("HOME SERVICES");services=text("",18,INK,false);c.addView(services,new LinearLayout.LayoutParams(-1,0,1));
        pc=text("",16,MUTED,false);c.addView(pc,lp(-1,48));page.addView(c,new LinearLayout.LayoutParams(-1,0,1));
        addGap(page,12);TextView note=text("This screen has read-only access. Network administration and automation editing stay on the servers.",15,MUTED,false);
        page.addView(note,lp(-1,54));pages.addView(page,new LinearLayout.LayoutParams(-1,-1));pageViews.add(page);
    }
    private void selectPage(int page){
        foot.setText(page==3?"Weather by Open-Meteo   ·   Air quality by CAMS via Open-Meteo   ·   Regional model estimates   ·   Times in IST":NETWORK_KEY);
        activePage=page;for(int i=0;i<pageViews.size();i++)pageViews.get(i).setVisibility(i==page?View.VISIBLE:View.GONE);
        for(int i=0;i<tabs.size();i++){tabs.get(i).setTextColor(i==page?INK:MUTED);tabs.get(i).setBackground(i==page?box(PANEL,LINE):null);}
    }
    private class WanBlock {
        final int index;final boolean detailed;final LinearLayout view;final TextView state,down,up,quality,daily,wired;final Graph graph;
        WanBlock(int index,boolean detailed){
            this.index=index;this.detailed=detailed;view=card(index==0?"PRIMARY INTERNET":"SECONDARY INTERNET");
            state=text("Checking connection",25,MUTED,true);view.addView(state,lp(-1,34));
            down=text("\u2014",26,INK,true);view.addView(down,lp(-1,38));
            up=text("",12,MUTED,false);view.addView(up,lp(-1,29));
            graph=new Graph(MainActivity.this,index);view.addView(graph,new LinearLayout.LayoutParams(-1,0,1));
            quality=text("",12,MUTED,false);view.addView(quality,lp(-1,28));
            daily=text("",12,MUTED,false);view.addView(daily,lp(-1,24));
            wired=text("",12,AMBER,false);view.addView(wired,lp(-1,detailed?48:38));
        }
        void update(JSONObject wan,boolean fresh){
            if(wan==null)wan=new JSONObject();
            double passes=number(wan,"webPasses");String status=!fresh||!finite(passes)?"Waiting for a fresh check":passes>=2?"Internet working":passes>=1?"Some checks failed":"Internet check failed";
            state.setText(status);state.setTextColor(!fresh||!finite(passes)?MUTED:passes>=2?GREEN:passes>=1?AMBER:RED);
            down.setText("Using now: "+fmt(number(wan,"down"))+" Mbps");up.setText("\u2193 downloading   \u00b7   \u2191 sending "+fmt(number(wan,"up"))+" Mbps");
            quality.setText(detailed?"Response "+fmt(number(wan,"rtt"))+" ms  \u00b7  Missed replies "+fmt(number(wan,"loss"))+"%":"Low usage is normal when nobody is downloading.");
            daily.setText("Used today  \u2193 "+bytes(number(wan,"dailyDown"))+"   \u2191 "+bytes(number(wan,"dailyUp")));
            JSONObject test=wan.optJSONObject("wired");
            JSONObject check=latest[index],pi=check==null?null:check.optJSONObject("pi_test");
            boolean usePi=pi!=null&&pi.optLong("ts")>(test==null?0:test.optLong("at"));
            double stamp=usePi?number(pi,"ts"):number(test,"at");
            double age=System.currentTimeMillis()/1000.0-stamp;
            String title=age>=0&&age<=86400?"Latest test":"Past test";
            String origin=usePi?"Pi · hardware limited":"Wired PC";
            if(check!=null&&check.optLong("pi_failed_at")>0&&(!finite(stamp)||check.optLong("pi_failed_at")>stamp))title="Pi failed · previous";
            wired.setText(finite(stamp)&&stamp>0?title+"   ↓ "+fmt(usePi?number(pi,"down_mbps"):number(test,"down"))+"   ↑ "+fmt(usePi?number(pi,"up_mbps"):number(test,"up"))+" Mbps\n"+origin+" · "+ago(stamp):"Open Speed tests to check this connection");
            graph.invalidate();
        }
    }
    private class Graph extends View {
        final int index;final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);final Path path=new Path();
        Graph(Context c,int index){super(c);this.index=index;setContentDescription("Download and upload traffic history");}
        @Override protected void onDraw(Canvas canvas){
            JSONArray points=data.optJSONArray("history");int count=points==null?0:points.length();float w=getWidth(),h=getHeight();
            paint.setStrokeWidth(dp(1));paint.setColor(LINE);for(int i=1;i<4;i++)canvas.drawLine(0,h*i/4,w,h*i/4,paint);
            if(count<2)return;double maximum=1;
            for(int i=0;i<count;i++)for(String d:new String[]{"down","up"}){double n=number(points.optJSONObject(i),(index==0?"a":"b")+d);if(finite(n))maximum=Math.max(maximum,n);}
            if(!finite(maximum))maximum=1;
            for(String direction:new String[]{"down","up"}){
                paint.setColor(direction.equals("down")?GREEN:AMBER);paint.setStrokeWidth(dp(2));paint.setStyle(Paint.Style.STROKE);path.reset();boolean open=false;
                for(int i=0;i<count;i++){
                    double value=number(points.optJSONObject(i),(index==0?"a":"b")+direction);if(!finite(value)){open=false;continue;}
                    float x=dp(2)+(w-dp(4))*i/(count-1),y=(float)(h-dp(6)-(h-dp(12))*value/maximum);
                    if(open)path.lineTo(x,y);else{path.moveTo(x,y);open=true;}
                }canvas.drawPath(path,paint);paint.setStyle(Paint.Style.FILL);
            }
        }
    }
    private void render(){
        outlook.update(data.optJSONObject("weather"));
        weather.update(data.optJSONObject("weather"));
        JSONObject pi=data.optJSONObject("pi"),a=data.optJSONObject("automation");
        boolean current=connected&&receivedAt>0&&System.currentTimeMillis()-receivedAt<35000;
        boolean fresh=current&&pi!=null&&pi.optBoolean("fresh");
        source.setText(current?(fresh?"Updated "+fmt(number(pi,"age"))+"s ago":"Monitor update delayed"):"Showing saved information");source.setTextColor(fresh?GREEN:AMBER);
        String warning=server.length()==0?"This display needs its server connection configured.":!current?"Cannot reach the dashboard server. Saved information may be old.":!fresh?"The home monitor has not sent a fresh update. Internet status is unknown.":"";
        if(fresh){JSONArray checks=data.optJSONArray("wans");int working=0;if(checks!=null)for(int i=0;i<checks.length();i++)if(number(checks.optJSONObject(i),"webPasses")>=2)working++;
            warning=working==2?"Both Internet connections passed their checks.":working==1?"One Internet connection needs attention. The other passed its checks.":"Internet checks need attention. See the connections below.";}
        boolean renewalDue=false;for(int i=0;i<2;i++){String renewal=prefs.getString("renewal"+i,"");if(!renewal.isEmpty()&&daysUntil(renewal)<=7){renewalDue=true;warning+="  "+(i==0?"Primary":"Secondary")+" renewal needs attention.";}}
        boolean allGood=fresh&&warning.startsWith("Both")&&!renewalDue;
        banner.setTextColor(allGood?GREEN:AMBER);banner.setBackground(box(allGood?Color.rgb(22,48,43):Color.rgb(46,39,29),0));
        banner.setText(warning);banner.setVisibility(warning.length()==0?View.GONE:View.VISIBLE);
        JSONArray wans=data.optJSONArray("wans");for(WanBlock b:wanBlocks)b.update(wans==null?new JSONObject():wans.optJSONObject(b.index),fresh);
        automation.setText(!current?"Server not reachable":a!=null&&a.optBoolean("online")?"Automation server online\nRunning for "+duration(number(a,"uptime"))+"\nDevice controls not linked yet":"Automation server not responding");
        automation.setTextColor(current&&a!=null&&a.optBoolean("online")?GREEN:AMBER);
        piHealth.setText(fresh?"Monitoring your Internet\nLast update "+fmt(number(pi,"age"))+"s ago\n"+fmt(number(pi,"temp"))+"\u00b0C  \u00b7  "+fmt(number(pi,"available"))+" MiB free":"No fresh update\nCheck the Pi's power and network");
        piHealth.setTextColor(fresh?GREEN:AMBER);
        StringBuilder links=new StringBuilder();JSONArray devices=data.optJSONArray("lan");int wifiSeen=0,wifiChecked=0;String switchState="not checked";
        if(devices!=null)for(int i=0;i<devices.length();i++){
            JSONObject d=devices.optJSONObject(i);boolean replies=fresh&&number(d,"replies")==100;
            if(d.optString("name").startsWith("Deco")){if(replies)wifiSeen++;if(fresh&&finite(number(d,"replies")))wifiChecked++;}
            if(d.optString("name").equals("ES208G"))switchState=replies?"responding":fresh&&number(d,"replies")==0?"not responding":"not checked";
        }
        links.append(fresh&&wifiChecked==2?"Wi-Fi points: "+wifiSeen+" of 2 responding  \u00b7  Switch "+switchState:"Wi-Fi: waiting for complete checks  \u00b7  Switch "+switchState);
        JSONArray renewals=data.optJSONArray("renewals");for(int i=0;i<2;i++){
            JSONObject r=renewals==null?null:renewals.optJSONObject(i);links.append("\n").append(i==0?"Primary renewal: ":"Secondary renewal: ");
            String selected=prefs.getString("renewal"+i,r==null||r.isNull("date")?"":r.optString("date"));
            if(selected.isEmpty())links.append("tap menu to set date");else{long days=daysUntil(selected);links.append(selected).append(days<0?" (date passed)":days==0?" (today)":" (in "+days+" days)");}
        }lan.setText(links.toString());
        StringBuilder ps=new StringBuilder("Router cable links: ");JSONObject router=data.optJSONObject("router");JSONArray portList=router==null?null:router.optJSONArray("ports");
        int gigabit=0,seenPorts=0,activePorts=0;
        if(portList!=null)for(int i=0;i<portList.length();i++){JSONObject port=portList.optJSONObject(i);double speed=number(port,"mbps");if(finite(speed)){seenPorts++;if(speed>0)activePorts++;if(speed==1000)gigabit++;}}
        ports.setText(!fresh||seenPorts==0?"Router cable speeds: waiting for a fresh check":gigabit==5?"All 5 router cable links are running at 1 Gbps":activePorts+" of "+seenPorts+" router cable links active \u00b7 "+gigabit+" at 1 Gbps");
        JSONObject agent=data.optJSONObject("pc");boolean online=current&&agent!=null&&agent.optBoolean("online");
        pc.setText(online?"PC speed-test runner online":"PC speed-test runner offline \u00b7 home monitoring continues");pc.setTextColor(online?GREEN:AMBER);
        services.setText("Vivo dashboard   "+(current?"Online":"Unavailable")+"\n\nVivo automation   "+(current&&a!=null&&a.optBoolean("online")?"Running":"Unknown / unavailable")+"\n\nPi network monitor   "+(fresh?"Fresh data":"Stale / unavailable"));
        JSONObject speed=data.optJSONObject("phoneSpeed");
        tests.setText("Using now = traffic being used, not your maximum speed. Near zero is normal when idle.\n"+
            (speed==null?"Vivo Wi-Fi: no test recorded yet.":"Vivo Wi-Fi: "+fmt(number(speed,"down"))+" / "+fmt(number(speed,"up"))+" Mbps \u00b7 "+ago(number(speed,"at"))+" \u00b7 WAN unverified")+"\nWi-Fi and wired results remain separate; speeds are not added together.");
        Intent battery=registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        ActivityManager.MemoryInfo memory=new ActivityManager.MemoryInfo();((ActivityManager)getSystemService(ACTIVITY_SERVICE)).getMemoryInfo(memory);
        int level=battery==null?-1:battery.getIntExtra(BatteryManager.EXTRA_LEVEL,-1);boolean charging=battery!=null&&battery.getIntExtra(BatteryManager.EXTRA_PLUGGED,0)!=0;
        if(charging)getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        tablet.setText((level<0?"\u2014":level+"%")+" battery  \u00b7  "+(charging?"Charging":"Plug in for always-on display")+"\n"+(memory.availMem/1048576)+" MiB free memory\nOwner controls lock after 3 min");
        tick();
    }
    private void tick(){
        clock.setText(new SimpleDateFormat("HH:mm",Locale.US).format(new Date()));date.setText(new SimpleDateFormat("EEE, dd MMM",Locale.US).format(new Date()));
        int hour=Integer.parseInt(new SimpleDateFormat("H",Locale.US).format(new Date()));
        boolean night=hour>=23||hour<7;WindowManager.LayoutParams p=getWindow().getAttributes();p.screenBrightness=dimmed?.06f:night?.15f:.7f;getWindow().setAttributes(p);
    }
    private final Runnable loop=new Runnable(){public void run(){if(!foreground)return;tick();fetch();handler.postDelayed(this,10000);}};
    private void refreshSpeed(){
        if(android.os.SystemClock.elapsedRealtime()<speedPoll)return;
        speedPoll=android.os.SystemClock.elapsedRealtime()+45000;
        try{
            HttpsURLConnection c=(HttpsURLConnection)new URL(Controls.controllerUrl(this)+"/api/guest").openConnection();
            c.setSSLSocketFactory(Controls.controllerTls(this));c.setInstanceFollowRedirects(false);
            c.setConnectTimeout(2500);c.setReadTimeout(5000);
            c.setRequestProperty("Authorization",Controls.guestAuth(this));
            try{
                if(c.getResponseCode()!=200)return;
                JSONArray paths=new JSONObject(read(c.getInputStream(),262144)).getJSONArray("paths");
                runOnUiThread(()->{
                    for(int i=0;i<paths.length();i++){
                        JSONObject item=paths.optJSONObject(i);if(item==null)continue;
                        String name=item.optString("name");
                        if(name.equals("WAN1")||name.equals("WAN2")){
                            int n=name.equals("WAN1")?0:1;latest[n]=item;
                            prefs.edit().putString("lastCheck"+n,item.toString()).apply();
                        }
                    }
                    if(foreground)render();
                });
            }finally{c.disconnect();}
        }catch(Exception ignored){} // Retain the last dated check if the Pi cannot be contacted.
    }
    private void fetch(){
        if(fetching||server.length()==0)return;fetching=true;
        executor.execute(()->{
            JSONObject next=null;String error=null;
            try {
                HttpsURLConnection c=(HttpsURLConnection)new URL(server+"/v1/status").openConnection();
                c.setSSLSocketFactory(tls.getSocketFactory());c.setConnectTimeout(4000);c.setReadTimeout(8000);
                c.setRequestProperty("Authorization","Bearer "+token);c.setRequestProperty("Accept","application/json");
                try{if(c.getResponseCode()!=200)throw new Exception("HTTP "+c.getResponseCode());next=new JSONObject(read(c.getInputStream(),262144));}
                finally{c.disconnect();}
            }catch(Exception e){error=e.getClass().getSimpleName();}
            final JSONObject result=next;
            runOnUiThread(()->{fetching=false;connected=result!=null;if(result!=null){data=result;receivedAt=System.currentTimeMillis();prefs.edit().putString("cache",data.toString()).putLong("receivedAt",receivedAt).apply();}render();});
            refreshSpeed();
        });
    }
    private void menu(){new AlertDialog.Builder(this).setTitle("Display settings").setItems(new String[]{"Refresh now","Toggle dim display","Set renewal dates","Android settings","Home app settings"},(dialog,which)->{
        if(which==0)fetch();else if(which==1){dimmed=!dimmed;tick();}else if(which==2)renewalMenu();else if(which==3)startActivity(new Intent(Settings.ACTION_SETTINGS));else startActivity(new Intent(Settings.ACTION_HOME_SETTINGS));
    }).show();}
    private void renewalMenu(){new AlertDialog.Builder(this).setTitle("Renewal reminder on this display").setItems(new String[]{"Primary Internet","Secondary Internet"},(d,index)->{
        Calendar today=Calendar.getInstance();DatePickerDialog picker=new DatePickerDialog(this,(view,year,month,day)->{
            prefs.edit().putString("renewal"+index,String.format(Locale.US,"%04d-%02d-%02d",year,month+1,day)).apply();render();
        },today.get(Calendar.YEAR),today.get(Calendar.MONTH),today.get(Calendar.DAY_OF_MONTH));
        picker.setTitle(index==0?"Primary renewal date":"Secondary renewal date");
        picker.setButton(android.content.DialogInterface.BUTTON_NEUTRAL,"Clear date",(dialog,which)->{prefs.edit().remove("renewal"+index).apply();render();});picker.show();
    }).show();}
    private static long daysUntil(String iso){
        try{SimpleDateFormat format=new SimpleDateFormat("yyyy-MM-dd",Locale.US);format.setLenient(false);
            Calendar c=Calendar.getInstance();c.set(Calendar.HOUR_OF_DAY,0);c.set(Calendar.MINUTE,0);c.set(Calendar.SECOND,0);c.set(Calendar.MILLISECOND,0);
            return Math.round((format.parse(iso).getTime()-c.getTimeInMillis())/86400000.0);
        }catch(Exception ignored){return -1;}
    }
    private void immersive(){getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN|View.SYSTEM_UI_FLAG_HIDE_NAVIGATION|View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY|View.SYSTEM_UI_FLAG_LAYOUT_STABLE);}
    @Override protected void onResume(){
        super.onResume();foreground=true;speedPoll=0;
        for(int i=0;i<2;i++)if(latest[i]==null)try{latest[i]=new JSONObject(prefs.getString("lastCheck"+i,"{}"));}catch(Exception ignored){}
        handler.removeCallbacks(loop);handler.post(loop);immersive();
    }
    @Override protected void onPause(){super.onPause();foreground=false;handler.removeCallbacks(loop);}
    @Override protected void onDestroy(){foreground=false;handler.removeCallbacksAndMessages(null);executor.shutdownNow();super.onDestroy();}
    @Override public void onBackPressed(){menu();}
    private static String read(InputStream input,int maximum)throws Exception{
        try{ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] b=new byte[8192];int n;
            while((n=input.read(b))!=-1){if(out.size()+n>maximum)throw new Exception("Response too large");out.write(b,0,n);}return out.toString("UTF-8");}
        finally{input.close();}
    }
    private static double number(JSONObject o,String key){return o==null||o.isNull(key)?Double.NaN:o.optDouble(key,Double.NaN);}
    private static boolean finite(double n){return !Double.isNaN(n)&&!Double.isInfinite(n);}
    private static String fmt(double n){return !finite(n)?"\u2014":n>=100?String.format(Locale.US,"%.0f",n):String.format(Locale.US,"%.1f",n);}
    private static String bytes(double n){return !finite(n)?"\u2014":n>=1073741824?fmt(n/1073741824)+" GiB":fmt(n/1048576)+" MiB";}
    private static String duration(double n){if(!finite(n))return "\u2014";long m=(long)n/60;return m>=1440?(m/1440)+"d "+((m%1440)/60)+"h":m>=60?(m/60)+"h "+(m%60)+"m":m+"m";}
    private static String ago(double ts){if(!finite(ts))return "Time unknown";double age=System.currentTimeMillis()/1000.0-ts;return age<0?"Clock mismatch":duration(age)+" ago";}
}
