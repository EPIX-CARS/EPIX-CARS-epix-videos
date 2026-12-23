import sys
from PIL import Image, ImageOps
from rembg import remove,new_session
d,s=sys.argv[1],new_session('isnet-general-use')
for k in sys.argv[2:]:
    im=ImageOps.exif_transpose(Image.open(f'{d}/src/img{k}.jpg')).convert('RGB')
    remove(im,session=s,only_mask=True).save(f'{d}/mask{k}.png'); print(k,flush=True)
