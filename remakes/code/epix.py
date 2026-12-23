"""EPIX real-photo style (8 Dec 2026 rule). usage: epix.py cardir [--pages 1,2]   needs cardir/car.json, hd/, mask*.png"""
import sys, json, os, re, numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
from concurrent.futures import ProcessPoolExecutor
L=os.path.dirname(os.path.abspath(__file__)); D=sys.argv[1]; C=json.load(open(f'{D}/car.json'))
PW,PH=2160,2880; GOLD=(214,178,102); WHITE=(245,245,245); GREY=(178,178,178)
PL=np.array(Image.open(f'{L}/plate_long.png').convert('RGBA'))
AR='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
F=lambda sz,w=700: ImageFont.truetype(f'{L}/M{w}.ttf',int(sz))
cv2.setNumThreads(1)
def blur(a,s):                       # wide blurs at quarter size
    if s>=8:
        h,w=a.shape[:2]; q=cv2.resize(a,(max(w//4,1),max(h//4,1)),interpolation=cv2.INTER_AREA)
        return cv2.resize(cv2.GaussianBlur(q,(0,0),s/4),(w,h),interpolation=cv2.INTER_CUBIC)
    return cv2.GaussianBlur(a,(0,0),s)
def plate(a,quad,bend,shade=.16,n=48,grow=.02):
    q=np.float32(quad); c=q.mean(0); q=c+(q-c)*(1+grow); w=(np.linalg.norm(q[1]-q[0])+np.linalg.norm(q[2]-q[3]))/2
    f=PL
    if PL.shape[1]>2.5*w: f=np.array(Image.fromarray(PL).resize((int(2.5*w),int(2.5*w*PL.shape[0]/PL.shape[1])),Image.LANCZOS))
    f=f.astype(np.float32); Hh,Ww=f.shape[:2]; f[...,:3]*=f[...,3:]/255
    M=cv2.getPerspectiveTransform(np.float32([[0,0],[1,0],[1,1],[0,1]]),q); T=lambda u,v:cv2.perspectiveTransform(np.float32([[[u,v]]]),M)[0,0]
    def P(u,v): return T(u,v)+np.float32([0,bend*np.linalg.norm(T(u,1)-T(u,0))*4*u*(1-u)])
    x0,y0=np.maximum(np.floor(q.min(0)-60).astype(int),0); x1=min(int(q[:,0].max()+60),a.shape[1]); y1=min(int(q[:,1].max()+60),a.shape[0])
    acc=np.zeros((y1-y0,x1-x0,4),np.float32)
    for i in range(n):
        ua,ub=i/n,(i+1)/n; sa,sb=round(ua*Ww),round(ub*Ww); o=np.float32([x0,y0])
        S=cv2.getPerspectiveTransform(np.float32([[sa,0],[sb,0],[sb,Hh],[sa,Hh]]),np.float32([P(ua,0),P(ub,0),P(ub,1),P(ua,1)])-o)
        m=np.zeros((Hh,Ww,1),np.float32); m[:,max(sa-1,0):min(sb+1,Ww)]=1
        wp=cv2.warpPerspective(f*m,S,(x1-x0,y1-y0)); wp[...,:3]*=1-shade*abs(ua+ub-1)**1.6
        acc=acc*(1-wp[...,3:]/255)+wp
    acc=cv2.GaussianBlur(np.clip(acc,0,255),(0,0),.5); al=acc[...,3:]/255; r=a[y0:y1,x0:x1].astype(np.float32)
    sh=cv2.GaussianBlur((al[...,0]>.5).astype(np.float32),(0,0),max(2,w*.012))[...,None]*.5
    r=(r*(1-sh)+10*sh)*(1-al)+acc[...,:3]; a[y0:y1,x0:x1]=np.clip(r,0,255).astype(np.uint8)
def load(k):
    a=np.array(Image.open(f'{D}/hd/img{k}.png').convert('RGB')); c=C['photos'].get(str(k),{}); W0=C.get('srcw',{}).get(str(k)) or Image.open(f'{D}/src/img{k}.jpg').size[0]
    S=a.shape[1]/W0
    for poly in c.get('inpaint',[]):
        m=np.zeros(a.shape[:2],np.uint8); q=(np.float32(poly)*S).astype(np.int32); cv2.fillPoly(m,[q],255)
        x0,y0=np.maximum(q.min(0)-50,0); x1,y1=q.max(0)+50; s=a[y0:y1,x0:x1].copy(); mm=m[y0:y1,x0:x1]
        z=cv2.resize(s,None,fx=.5,fy=.5,interpolation=cv2.INTER_AREA); f=cv2.inpaint(z,cv2.resize(mm,(z.shape[1],z.shape[0]),interpolation=cv2.INTER_NEAREST),7,cv2.INPAINT_TELEA)
        f=cv2.resize(f,(s.shape[1],s.shape[0]),interpolation=cv2.INTER_CUBIC); w=cv2.GaussianBlur(mm,(0,0),2)[...,None]/255.; a[y0:y1,x0:x1]=np.where(mm[...,None]>0,f,s*(1-w)+f*w).astype(np.uint8)
    if c.get('wall'):                 # wall signs that touch the car: fill from the wall only, never from the car
        H,W=a.shape[:2]; f=4; car=cv2.dilate((cv2.resize(np.array(Image.open(f'{D}/mask{k}.png').convert('L')),(W,H),interpolation=cv2.INTER_CUBIC)>60).astype(np.uint8),np.ones((3,3),np.uint8))
        red=cv2.dilate(((a[...,0].astype(np.int16)-a[...,2])>18).astype(np.uint8),np.ones((13,13),np.uint8)); sgn=cv2.dilate(((a[...,0].astype(np.int16)-a[...,2])>22).astype(np.uint8),np.ones((15,15),np.uint8)); car=car*(1-sgn) if c.get('redsign') else car
        for poly in c['wall']:
            m=np.zeros((H,W),np.uint8); q=(np.float32(poly)*S).astype(np.int32); cv2.fillPoly(m,[q],1); x0,y0=np.maximum(q.min(0)-80,0); x1,y1=q.max(0)+80; s=a[y0:y1,x0:x1]; mm=m[y0:y1,x0:x1]; cc=car[y0:y1,x0:x1]
            hole=cv2.dilate(np.maximum(np.maximum(mm,cc),red[y0:y1,x0:x1]*(1 if c.get('redsign') else 0)),np.ones((9,9),np.uint8)); z=cv2.resize(s,None,fx=1/f,fy=1/f,interpolation=cv2.INTER_AREA); hz=(cv2.resize(hole*255,(z.shape[1],z.shape[0]),interpolation=cv2.INTER_AREA)>0).astype(np.uint8)
            r=cv2.GaussianBlur(cv2.inpaint(z,hz,9,cv2.INPAINT_TELEA),(0,0),3); r=cv2.resize(r,(s.shape[1],s.shape[0]),interpolation=cv2.INTER_CUBIC); w=cv2.GaussianBlur((mm*(1-cc)).astype(np.float32),(0,0),1.2)[...,None]; a[y0:y1,x0:x1]=(s*(1-w)+r*w).astype(np.uint8)
    for poly in c.get('blur',[]):
        q=(np.float32(poly)*S).astype(np.int32); x0,y0=np.maximum(q.min(0),0); x1,y1=np.minimum(q.max(0),[a.shape[1],a.shape[0]]); s=a[y0:y1,x0:x1]
        z=cv2.resize(cv2.resize(s,(4,3),interpolation=cv2.INTER_AREA),(x1-x0,y1-y0),interpolation=cv2.INTER_LINEAR)
        mm=np.zeros(a.shape[:2],np.uint8)[y0:y1,x0:x1]; mm=np.ascontiguousarray(mm); cv2.fillPoly(mm,[q-[x0,y0]],255); w=cv2.GaussianBlur(mm,(0,0),1.5)[...,None]/255.; a[y0:y1,x0:x1]=(s*(1-w)+z*w).astype(np.uint8)
    for poly in c.get('dark',[]): cv2.fillPoly(a,[(np.float32(poly)*S).astype(np.int32)],(9,9,10),cv2.LINE_AA)
    for p in c.get('plates',[]): plate(a,np.float32(p['q'])*S,p.get('bend',.10))
    return a,S,c
def crop(a,S,c):
    if 'crop' in c: x0,y0,x1,y1=[int(round(v*S)) for v in c['crop']]; return a[y0:y1,x0:x1]
    return a
def ext(k):
    a,S,c=load(k); H,W=a.shape[:2]; u=W/2300
    m=np.array(Image.open(f'{D}/mask{k}.png').convert('L')); b=(m>127).astype(np.uint8); n,lab,st,_=cv2.connectedComponentsWithStats(b)
    keep=cv2.dilate((lab==1+np.argmax(st[1:,4])).astype(np.uint8),np.ones((5,5),np.uint8)); m=m*keep
    for x0,y0,x1,y1 in c.get('notcar',[]): m[y0:y1,x0:x1]=0
    m=cv2.GaussianBlur(cv2.resize(m,(W,H),interpolation=cv2.INTER_CUBIC),(0,0),1.5*u)
    dist=cv2.distanceTransform(1-cv2.dilate((m>76).astype(np.uint8),np.ones((9,9),np.uint8)),cv2.DIST_L2,5); w=np.clip(dist/(260*u),0,1)[...,None].astype(np.float32)
    bg=blur(a,2*u).astype(np.float32)*(1-w)+blur(a,7*u).astype(np.float32)*w
    g=bg.mean(-1,keepdims=True); bg=g+(bg-g)*.85
    yy=np.linspace(0,1,H,dtype=np.float32)[:,None]; xx=np.linspace(0,1,W,dtype=np.float32)[None]
    bg*=np.clip(1-.22*(((xx-.5)/.7)**2+((yy-.55)/.8)**2),.75,1)[...,None]
    car=cv2.addWeighted(a,1.25,cv2.GaussianBlur(a,(0,0),2),-.25,0); al=m[...,None]/255.
    return crop(np.clip(bg*(1-al)+car*al,0,255).astype(np.uint8),S,c)
def det(k): a,S,c=load(k); return crop(a,S,c)
def fit(a,w): h=round(a.shape[0]*w/a.shape[1]); return np.array(Image.fromarray(a).resize((w,h),Image.LANCZOS))
def full(p,k,mx):      # 'fit': show the whole crop, narrower, instead of cutting the car
    if C['photos'].get(str(k),{}).get('fit') and p.shape[0]>mx: return fit(p,int(p.shape[1]*mx/p.shape[0]))
    return p
def backdrop(p,k):
    H,W=p.shape[:2]; cw=min(W,int(H*.75)); s=p[:,(W-cw)//2:(W-cw)//2+cw]; s=cv2.GaussianBlur(cv2.resize(s,(PW//8,PH//8),interpolation=cv2.INTER_AREA),(0,0),7)
    b=cv2.resize(s,(PW,PH),interpolation=cv2.INTER_CUBIC).astype(np.float32); y=np.linspace(0,1,PH,dtype=np.float32)[:,None,None]
    return b*k*(.75+.25*np.exp(-((y-.5)/.35)**2))
def band(bg,p,top,fade):
    h,w=p.shape[:2]; al=np.ones((h,w,1),np.float32); r=np.linspace(0,1,fade,dtype=np.float32)[:,None,None]; al[:fade]=r; al[-fade:]=r[::-1]
    if w<PW: rx=np.linspace(0,1,90,dtype=np.float32)[None,:,None]; al[:,:90]*=rx; al[:,-90:]*=rx[:,::-1]
    x=(PW-w)//2; bg[top:top+h,x:x+w]=bg[top:top+h,x:x+w]*(1-al)+p*al; return top+h
def logo(width):
    p=PL.astype(np.float32); h,w=p.shape[:2]; c=p[int(h*.13):int(h*.87),int(w*.25):int(w*.75),:3]; a=np.clip((c.max(-1)-30)/120,0,1)
    im=Image.fromarray(np.dstack([np.clip(c/np.maximum(a[...,None],.001),0,255),a*255]).astype(np.uint8)); im=im.crop(im.getbbox()); return im.resize((width,int(im.height*width/im.width)),Image.LANCZOS)
def sp(d,y,t,f,fill,s,cx=PW/2):
    ws=[d.textlength(c,font=f) for c in t]; x=cx-(sum(ws)+s*(len(t)-1))/2
    for c,w in zip(t,ws): d.text((x,y),c,font=f,fill=fill); x+=w+s
def fsz(d,t,sz,w,s,mx):
    while sum(d.textlength(c,font=F(sz,w)) for c in t)+s*(len(t)-1)>mx: sz-=3
    return F(sz,w)
def ar(d,y,t,sz,fill,x=None):
    f=ImageFont.truetype(AR,sz); w=d.textlength(t,font=f); d.text(((PW-w)/2 if x is None else x,y),t,font=f,fill=fill); return w
CAR,PRICE=C['name'],f"{C['price']:,} AED"
def chrome(bg,i,n):
    im=Image.fromarray(np.clip(bg,0,255).astype(np.uint8)); g=logo(760); d=ImageDraw.Draw(im); im.paste(g,((PW-760)//2,150),g)
    t=f'{i}/{n}'; f=F(54,500); d.text((PW-110-d.textlength(t,font=f),90),t,font=f,fill=WHITE); return im,d
def footer(d):
    t=f'{CAR}   ·   {PRICE}'; sp(d,2560,t,fsz(d,t,52,600,3,2000),WHITE,3); sp(d,2650,'WhatsApp 058 165 6000',F(44,500),GOLD,4)
def page(a):
    i,n,kind,k=a
    if kind=='cover': im=cover(k,n)
    else:
        p=fit(ext(k) if kind=='ext' or C['photos'].get(str(k),{}).get('ext') else det(k),PW)
        p=full(p,k,1400 if kind=='cta' else 2040)
        if kind=='cta' and p.shape[0]>1400: o=int((p.shape[0]-1400)*C['photos'].get(str(k),{}).get('cy',.5)); p=p[o:o+1400]
        if p.shape[0]>1900 and not C['photos'].get(str(k),{}).get('fit'): o=int((p.shape[0]-1900)*C['photos'].get(str(k),{}).get('cy',.5)); p=p[o:o+1900]
        h=p.shape[0]; top=max(480,(PH-h)//2-(40 if h<1800 else -20)) if kind!='cta' else 560
        if kind=='km': top=max(500,top-80)
        bg=backdrop(p,.55 if kind=='ext' else .32); band(bg,p,top,120 if kind=='ext' else 60); im,d=chrome(bg,i,n)
        if kind=='km': sp(d,2390,('ONLY ' if C.get('only',True) else '')+f"{C['km']:,} KM",F(110),GOLD,10); footer(d)
        elif kind=='cta':
            y=2090; sp(d,y,'BOOK IT NOW',F(120),GOLD,12); ar(d,y+160,'احجزها الآن',100,GOLD); sp(d,y+330,'WhatsApp 058 165 6000',F(70,600),WHITE,4); sp(d,y+440,'sales@epixcars.com',F(64,500),WHITE,4)
            t=f'{CAR}  ·  {PRICE}  ·  AJMAN, UAE'; sp(d,y+545,t,fsz(d,t,44,500,4,2000),GREY,4)
        else: footer(d)
    os.makedirs(f'{D}/album',exist_ok=True); im.save(f'{D}/album/p{i:02d}_master.jpg',quality=94,subsampling=0); im.resize((1080,1440),Image.LANCZOS).save(f'{D}/album/p{i:02d}.jpg',quality=95,subsampling=0)
def cover(k,n):
    e=ext(k); H=e.shape[0]; t,b=C.get('cover_cut',[.05,.90]); p=full(fit(e[int(H*t):int(H*b)],PW),k,1270); h=p.shape[0]
    if h>1380: o=int((h-1380)*C.get('cover_cy',.6)); p=p[o:o+1380]
    bg=backdrop(fit(e,PW),.5); end=band(bg,p,1700-p.shape[0] if p.shape[0]<1340 else 330,110)
    v=np.clip((np.arange(PH,dtype=np.float32)-end+110)/150,0,1)[:,None,None]*.45; bg*=1-v
    im,d=chrome(bg,1,n); d.rectangle([40,40,PW-40,PH-40],outline=GOLD,width=4); y=end-30
    sp(d,y,CAR,fsz(d,CAR,118,700,6,1980),WHITE,6); sp(d,y+145,C['sub'],fsz(d,C['sub'],48,500,4,1980),GREY,4)
    f=F(116,800); w=d.textlength(PRICE,font=f); px=(PW-w)/2; py=y+240; d.rounded_rectangle([px-70,py-8,px+w+70,py+154],81,fill=GOLD); d.text((px,py+2),PRICE,font=f,fill=(18,18,18))
    f=F(50,600); ws=[d.textlength(c,font=f)+88 for c in C['chips']]; x=(PW-sum(ws)-34*(len(ws)-1))/2; cy=py+190
    for c,wc in zip(C['chips'],ws): d.rounded_rectangle([x,cy,x+wc,cy+98],49,outline=GOLD,width=4,fill=(14,14,14)); d.text((x+44,cy+20),c,font=f,fill=WHITE); x+=wc+34
    tw,th,g=640,350,40; tx=(PW-3*tw-2*g)//2; ty=cy+130
    for j,q in enumerate(C['thumbs']):
        a=det(q); hh,ww=a.shape[:2]; r=tw/th
        if ww/hh>r: nw=int(hh*r); a=a[:,(ww-nw)//2:(ww-nw)//2+nw]
        else: nh=int(ww/r); o=int((hh-nh)*C['photos'].get(str(q),{}).get('ty',.5)); a=a[o:o+nh]
        im.paste(Image.fromarray(a).resize((tw,th),Image.LANCZOS),(tx+j*(tw+g),ty)); d.rectangle([tx+j*(tw+g),ty,tx+j*(tw+g)+tw,ty+th],outline=GOLD,width=4)
    cy=ty+th+45; f1,f3=F(60),F(60,600); a2='احجزها الآن'; f2=ImageFont.truetype(AR,58); w1,w2,w3=d.textlength('BOOK IT NOW',font=f1),d.textlength(a2,font=f2),d.textlength('WhatsApp 058 165 6000',font=f3); x=(PW-w1-w2-w3-180)/2
    d.text((x,cy),'BOOK IT NOW',font=f1,fill=GOLD); d.text((x+w1+90,cy-4),a2,font=f2,fill=GOLD); d.text((x+w1+w2+180,cy),'WhatsApp 058 165 6000',font=f3,fill=WHITE)
    if cy+80>PH-60: print('COVER OVERFLOW',cy+80)
    return im
if __name__=='__main__':
    O=C['order']; n=len(O); only=set(map(int,sys.argv[3].split(','))) if len(sys.argv)>3 else None
    J=[(i,n,kd,k) for i,(kd,k) in enumerate(O,1) if not only or i in only]
    with ProcessPoolExecutor(4) as ex: list(ex.map(page,J))
    ims=[Image.open(f'{D}/album/p{i:02d}.jpg').resize((432,576)) for i in range(1,n+1) if os.path.exists(f'{D}/album/p{i:02d}.jpg')]
    s=Image.new('RGB',(5*442,(len(ims)+4)//5*586)); [s.paste(m,(j%5*442,j//5*586)) for j,m in enumerate(ims)]; s.save(f'{D}/sheet.jpg',quality=88); print(n,'pages')
