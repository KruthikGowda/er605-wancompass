package org.wancompass.homepanel;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.view.View;

/** Lightweight day and night illustration. The dots show network checks, not room sensors. */
final class HouseView extends View {
    private final Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path=new Path();
    private boolean day,rain;
    private int first,second;
    HouseView(Context c){super(c);}
    void set(boolean sun,boolean wet,int a,int b){
        day=sun;rain=wet;first=a;second=b;invalidate();
    }
    private void box(Canvas c,float x,float y,float w,float h,int col){
        p.setColor(col);c.drawRect(x,y,x+w,y+h,p);
    }
    private void dot(Canvas c,float x,float y,float r,int col){
        p.setColor(col);c.drawCircle(x,y,r,p);
    }
    private void shape(Canvas c,int col,float... v){
        p.setColor(col);path.reset();path.moveTo(v[0],v[1]);
        for(int i=2;i<v.length;i+=2)path.lineTo(v[i],v[i+1]);
        path.close();c.drawPath(path,p);
    }
    private void tree(Canvas c,int x,int y,int h){
        p.setColor(0xff244e58);c.drawOval(x-17,y-h,x+17,y-9,p);
        box(c,x-1,y-h*.67f,2,h*.67f,0xff86a7a4);
    }
    @Override protected void onDraw(Canvas c){
        float scale=Math.min(getWidth()/490f,getHeight()/240f);
        c.save();c.translate((getWidth()-490*scale)/2,getHeight()-240*scale);c.scale(scale,scale);
        int light=day?0xffacdbe3:0xffffc987;
        if(!day)for(int i=0;i<47;i++)dot(c,8+(i*101)%460,8+(i*i*53)%130,i%5==0?1.4f:.7f,0xffadcee1);
        dot(c,355,62,58,0x1027c8ef);dot(c,355,62,46,0x1b90e5ed);
        dot(c,355,62,32,day?0xffffbd6a:0xffffdfae);
        if(day){dot(c,105,51,21,0x5086c5d8);dot(c,132,45,28,0x5086c5d8);}
        shape(c,0xff214153,0,158,80,112,160,142,284,127,387,148,490,113,490,211,0,211);
        for(int i=0;i<25;i++){
            int y=125+(i*37)%42;
            box(c,i*20,y,18,60,0xff152f3d);box(c,i*20+4,y+6,4,3,light);
        }
        shape(c,0xff0b1b26,0,199,490,172,490,240,0,240);
        tree(c,57,196,89);tree(c,91,192,116);tree(c,398,186,113);tree(c,431,191,86);
        shape(c,0xff294c59,114,205,114,118,205,61,295,118,295,205);
        shape(c,0xffa6ced2,101,120,205,54,306,120,295,120,205,62,112,120);
        box(c,126,126,132,71,0xff0e2431);box(c,131,132,123,60,light);
        for(int i=0;i<3;i++)box(c,158+33*i,131,4,64,0xff143042);
        box(c,129,149,125,3,0xff143042);
        box(c,252,106,119,99,0xff1b3a4b);box(c,242,102,138,6,0xff89b2bb);
        box(c,267,121,86,32,light);box(c,294,121,3,32,0xff123244);box(c,323,121,3,32,0xff123244);
        box(c,289,164,45,42,0xff0b202c);dot(c,325,184,2,light);
        box(c,100,204,281,5,0xff4f737f);
        shape(c,0xff183644,290,210,336,210,376,240,251,240);
        for(int i=0;i<2;i++){int col=i==0?first:second;dot(c,180+24*i,109,8,0xff102633);dot(c,180+24*i,109,5,col);}
        if(rain){p.setColor(0x789ed5f5);for(int i=0;i<110;i++){int x=i*71%490,y=i*i*17%230;c.drawLine(x,y,x-4,y+10,p);}}
        c.restore();
    }
}
