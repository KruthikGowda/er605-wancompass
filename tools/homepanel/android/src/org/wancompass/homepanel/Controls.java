package org.wancompass.homepanel;

import android.app.*;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.os.*;
import android.content.Intent;
import android.content.SharedPreferences;
import android.provider.Settings;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.net.URL;
import java.security.KeyStore;
import java.security.cert.CertificateFactory;
import java.text.SimpleDateFormat;
import java.util.*;
import java.util.concurrent.*;
import javax.net.ssl.*;
import org.json.*;

/** Short-lived owner console. No inventory, password or previews in preferences. */
public final class Controls extends Activity {
    private static final int BG=0xff0c171d, CARD=0xff14232a, INK=0xffefebdc,
        MUTE=0xffaac0c5, TEAL=0xff64d8b4, GOLD=0xfff5b965;
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private final Handler handler=new Handler();
    private final Runnable lock=()->finish();
    private final Runnable poll=()->refresh();
    private String role="";
    private TextView brand,exitButton,refreshButton,passDots,signInButton,passMessage;
    private final StringBuilder digits=new StringBuilder();
    private boolean entering;
    private LinearLayout header;
    private final String[] periods={"day","month","year"};
    private int page,period,offset;
    private boolean busy,closed,all;
    private String query="",authorization="",base="",mode="";
    private SSLSocketFactory tls;
    private LinearLayout body;
    private TextView status;
    private Typeface bodyFont,display;
    private JSONObject panel;
    private final ArrayList<JSONObject> devices=new ArrayList<>();
    private final Map<String,JSONObject> byId=new HashMap<>();
    private final ArrayList<Dialog> dialogs=new ArrayList<>();
    private interface Result {void show(JSONObject result) throws Exception;}
    private int dp(int v){return Math.round(v*getResources().getDisplayMetrics().density);}
    private LinearLayout row(){LinearLayout v=new LinearLayout(this);v.setGravity(Gravity.CENTER_VERTICAL);return v;}
    private LinearLayout column(){LinearLayout v=row();v.setOrientation(LinearLayout.VERTICAL);return v;}
    private void box(View v,int color){
        GradientDrawable bg=new GradientDrawable();bg.setColor(color);bg.setCornerRadius(dp(6));v.setBackground(bg);
    }
    private <T extends View>T add(LinearLayout parent,T v,int width,int height,float weight){
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(width<0?width:dp(width),height<0?height:dp(height),weight);
        p.setMargins(dp(3),dp(3),dp(3),dp(3));parent.addView(v,p);return v;
    }
    private TextView label(LinearLayout parent,String text,int size,int color,float weight){
        TextView v=new TextView(this);v.setText(text);v.setTextSize(size);v.setTextColor(color);
        v.setTypeface(size>=22?display:bodyFont);v.setGravity(Gravity.CENTER_VERTICAL);
        return add(parent,v,weight>0?0:-2,-2,weight);
    }
    private TextView button(LinearLayout parent,String name,boolean active,Runnable action){
        TextView t=label(parent,name,15,active?BG:INK,0);t.setGravity(Gravity.CENTER);t.setMinHeight(dp(45));
        t.setPadding(dp(14),dp(6),dp(14),dp(6));box(t,active?TEAL:0xff243b44);t.setFocusable(true);
        t.setOnClickListener(v->{if(!busy)action.run();});return t;
    }
    private LinearLayout line(LinearLayout parent){
        LinearLayout v=add(parent,row(),-1,-2,0);box(v,CARD);v.setPadding(dp(12),dp(7),dp(12),dp(7));return v;
    }
    private LinearLayout list(){
        ScrollView scroll=add(body,new ScrollView(this),-1,0,1);LinearLayout content=column();
        scroll.addView(content,new ScrollView.LayoutParams(-1,-2));return content;
    }
    private AlertDialog show(AlertDialog.Builder b){
        AlertDialog a=b.create();a.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        a.setOnDismissListener(d->dialogs.remove(a));dialogs.add(a);a.show();return a;
    }
    private void info(String heading,String message){
        show(new AlertDialog.Builder(this).setTitle(heading).setMessage(message).setPositiveButton("Close",null));
    }
    private void confirm(String heading,String message,String yes,Runnable action){
        show(new AlertDialog.Builder(this).setTitle(heading).setMessage(message).setNegativeButton("Cancel",null)
            .setPositiveButton(yes,(d,w)->action.run()));
    }
    private static JSONObject json(Object... items){
        JSONObject j=new JSONObject();
        try{for(int i=0;i<items.length;i+=2)j.put((String)items[i],items[i+1]);}
        catch(JSONException e){throw new IllegalArgumentException(e);}return j;
    }
    private static String read(InputStream in)throws IOException{
        try(InputStream s=in;ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] buf=new byte[8192];int n;
            while((n=s.read(buf))!=-1){if(out.size()+n>2097152)throw new IOException();out.write(buf,0,n);}
            return out.toString("UTF-8");
        }
    }
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE|WindowManager.LayoutParams.FLAG_FULLSCREEN);
        page=getIntent().getIntExtra("page",0);
        bodyFont=Typeface.createFromAsset(getAssets(),"body.ttf");
        display=Typeface.createFromAsset(getAssets(),"display.ttf");
        LinearLayout root=column();root.setBackgroundColor(BG);root.setPadding(dp(18),dp(10),dp(18),dp(10));
        setContentView(root);
        header=add(root,row(),-1,-2,0);brand=label(header,"WANCOMPASS",15,TEAL,1);
        status=label(header,"",13,MUTE,1);
        refreshButton=button(header,"Refresh",false,this::refresh);
        exitButton=button(header,"Home",false,this::finish);
        exitButton.setOnClickListener(v->finish());
        body=add(root,column(),-1,0,1);
        try{
            base=controllerUrl(this);
            tls=controllerTls(this);
            if(page==2){
                role="guest";brand.setText("WANCOMPASS   /   SPEED TESTS");
                authorization=guestAuth(this);refresh();
            }else login("");
        }catch(Exception e){label(body,"Check the tablet connection settings.",24,GOLD,0);}
        onUserInteraction();
    }
    static String controllerUrl(Activity activity)throws Exception{
            String base=read(new FileInputStream(new File(activity.getFilesDir(),"controller.url"))).trim();
            URL url=new URL(base);
            if(!url.getProtocol().equals("https")||url.getUserInfo()!=null)throw new IOException();
            return base;
    }
    static javax.net.ssl.SSLSocketFactory controllerTls(Activity activity)throws Exception{
            KeyStore ks=KeyStore.getInstance(KeyStore.getDefaultType());ks.load(null,null);
            try(InputStream cert=new FileInputStream(new File(activity.getFilesDir(),"controller.crt"))){
                ks.setCertificateEntry("controller",CertificateFactory.getInstance("X.509").generateCertificate(cert));
            }
            TrustManagerFactory tm=TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());tm.init(ks);
            SSLContext sc=SSLContext.getInstance("TLS");sc.init(null,tm.getTrustManagers(),null);return sc.getSocketFactory();
    }
    static String guestAuth(Activity activity)throws Exception{
        return basic("guest",read(new FileInputStream(new File(activity.getFilesDir(),"guest.key"))).trim());
    }
    private static String basic(String user,String code){
        return "Basic "+android.util.Base64.encodeToString((user+":"+code).getBytes(java.nio.charset.StandardCharsets.UTF_8),2);
    }
    private void login(String message){
        handler.removeCallbacks(poll);
        role="";authorization="";entering=true;panel=null;byId.clear();devices.clear();clearDigits();
        brand.setText("WANCOMPASS   /   HOME");status.setText("");
        header.setVisibility(View.VISIBLE);refreshButton.setVisibility(View.GONE);exitButton.setText("Cancel");
        body.removeAllViews();body.setGravity(Gravity.CENTER);
        LinearLayout pad=add(body,column(),410,-2,0);
        pad.setGravity(Gravity.CENTER_HORIZONTAL);
        label(pad,"Enter your code",32,INK,0);
        passMessage=label(pad,message.isEmpty()?"Use your family or owner code.":message,15,message.isEmpty()?MUTE:GOLD,0);
        passDots=label(pad,"",22,TEAL,0);passDots.setGravity(Gravity.CENTER);passDots.setMinHeight(dp(46));
        for(String[] row:new String[][]{{"1","2","3"},{"4","5","6"},{"7","8","9"},{"Clear","0","Delete"}}){
            LinearLayout keys=add(pad,row(),-1,62,0);
            for(String key:row){
                TextView t=button(keys,key,false,()->typeKey(key));
                t.setTextSize(key.length()==1?24:16);
                LinearLayout.LayoutParams lp=(LinearLayout.LayoutParams)t.getLayoutParams();
                lp.width=0;lp.weight=1;lp.height=-1;
            }
        }
        signInButton=button(pad,"Sign in",true,this::submit);
        signInButton.getLayoutParams().width=-1;signInButton.setMinHeight(dp(54));
        updateDots();
        label(pad,"Locks after 3 minutes of inactivity",13,MUTE,0);
    }
    private void clearDigits(){
        for(int i=0;i<digits.length();i++)digits.setCharAt(i,'0');
        digits.setLength(0);
    }
    private void updateDots(){
        int n=digits.length();
        passDots.setText(n==0?"—":new String(new char[n]).replace("\0","●  ").trim());
        passDots.setContentDescription(n+" digits entered");
        boolean ready=n==8||n==10;
        signInButton.setEnabled(ready);signInButton.setAlpha(ready?1f:.4f);
    }
    private void typeKey(String key){
        if(busy||!entering)return;
        if(key.equals("Clear"))clearDigits();
        else if(key.equals("Delete")){
            if(digits.length()>0){digits.setCharAt(digits.length()-1,'0');digits.setLength(digits.length()-1);}
        }else if(digits.length()<10)digits.append(key);
        passMessage.setText("Enter all digits, then tap Sign in.");passMessage.setTextColor(MUTE);
        updateDots();
    }
    private void submit(){
        if(busy||!entering||!signInButton.isEnabled())return;
        // Code length selects the existing login name. Only the Pi authenticates it.
        role=digits.length()==10?"owner":"family";
        page=role.equals("owner")?4:2;
        authorization=basic(role,digits.toString());clearDigits();updateDots();
        passMessage.setText("Checking your code…");
        refresh();
    }
    @Override public boolean onKeyDown(int key,KeyEvent event){
        if(entering){
            if(key>=KeyEvent.KEYCODE_0&&key<=KeyEvent.KEYCODE_9){typeKey(String.valueOf(key-KeyEvent.KEYCODE_0));return true;}
            if(key==KeyEvent.KEYCODE_DEL){typeKey("Delete");return true;}
            if(key==KeyEvent.KEYCODE_ENTER){submit();return true;}
        }
        return super.onKeyDown(key,event);
    }
    @Override public void onUserInteraction(){handler.removeCallbacks(lock);handler.postDelayed(lock,180000);}
    @Override protected void onPause(){super.onPause();closed=true;clearDigits();authorization="";handler.removeCallbacksAndMessages(null);
        for(Dialog d:new ArrayList<>(dialogs))d.dismiss();finish();}
    @Override protected void onDestroy(){worker.shutdownNow();handler.removeCallbacksAndMessages(null);super.onDestroy();}
    private void api(String path,JSONObject payload,Result callback){
        if(busy||closed||authorization.isEmpty())return;
        handler.removeCallbacks(poll);busy=true;status.setText("Checking with the Pi…");final String auth=authorization;
        final String endpoint=role.equals("owner")?path:payload==null?role:role+"/"+(path.equals("speedtest")?"pi":path);
        worker.execute(()->{
            JSONObject result=null;int code=0;HttpsURLConnection c=null;
            try{
                c=(HttpsURLConnection)new URL(base+"/api/"+endpoint).openConnection();c.setSSLSocketFactory(tls);
                c.setInstanceFollowRedirects(false);c.setUseCaches(false);c.setConnectTimeout(5000);c.setReadTimeout(55000);
                c.setRequestProperty("Authorization",auth);
                if(payload!=null){
                    c.setRequestProperty("Origin",base);c.setRequestProperty("X-WANCompass","wired");
                    c.setRequestProperty("Content-Type","application/json");c.setRequestMethod("POST");c.setDoOutput(true);
                    byte[] data=path.equals("wired")?new byte[0]:payload.toString().getBytes("UTF-8");
                    c.setFixedLengthStreamingMode(data.length);
                    try(OutputStream out=c.getOutputStream()){out.write(data);}
                }
                code=c.getResponseCode();if(code!=401)result=new JSONObject(read(code<400?c.getInputStream():c.getErrorStream()));
            }catch(Exception ignored){}finally{if(c!=null)c.disconnect();}
            final int http=code;final JSONObject response=result;
            runOnUiThread(()->{
                if(closed||isFinishing())return;busy=false;
                if(http==401){
                    if(role.equals("guest"))status.setText("Guest access needs setup.");
                    else login("Code not accepted. Try again.");
                    return;
                }
                if(response==null||http>=400){
                    String msg=http==429?"Please wait before trying again.":payload==null?"Cannot refresh. Check Wi-Fi and the Pi.":"Result uncertain. Refresh before repeating this action.";
                    if(response!=null)msg=response.optString("error",response.optString("reason",msg));
                    status.setText("Refresh required");
                    if(entering){login(http==429?"Please wait before trying again.":"Cannot reach the Pi. Try again.");return;}
                    info("Could not finish",msg);return;
                }
                if(entering){
                    entering=false;body.setGravity(Gravity.TOP);
                    brand.setText("WANCOMPASS   /   "+role.toUpperCase(Locale.US));
                    refreshButton.setVisibility(View.VISIBLE);exitButton.setText("Log out");
                }
                status.setText("Updated "+new SimpleDateFormat("HH:mm:ss",Locale.US).format(new Date()));
                try{callback.show(response);}catch(Exception e){info("Incomplete response","Refresh the list before continuing.");}
                if(!busy)handler.postDelayed(poll,page==2?10000:45000);
            });
        });
    }
    private void refresh(){
        if(!dialogs.isEmpty()){handler.postDelayed(poll,10000);return;}
        if(page==2){api("wired",null,this::speed);return;}
        api("panel",null,d->{
            panel=d;devices.clear();byId.clear();JSONArray list=d.getJSONArray("devices");
            for(int i=0;i<list.length();i++){JSONObject item=list.getJSONObject(i);devices.add(item);byId.put(item.getString("mac"),item);}
            if(mode.isEmpty())mode=d.optBoolean("capture")?"verified":"partial";
            render();
        });
    }
    private void navigate(int next){
        if(!role.equals("owner")||entering||busy)return;
        page=next;offset=0;query="";all=false;
        if(next!=2&&panel!=null)render();
        else {tabs();label(body,"Loading…",18,MUTE,0);}
        refresh();
    }
    private void section(LinearLayout row,String title,int id){
        TextView t=button(row,title,false,()->navigate(id));
        t.setTextSize(14);
        t.setTextColor(page==id?TEAL:MUTE);
        box(t,page==id?0xff16372f:BG);
    }
    private void tabs(){
        body.removeAllViews();
        if(!role.equals("owner"))return;
        LinearLayout nav=add(body,row(),-1,-2,0);
        boolean inspect=page==0||page==1||page==3;
        button(nav,"Home",page==4,()->navigate(4));
        button(nav,"Inspector",inspect,()->navigate(0));
        button(nav,"Speed tests",page==2,()->navigate(2));
        if(inspect){
            label(nav,"",12,MUTE,1);
            section(nav,"Devices",0);
            section(nav,"Groups",1);
            section(nav,"Review",3);
        }
    }
    private void settings(){
        if(!role.equals("owner")||entering)return;
        SharedPreferences prefs=getSharedPreferences("panel",MODE_PRIVATE);
        String dim=prefs.getBoolean("dimmed",false)?"Use normal brightness":"Dim display";
        show(new AlertDialog.Builder(this).setTitle("Display settings").setItems(
            new String[]{"Set renewal dates",dim,"Android settings","Home app settings"},(dialog,which)->{
                if(which==0)renewalMenu(prefs);
                if(which==1){
                    prefs.edit().putBoolean("dimmed",!prefs.getBoolean("dimmed",false)).apply();
                    info("Brightness saved","The shared Home screen will use this setting.");
                }
                if(which>=2)startActivity(new Intent(which==2?Settings.ACTION_SETTINGS:Settings.ACTION_HOME_SETTINGS));
            }).setNegativeButton("Close",null));
    }
    private void renewalMenu(SharedPreferences prefs){
        show(new AlertDialog.Builder(this).setTitle("Renewal reminder on this display")
            .setItems(new String[]{"Primary Internet","Secondary Internet"},(d,index)->{
                Calendar today=Calendar.getInstance();
                DatePickerDialog picker=new DatePickerDialog(this,(view,year,month,day)->
                    prefs.edit().putString("renewal"+index,String.format(Locale.US,"%04d-%02d-%02d",year,month+1,day)).apply(),
                    today.get(Calendar.YEAR),today.get(Calendar.MONTH),today.get(Calendar.DAY_OF_MONTH));
                picker.setTitle(index==0?"Primary renewal date":"Secondary renewal date");
                picker.setButton(android.content.DialogInterface.BUTTON_NEUTRAL,"Clear date",(dialog,which)->prefs.edit().remove("renewal"+index).apply());
                picker.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
                dialogs.add(picker);picker.setOnDismissListener(x->dialogs.remove(picker));picker.show();
            }));
    }
    private static String units(double n){
        if(Double.isNaN(n))return "—";
        return n>=1e9?String.format(Locale.US,"%.2f GB",n/1e9):String.format(Locale.US,"%.1f MB",n/1e6);
    }
    private static String when(long t){return t<=0?"Unknown":new SimpleDateFormat("d MMM yyyy, HH:mm",Locale.US).format(new Date(t*1000L));}
    private JSONObject bucket(JSONObject d){JSONObject b=d.optJSONObject(mode);return b==null?null:b.optJSONObject(periods[period]);}
    private long total(JSONObject d){JSONObject b=bucket(d);return b==null?-1:b.optLong("up")+b.optLong("down");}
    private String routes(String s){return s.replace("WAN1","Primary").replace("WAN2","Secondary").replace("_ONLY"," only");}
    private String flags(JSONObject d){
        JSONArray a=d.optJSONArray("flags");ArrayList<String> list=new ArrayList<>();
        if(a!=null)for(int i=0;i<a.length();i++)list.add(a.optString(i));
        return android.text.TextUtils.join(" · ",list);
    }

    private void saveReports(){
        if(!role.equals("owner")||closed)return;
        try{
            JSONObject home=new JSONObject(getSharedPreferences("panel",MODE_PRIVATE).getString("homeReport","{}"));
            JSONObject report=home.getJSONObject("report"),lines=report.getJSONObject("lines");
            SimpleDateFormat date=new SimpleDateFormat("yyyy-MM-dd HH:mm",Locale.US);
            date.setTimeZone(TimeZone.getTimeZone("Asia/Kolkata"));
            long at=report.getLong("at")*1000L;
            File dir=getExternalFilesDir(Environment.DIRECTORY_DOCUMENTS);
            if(dir==null)throw new IOException();
            for(int i=0;i<2;i++){
                String key="WAN"+(i+1),label=i==0?"Primary":"Secondary";
                JSONObject w=lines.getJSONObject(key);
                int n=w.getInt("observed"),offline=w.getInt("offline");
                StringBuilder out=new StringBuilder(label+" Internet observations\n");
                out.append("30 days ending ").append(date.format(new Date(at))).append(" IST\n");
                out.append("Monitored minutes, excluding missing data    ").append(n).append("\n");
                out.append("Minutes marked offline    ").append(offline).append("\n");
                out.append("Offline periods    ").append(w.getInt("outages")).append("\n");
                out.append("Longest observed offline period in minutes    ").append(w.getInt("longest")).append("\n");
                out.append("\nRecent periods marked offline (IST)\n");
                JSONArray outages=w.getJSONArray("incidents");
                for(int z=0;z<outages.length();z++){
                    JSONObject incident=outages.getJSONObject(z);
                    out.append(date.format(new Date(incident.getLong("at")*1000L))).append("    ")
                       .append(incident.getInt("minutes")).append(" minutes observed\n");
                }
                out.append("\nRecent web check observations (IST)\n");
                JSONArray events=home.getJSONArray("events");
                for(int z=0;z<events.length();z++){
                    JSONObject item=events.getJSONObject(z);
                    if(!key.equals(item.optString("wan")))continue;
                    out.append(date.format(new Date(item.getLong("at")*1000L))).append("    ")
                       .append(item.getInt("passes")).append("/").append(item.getInt("total")).append(" web checks succeeded");
                    if(!item.isNull("loss"))out.append("    Missed replies ").append(item.optDouble("loss")).append("%");
                    if(!item.isNull("rtt"))out.append("    Response ").append(item.optDouble("rtt")).append(" ms");
                    out.append("\n");
                }
                out.append("\nThese are local observations. Equipment or power failures can also cause these readings.\n");
                File dest=new File(dir,label+"-"+at+".txt");
                try(FileOutputStream stream=new FileOutputStream(dest)){stream.write(out.toString().getBytes("UTF-8"));}
            }
            info("Reports saved","Primary and Secondary through "+date.format(new Date(at))+" IST\n\n"+dir.getAbsolutePath());
        }catch(Exception e){info("Reports unavailable","Refresh Home and check tablet storage before trying again.");}
    }
    private void render(){
        tabs();
        if(page==4){
            LinearLayout home=list();
            int listed=0,review=0;long high=-1;String top="No sample";
            for(JSONObject d:devices){
                if(d.optBoolean("listed"))listed++;
                if(!flags(d).isEmpty())review++;
                JSONObject sample=d.optJSONObject(panel.optBoolean("capture")?"verified":"partial");
                if(sample==null||!sample.has("day"))continue;
                JSONObject day=sample.optJSONObject("day");long n=day.optLong("down")+day.optLong("up");
                if(n>high){high=n;top=d.optString("title")+"   ·   "+units(n);}
            }
            label(home,"Your home network",32,INK,0);
            LinearLayout health=line(home);
            label(health,panel.optBoolean("fresh")?"Router responding":"Waiting for a current router list",23,TEAL,1);
            label(health,listed+" listed   ·   "+devices.size()+" saved   ·   "+review+" to review",17,INK,0);
            LinearLayout leader=line(home);label(leader,"Most traffic recorded today",17,MUTE,1);label(leader,top,22,INK,0);
            label(home,panel.optBoolean("capture")?"Observed inspection intervals only":"Device totals are partial. Some traffic cannot be matched.",15,GOLD,0);
            LinearLayout controls=line(home);label(controls,"Connection controls",17,INK,1);
            for(int i=0;i<panel.optJSONArray("actions").length();i++){
                JSONObject action=panel.optJSONArray("actions").optJSONObject(i);
                if(action.optString("id").equals("prefer_wan1")||action.optString("id").equals("pause"))
                    label(controls,(action.optString("id").equals("pause")?"Pause":"WAN preference")+(action.optBoolean("enabled")?" available":" locked"),15,action.optBoolean("enabled")?TEAL:GOLD,0);
            }
            LinearLayout tools=add(home,row(),-1,-2,0);
            button(tools,"Review devices",false,()->navigate(3));
            button(tools,"Display settings",false,this::settings);
            button(tools,"Save ISP reports",false,()->confirm("Save two local reports?",
                "Creates one file per line from the last dashboard update. Includes dated checks and recent offline periods. No accounts, addresses or device names. Nothing is sent.",
                "Save files",this::saveReports));
            return;
        }
        if(page==1){groups();return;}
        LinearLayout filters=add(body,row(),-1,-2,0);
        String[] ranges={"Today","This month","This year"};
        if(page==0){
            for(int i=0;i<3;i++){int id=i;button(filters,ranges[i],i==period,()->{period=id;offset=0;render();});}
            label(filters,"",12,MUTE,1);
            button(filters,"Filters",false,()->{
                boolean[] opts={all,mode.equals("verified")};
                show(new AlertDialog.Builder(this).setTitle("Usage filters")
                    .setMultiChoiceItems(new String[]{"Include all saved devices","Only count DPI intervals"},opts,(d,i,b)->opts[i]=b)
                    .setPositiveButton("Apply",(d,w)->{all=opts[0];mode=opts[1]?"verified":"partial";offset=0;render();})
                    .setNegativeButton("Cancel",null));
            });
        }
        button(filters,query.isEmpty()?"Find device":"Clear search",false,()->{
            if(!query.isEmpty()){query="";offset=0;render();return;}
            EditText field=new EditText(this);field.setHint("Name, address or group");
            show(new AlertDialog.Builder(this).setTitle("Find across all records").setView(field).setNegativeButton("Cancel",null)
                .setPositiveButton("Find",(d,w)->{query=field.getText().toString().trim().toLowerCase(Locale.ROOT);all=true;offset=0;render();}));
        });
        ArrayList<JSONObject> shown=new ArrayList<>();long measured=0;int reporting=0,listed=0;
        for(JSONObject d:devices){
            if(total(d)>=0){measured+=total(d);reporting++;}
            if(d.optBoolean("listed"))listed++;
            String text=d.optString("title")+" "+d.optString("ip")+" "+d.optString("mac")+" "+d.optString("group");
            if(!text.toLowerCase(Locale.ROOT).contains(query))continue;
            if(page==3&&flags(d).isEmpty())continue;
            if(!all&&!d.optBoolean("listed")&&(page==3?flags(d).isEmpty():total(d)<0))continue;
            shown.add(d);
        }
        Collections.sort(shown,(a,b)->{
            if(page==3){
                int review=Integer.compare(b.optString("review").equals("watch")?1:0,a.optString("review").equals("watch")?1:0);
                if(review!=0)return review;
                return Long.compare(b.optLong("first_seen"),a.optLong("first_seen"));
            }
            return Long.compare(total(b),total(a));
        });
        long wan=panel.optJSONObject("wan").optLong(periods[period]);
        LinearLayout summary=line(body);
        label(summary,page==3?shown.size()+" to review":all?"All saved devices  ·  "+shown.size():listed+" listed  /  "+devices.size()+" saved",23,INK,1);
        label(summary,page==3?"New addresses can be private Wi-Fi identities. Verify before acting.":
            (reporting==0?"No samples":units(measured)+" across "+reporting+" devices")+"   ·   Internet links "+(wan>0?units(wan):"—"),15,TEAL,0);
        label(body,!panel.optBoolean("fresh")?"Router list delayed. Check again before acting.":page==3?
            "Review signals include new devices, unusual uploads and changed routes. They cannot diagnose malware.":
            mode.equals("partial")?"Partial counts miss traffic. Rankings include past users with recorded data. Tap a row for details.":
            "Only intervals with inspection and logging enabled. Missing observations are shown as a dash.",14,GOLD,0);
        LinearLayout content=list();
        if(offset>=shown.size())offset=0;
        if(shown.isEmpty())label(content,"No matching records. Try All records or clear the search.",18,MUTE,0);
        for(int i=offset;i<Math.min(offset+15,shown.size());i++){
            JSONObject d=shown.get(i);LinearLayout r=line(content);JSONObject b=bucket(d);
            label(r,""+(i+1),15,MUTE,0);
            LinearLayout left=add(r,column(),0,-2,1);
            label(left,d.optString("title"),17,INK,0);
            label(left,d.optString("ip","")+"   ·   "+d.optString("mac")+"   ·   "+d.optString("review"),13,MUTE,0);
            if(page==3)label(r,flags(d),14,GOLD,1);
            else {
                label(r,d.optString("pause","").isEmpty()?d.optString("group","")+"\n"+(d.optBoolean("listed")?"Listed":"Past record"):"Pause: "+d.optString("pause"),14,MUTE,.45f);
                label(r,b==null?"No sample":"↓ "+units(b.optLong("down"))+"   ↑ "+units(b.optLong("up")),14,MUTE,.75f);
                label(r,b==null?"—":units(total(d)),22,TEAL,.4f);
            }
            button(r,"Open",false,()->detail(d));r.setOnClickListener(v->{if(!busy)detail(d);});
        }
        LinearLayout nav=add(body,row(),-1,-2,0);
        if(offset>0)button(nav,"Previous",false,()->{offset-=15;render();});
        label(nav,shown.isEmpty()?"0 results":(offset+1)+" – "+Math.min(offset+15,shown.size())+" of "+shown.size()+"   ·   "+panel.optString("date"),14,MUTE,1);
        if(offset+15<shown.size())button(nav,"Next",false,()->{offset+=15;render();});
    }
    private void detail(JSONObject item){
        String mac=item.optString("mac");JSONObject b=bucket(item);
        String observed=b==null?"No observation for this period":units(total(item))+" recorded over "+String.format(Locale.US,"%.1f",b.optDouble("seconds")/3600)+" hours\n"+b.optString("first")+" to "+b.optString("last");
        String actual=item.optBoolean("np_rule_stale",true)?"Unconfirmed":routes(item.optString("np_rule_route","Unknown"));
        String message=item.optString("ip","")+"    "+mac+"\nFirst seen "+when(item.optLong("first_seen"))+"   ·   Last listed "+when(item.optLong("last_seen"))+
            "\n"+observed+"\nRouter rule "+actual+(item.optLong("route_expires_at")>0?" until "+when(item.optLong("route_expires_at")):"")+
            (item.has("pause")?"\nPause "+item.optString("pause")+"   "+when(item.optLong("pause_until")):"")+
            "\n"+flags(item);
        String[] choices={"Live traffic","Connection, pause & priority","Ownership","Rename"};
        LinearLayout layout=column();layout.setPadding(dp(16),0,dp(16),0);
        TextView note=label(layout,message,15,MUTE,0);note.setPadding(dp(6),0,dp(6),dp(10));
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle(item.optString("title")).setView(layout).setNegativeButton("Close",null).create();
        dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        dialogs.add(dialog);dialog.setOnDismissListener(x->dialogs.remove(dialog));
        LinearLayout usage=add(layout,row(),-1,-2,0),identity=add(layout,row(),-1,-2,0);
        for(int i=0;i<choices.length;i++){int index=i;button(i<2?usage:identity,choices[i],false,()->{
            dialog.dismiss();
            if(index==0)traffic("mac="+mac);
            if(index==1)actions(item,false);
            if(index==2){
                String[] values={"ours","guest","watch","unknown"};
                show(new AlertDialog.Builder(this).setTitle("Ownership · "+item.optString("title"))
                    .setItems(new String[]{"Ours","Guest","Keep under review","Reset to unknown"},(d,w)->
                        api("review",json("mac",mac,"status",values[w]),r->refresh())));
            }
            if(index==3){
                EditText field=new EditText(this);field.setText(item.optString("label",""));
                show(new AlertDialog.Builder(this).setTitle("Name this device").setView(field).setNegativeButton("Cancel",null)
                    .setPositiveButton("Save",(d,w)->api("devices/label",json("mac",mac,"label",field.getText().toString()),r->refresh())));
            }
        });}
        dialog.show();
    }
    private void traffic(String id){
        api("devices/traffic?"+id,null,d->{
            JSONArray samples=d.getJSONArray("devices");StringBuilder msg=new StringBuilder();
            for(int i=0;i<samples.length();i++){
                JSONObject s=samples.getJSONObject(i),item=byId.get(s.optString("mac"));
                msg.append(item==null?s.optString("mac"):item.optString("title")).append("\n");
                msg.append(s.optBoolean("available")&&!s.optBoolean("stale")?"↓ "+s.optString("rx_mbps")+"   ↑ "+s.optString("tx_mbps")+" Mbps":s.optString("reason","Unavailable")).append("\n");
            }
            info("Router sample · may miss traffic",msg.length()>0?msg.toString():d.optString("reason","No sample"));
        });
    }
    private void groups(){
        LinearLayout top=line(body);label(top,"Device groups",24,INK,1);
        button(top,"Create group",true,()->edit(null));
        label(body,"A device can belong to one group. Changing membership turns off automatic routing for that group.",14,MUTE,0);
        LinearLayout list=list();JSONArray groups=panel.optJSONArray("groups");
        for(int i=0;i<groups.length();i++){
            JSONObject g=groups.optJSONObject(i);LinearLayout r=line(list);
            label(r,g.optString("name")+"   ·   "+g.optJSONArray("members").length()+" devices",19,INK,1);
            button(r,"Edit members",false,()->edit(g));
            button(r,"Traffic",false,()->traffic("group_id="+g.optInt("id")));
            button(r,"Connection & priority",false,()->actions(g,true));
            button(r,"Ungroup",false,()->confirm("Remove "+g.optString("name")+"?","This removes the group. Individual router rules remain.","Ungroup",()->
                api("device-groups/delete",json("id",g.optInt("id"),"expected",g),d->refresh())));
        }
    }
    private void edit(JSONObject g){
        String name=g==null?"":g.optString("name");
        EditText field=new EditText(this);field.setText(name);field.setHint("Group name");
        show(new AlertDialog.Builder(this).setTitle("Name the group").setView(field).setNegativeButton("Cancel",null)
            .setPositiveButton("Choose members",(x,y)->{
                ArrayList<JSONObject> choices=new ArrayList<>();
                for(JSONObject d:devices)if(d.optString("group","").isEmpty()||d.optString("group").equals(name))choices.add(d);
                Collections.sort(choices,(a,b)->Boolean.compare(b.optBoolean("listed"),a.optBoolean("listed")));
                String[] labels=new String[choices.size()];boolean[] checked=new boolean[choices.size()];
                for(int i=0;i<choices.size();i++){JSONObject d=choices.get(i);
                    labels[i]=d.optString("title")+"   ·   "+d.optString("mac")+(d.optBoolean("listed")?"":"   ·   Past record");
                    checked[i]=g!=null&&name.equals(d.optString("group"));
                }
                show(new AlertDialog.Builder(this).setTitle("Select members · other groups excluded")
                    .setMultiChoiceItems(labels,checked,(dlg,i,on)->checked[i]=on).setNegativeButton("Cancel",null)
                    .setPositiveButton("Review",(dlg,w)->{
                        JSONArray selected=new JSONArray();StringBuilder summary=new StringBuilder();
                        for(int i=0;i<checked.length;i++)if(checked[i]){
                            selected.put(choices.get(i).optString("mac"));summary.append(labels[i]).append("\n");
                        }
                        JSONObject body=json("name",field.getText().toString(),"members",selected,"expected",g,"id",g==null?null:g.optInt("id"));
                        confirm("Save "+field.getText()+" with "+selected.length()+" members?",summary+"\nMembership changes turn off automatic group routing.","Save group",
                            ()->api("device-groups/save",body,d->refresh()));
                    }));
            }));
    }

    private void actions(JSONObject target,boolean group){
        JSONArray catalog=panel.optJSONArray("actions");String[] labels=new String[catalog.length()+1];
        for(int i=0;i<catalog.length();i++){
            JSONObject entry=catalog.optJSONObject(i);
            labels[i]=entry.optString("label").replace("WAN 1","Primary").replace("WAN 2","Secondary")+(entry.optBoolean("enabled")?"":"   ·   Locked");
        }
        labels[catalog.length()]="Traffic priority   ·   Unavailable";
        show(new AlertDialog.Builder(this).setTitle(group?target.optString("name"):target.optString("title"))
            .setItems(labels,(dlg,i)->{
                if(i==catalog.length()){info("Traffic priority","The router's priority rules have not been validated. Choosing a connection does not reserve bandwidth.");return;}
                JSONObject a=catalog.optJSONObject(i);String id=a.optString("id");
                if(!a.optBoolean("enabled")){info("Control locked",a.optString("reason")+
                    (id.equals("pause")||id.equals("resume")?"\nIPv4 blocking and recovery need a verified trial on this firmware.":""));return;}
                if(id.equals("resume")||id.equals("auto")){preview(target,group,id,0);return;}
                boolean pause=id.equals("pause");
                int[] durations=pause?new int[]{900,3600,21600,0}:new int[]{3600,21600,86400,604800,0};
                String[] times=pause?new String[]{"15 minutes","1 hour","6 hours","Until resumed"}:
                    new String[]{"1 hour","6 hours","24 hours","7 days","Until changed"};
                show(new AlertDialog.Builder(this).setTitle(labels[i]+" · duration").setItems(times,(d,w)->preview(target,group,id,durations[w])));
            }));
    }
    private void preview(JSONObject target,boolean group,String id,int seconds){
        JSONObject body=json("action",id,"duration_seconds",seconds,"macs",group?null:new JSONArray().put(target.optString("mac")),
            "group_id",group?target.optInt("id"):null);
        api("actions/preview",body,d->{
            JSONArray members=d.getJSONArray("members");StringBuilder msg=new StringBuilder(routes(d.getString("effect")));
            msg.append("\n\n").append(d.optInt("reservation_count")).append(" new address reservations. Reservations may remain after expiry.\n");
            for(int i=0;i<members.length();i++){
                JSONObject item=members.getJSONObject(i);
                msg.append("\n").append(item.optString("name")).append("  ").append(item.optString("ip")).append("\n")
                   .append(item.optString("mac")).append("  ·  ").append(routes(item.optString("current"))).append(item.optBoolean("reservation_needed")?"  + reservation":"");
            }
            confirm("Review "+members.length()+" devices",msg.toString(),"Confirm router change",()->
                api("actions/apply",json("token",d.optString("token"),"confirmed",true),r->{
                    refresh();info("Router response",r.optBoolean("applied")?"Rule change verified. Existing connections may take time to move.":"Check the saved rule before proceeding.");
                }));
        });
    }
    private String explanation(String state){
        switch(state){
            case "no_route":return "PC could not reach this connection";
            case "budget":return "Daily data limit reached";
            case "no_ethernet":return "Check the PC cable";
            case "measuring":return "Testing now";
            case "done":return "Test completed";
            case "unverified":return "Connection could not be verified";
            case "busy":return "Waiting for a quieter connection";
            case "failed":return "Test failed";
            default:return state.replace('_',' ');
        }
    }
    private String speeds(JSONObject t){
        if(t.has("at"))return String.format(Locale.US,"%.1f / %.1f Mbps",t.optDouble("down"),t.optDouble("up"));
        if(t.isNull("down_mbps")||t.isNull("up_mbps"))return "Incomplete result";
        return String.format(Locale.US,"%.1f / %.1f Mbps",t.optDouble("down_mbps"),t.optDouble("up_mbps"));
    }
    private void directPair(){
        api("wifi/preview",json("review",true),plan->{
            String message="Test the Vivo directly on both lines? This uses about 72 MB and takes a few minutes.\n\n"+
                plan.getString("ip")+"   ·   "+plan.getString("mac")+"\n"+
                (plan.optBoolean("reserve")?"The router will keep this address reserved for the Vivo. ":"")+
                "Only the Vivo will temporarily prefer the other line. The Pi will restore automatic routing and verify it. The disabled rule and address group stay for reuse.";
            confirm("Review Vivo routing",message,"Test both lines",()->api("wifi/both",
                json("token",plan.optString("token"),"confirmed",true),r->refresh()));
        });
    }
    private LinearLayout cell(LinearLayout r,float weight){
        return add(r,column(),0,-2,weight);
    }
    private void compare(LinearLayout parent,JSONObject d,String title,String sub,String kind)throws Exception{
        LinearLayout r=line(parent),key=cell(r,.86f);
        label(key,title,20,INK,0);label(key,sub,13,MUTE,0);
        JSONObject phone=d.optJSONObject("phone"),verified=phone==null?null:phone.optJSONObject("paths");
        for(String name:new String[]{"WAN1","WAN2"}){
            LinearLayout col=cell(r,1);
            JSONObject path=null;
            JSONArray paths=d.getJSONArray("paths");
            for(int i=0;i<paths.length();i++)if(name.equals(paths.getJSONObject(i).optString("name")))path=paths.getJSONObject(i);
            if(kind.equals("health")){
                label(col,routes(name),24,INK,0);
                String reason=path==null?"Waiting for status":path.optString("reason");
                label(col,reason,14,"Internet reachable".equals(reason)?TEAL:GOLD,0);continue;
            }
            JSONArray history=new JSONArray();
            if(kind.equals("phone")&&verified!=null)history=verified.optJSONArray(name);
            if(kind.equals("pi")&&path!=null)history=path.optJSONArray("pi_history");
            if(kind.equals("pc")){
                JSONArray samples=d.getJSONArray("tests");
                for(int i=0;i<samples.length();i++){
                    JSONObject test=samples.getJSONObject(i);
                    if(name.equals(test.optString("wan")))history.put(test);
                }
            }
            if(history==null||history.length()==0){
                label(col,"—",22,MUTE,0);
                label(col,"No verified result",14,MUTE,0);
            }else{
                JSONObject latest=history.getJSONObject(history.length()-1);
                long at=latest.optLong("at",latest.optLong("ts"));
                boolean historical=d.optLong("now")-at>86400;
                label(col,speeds(latest),23,historical?GOLD:TEAL,0);
                label(col,when(at)+(historical?"   ·   Historical":""),13,MUTE,0);
                final JSONArray saved=history;
                col.setOnClickListener(v->{
                    StringBuilder details=new StringBuilder("Download / upload\n");
                    for(int j=saved.length()-1;j>=Math.max(0,saved.length()-30);j--){
                        JSONObject t=saved.optJSONObject(j);
                        details.append("\n").append(when(t.optLong("at",t.optLong("ts")))).append("    ").append(speeds(t)).append("\n");
                    }
                    info(title+"   ·   "+routes(name),details.toString());
                });
            }
            if(kind.equals("pi")&&path!=null&&path.optLong("pi_failed_at")>0)
                label(col,"Latest attempt failed",13,GOLD,0);
            JSONObject agent=d.optJSONObject("agent"),outcomes=agent.optJSONObject("outcomes");
            if(kind.equals("pc")&&agent.optBoolean("connected")&&outcomes!=null&&"no_route".equals(outcomes.optString(name)))
                label(col,"PC could not verify this line",13,GOLD,0);
        }
    }
    private void speed(JSONObject d)throws Exception{
        tabs();
        JSONObject agent=d.getJSONObject("agent");boolean online=agent.optBoolean("connected");
        JSONObject phone=d.optJSONObject("phone"),pair=phone==null?null:phone.optJSONObject("pair");
        boolean running=phone!=null&&phone.optBoolean("running");
        boolean occupied=running||d.optBoolean("pi_running")||agent.optBoolean("queued")||(online&&"measuring".equals(agent.optString("state")));
        LinearLayout top=line(body);
        label(top,!online?"Wired PC offline":agent.optBoolean("queued")?"Test queued":"Wired PC · "+explanation(agent.optString("state")),21,online?TEAL:GOLD,1);
        if(!occupied&&role.equals("owner")&&pair!=null&&!pair.optBoolean("recovery"))
            button(top,"Test Vivo on both",true,this::directPair);
        if(!occupied&&phone!=null)button(top,"Test Vivo Wi-Fi",false,()->confirm("Check Wi-Fi on the current line?","Uses about 36 MB. The Pi verifies which line the phone used. Allow a minute between runs, up to 24 per day.","Run Wi-Fi test",
            ()->api("wifi",json(),r->{refresh();info("Vivo Wi-Fi",speeds(r)+"   ·   "+routes(r.optString("wan")));})));
        if(!occupied&&!role.equals("guest")&&online&&agent.optBoolean("ethernet_ok"))
            button(top,"Test wired speed",true,()->confirm("Test both connections?","The PC tries each reachable path. This can use up to 1.28 GB of test data and briefly slow the network.","Start test",
                ()->api("wired",json(),r->{refresh();info("Speed test",r.optString("message"));})));
        if(!occupied)button(top,"Run Pi check",false,()->confirm("Run a Pi speed check?","The Pi tests reachable connections with real traffic. Its Ethernet port limits the measured speed.","Run check",
            ()->api("speedtest",json(),r->{refresh();info("Pi check",r.optBoolean("started")?"Started. Results refresh here.":r.optString("reason"));})));
        if(occupied)label(top,running?"Vivo test in progress":"Testing…",16,GOLD,0);
        LinearLayout content=list();
        if(!role.equals("guest")&&phone!=null){
            boolean quiet=phone.optLong("quietUntil")>System.currentTimeMillis()/1000;
            LinearLayout calls=line(content);
            label(calls,quiet?"Call mode   ·   Scheduled Pi and Vivo tests paused":"Call mode skips scheduled Pi and Vivo tests. Monitoring continues.",15,quiet?GOLD:MUTE,1);
            button(calls,quiet?"End call mode":"Start 45 min",false,()->api(quiet?"resume":"call",json(),r->refresh()));
        }
        compare(content,d,"Connection","Internet checks from the Pi","health");
        compare(content,d,"Vivo Wi-Fi","Direct from the phone","phone");
        compare(content,d,"Wired PC",online?"Gigabit Ethernet runner":"Showing saved results","pc");
        compare(content,d,"Pi check","Limited by Pi hardware","pi");
        if(phone!=null){
            JSONObject last=phone.optJSONObject("sample");
            if(last!=null&&last.optString("wan").equals("unverified"))
                label(content,"Unassigned Vivo Wi-Fi   ·   "+speeds(last)+"   ·   "+when(last.optLong("at")),15,GOLD,0);
            if(pair!=null){
                JSONObject prev=pair.optJSONObject("previous");
                String state=pair.optString("stage");
                if(pair.optBoolean("recovery"))state="Recovery pending · check Vivo routing";
                else if(state.isEmpty()&&prev!=null&&prev.has("at"))state=prev.optString("message")+"   ·   "+when(prev.optLong("at"));
                if(!state.isEmpty())label(content,state,15,!pair.optBoolean("recovery")&&!running&&prev!=null&&prev.optBoolean("ok")?TEAL:GOLD,0);
            }
        }
        label(content,"Download / upload in Mbps   ·   Tap a result for history   ·   Pi and Vivo work with the PC off",14,MUTE,0);
        if(!role.equals("owner"))label(content,"Shared Pi checks use about 70 MB. One per hour, up to three in 24 hours.",13,MUTE,0);
    }
}
