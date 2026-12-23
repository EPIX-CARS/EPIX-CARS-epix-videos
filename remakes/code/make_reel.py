#!/usr/bin/env python3
"""EPIX CARS reel generator — Maybach GLS 600 style (approved standard, 16 Dec 2026).

Each album page is centred on a 9:16 canvas over a blurred, darkened copy of itself,
with a slow zoom, ~2.07 s per page and short cross-fades. 4K (2160x3840), 30 fps,
silent AAC track, H.264, sized to stay under ~20 MB.

usage: make_reel.py OUT.mp4 page1.jpg page2.jpg ...
"""
import os, subprocess, sys, tempfile
from PIL import Image, ImageFilter, ImageEnhance

W, H = 2160, 3840
PER = 2.07          # seconds per page (Maybach: 15 pages = 31.1 s)
FADE = 0.35
FPS = 30


def canvas(page_path, out_path):
    pg = Image.open(page_path).convert("RGB")
    # background: page scaled to cover, blurred and darkened
    s = max(W / pg.width, H / pg.height)
    bg = pg.resize((int(pg.width * s) + 1, int(pg.height * s) + 1), Image.LANCZOS)
    l, t = (bg.width - W) // 2, (bg.height - H) // 2
    bg = bg.crop((l, t, l + W, t + H)).filter(ImageFilter.GaussianBlur(60))
    bg = ImageEnhance.Brightness(bg).enhance(0.45)
    # foreground: page fitted to full width
    fs = W / pg.width
    fg = pg.resize((W, int(pg.height * fs)), Image.LANCZOS)
    if fg.height > H:
        fs = H / pg.height
        fg = pg.resize((int(pg.width * fs), H), Image.LANCZOS)
    bg.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
    bg.save(out_path, quality=95)


def main():
    out, pages = sys.argv[1], sys.argv[2:]
    tmp = tempfile.mkdtemp()
    clips = []
    for i, p in enumerate(pages):
        c = os.path.join(tmp, f"c{i:02d}.jpg")
        canvas(p, c)
        clips.append(c)
    n = len(clips)
    dur = PER + FADE
    inputs, filt = [], []
    frames = int(dur * FPS)
    for i, c in enumerate(clips):
        inputs += ["-loop", "1", "-t", f"{dur:.3f}", "-i", c]
        # slow zoom 1.00 -> 1.04
        filt.append(
            f"[{i}:v]zoompan=z='1+0.04*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d={frames}:s={W}x{H}:fps={FPS},format=yuv420p,setsar=1[v{i}]")
    last = "v0"
    for i in range(1, n):
        off = i * PER
        filt.append(f"[{last}][v{i}]xfade=transition=fade:duration={FADE}:offset={off:.3f}[x{i}]")
        last = f"x{i}"
    total = n * PER + FADE
    cmd = ["ffmpeg", "-v", "error", "-y", *inputs,
           "-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=r=48000:cl=stereo",
           "-filter_complex", ";".join(filt), "-map", f"[{last}]", "-map", f"{n}:a",
           "-c:v", "libx264", "-preset", "veryfast", "-b:v", "4400k", "-maxrate", "5000k",
           "-bufsize", "8000k", "-r", str(FPS), "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "64k", "-shortest", "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
