"""package.py cardir...  copy pages, reel, 1080p posting files and an importable .pptx to repo/remakes/<slug>"""
import sys, json, os, glob, shutil, subprocess
from pptx import Presentation
from pptx.util import Emu
for d in sys.argv[1:]:
    slug = json.load(open(f'{d}/car.json'))['slug']; o = f'repo/remakes/{slug}'; os.makedirs(f'{o}/post', exist_ok=True)
    pages = sorted(glob.glob(f'{d}/album/p[0-9][0-9]_master.jpg')); P = Presentation(); P.slide_width, P.slide_height = Emu(1080*9525), Emu(1440*9525)
    for i, p in enumerate(pages, 1):
        shutil.copy(p, f'{o}/p{i:02d}.jpg'); shutil.copy(p.replace('_master', ''), f'{o}/post/p{i:02d}.jpg')
        P.slides.add_slide(P.slide_layouts[6]).shapes.add_picture(p, 0, 0, P.slide_width, P.slide_height)
    P.save(f'{o}/{slug}.pptx'); shutil.copy(f'{d}/car.json', o); shutil.copy(f'{d}/reel.mp4', f'{o}/reel_4k.mp4'); print(slug, len(pages))
