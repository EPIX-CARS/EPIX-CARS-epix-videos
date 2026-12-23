import sys, torch, numpy as np, time
from PIL import Image, ImageOps
from spandrel import ModelLoader
torch.set_num_threads(4)
m=ModelLoader().load_from_file('/tmp/w/models/gen.pth').model.eval()
def sr(img,tile=384,pad=16):
    a=np.asarray(img); H,W=a.shape[:2]; out=np.zeros((H*4,W*4,3),np.uint8)
    for y in range(0,H,tile):
        for x in range(0,W,tile):
            y0,x0=max(y-pad,0),max(x-pad,0); y1,x1=min(y+tile+pad,H),min(x+tile+pad,W)
            t=torch.from_numpy(a[y0:y1,x0:x1].astype(np.float32)/255).permute(2,0,1)[None]
            with torch.inference_mode(): o=m(t)
            o=(o[0].permute(1,2,0).clamp(0,1).numpy()*255+.5).astype(np.uint8)
            oy,ox=(y-y0)*4,(x-x0)*4; h,w=min(tile,H-y)*4,min(tile,W-x)*4
            out[y*4:y*4+h,x*4:x*4+w]=o[oy:oy+h,ox:ox+w]
    return Image.fromarray(out)
# usage: enhance.py cardir targetW ids...
d,tw=sys.argv[1],int(sys.argv[2])
for k in sys.argv[3:]:
    t=time.time(); im=ImageOps.exif_transpose(Image.open(f'{d}/src/img{k}.jpg')).convert('RGB')
    W=min(tw,im.width*4); H=round(im.height*W/im.width)
    lz=im.resize((W,H),Image.LANCZOS)
    if im.width<tw: lz=Image.blend(lz,sr(im).resize((W,H),Image.LANCZOS),0.7)
    lz.save(f'{d}/hd/img{k}.png',compress_level=1); print(k,im.size,(W,H),round(time.time()-t,1),flush=True)
