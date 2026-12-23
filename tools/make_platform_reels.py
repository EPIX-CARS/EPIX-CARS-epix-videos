#!/usr/bin/env python3
"""EPIX CARS platform reels: one car -> three different videos (TikTok, Instagram, Facebook).

Order (Abdulla, 23 Dec 2026): videos must not all look the same; each platform gets the
structure its algorithm favours. The style also rotates per car (seeded by the slug), so two
cars in a row never share the same look.

  TikTok    ~10-12 s  hook in the first second (punch-in + big number), fast cuts (~0.6 s),
                      whip/flash transitions, full-bleed pans, keyword text, loops back to the
                      first shot (rewatches). Silent: add a trending sound on TikTok.
  Instagram ~12-14 s  cinematic: hook text 0-2 s, ~0.9 s shots, smooth zoom/fade, minimal text,
                      price + CTA at the end, loopable. Silent: trending audio is attached in
                      Metricool (instagramData.audioConfiguration).
  Facebook  ~16-18 s  sound-off story: whole album page visible over blurred background, burned-in
                      captions (<=32 chars a line, 2 lines, 20-70% height zone, >=1.5 s each),
                      ends on the BOOK IT NOW page.

usage: make_platform_reels.py FACTS.json ALBUM_DIR OUT_DIR
FACTS.json: {"slug","name","year","km","price_aed","hook","points":[...],"keyword_ar"}
Outputs OUT_DIR/<slug>-tiktok.mp4, -instagram.mp4, -facebook.mp4 (1080x1920, 30 fps, H.264).
"""
import glob, hashlib, json, os, random, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance, ImageFont

W, H, FPS = 1080, 1920, 30
MONT = "/usr/share/fonts/truetype/google-fonts/ofl/montserrat/Montserrat[wght].ttf"
AR = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
GOLD = (201, 162, 39)
WA = "WhatsApp 058 165 6000"


def font(size, weight="ExtraBold"):
    f = ImageFont.truetype(MONT, size)
    try:
        f.set_variation_by_name(weight)
    except Exception:
        pass
    return f


def ar_font(size):
    return ImageFont.truetype(AR, size)


# ---------- album pages -> usable shots ----------
def content(page):
    """Return (image, kind). Band pages (photo strip on grey) are cropped to the photo;
    cutout / designed pages are returned whole."""
    im = Image.open(page).convert("RGB")
    a = np.asarray(im.convert("L"), dtype=np.float32)
    rs = a.std(axis=1)
    busy = rs > 28
    best, cur, start = (0, 0), 0, 0
    for i, b in enumerate(busy):
        if b:
            if cur == 0:
                start = i
            cur += 1
            if cur > best[1] - best[0]:
                best = (start, i + 1)
        else:
            cur = 0
    h = best[1] - best[0]
    if 0.25 * im.height < h < 0.8 * im.height:
        strip = a[best[0]:best[1]]
        edges = np.concatenate([strip[:, :24], strip[:, -24:]], axis=1)
        if edges.std() > 18:  # photo runs to both page edges -> real photo strip
            return im.crop((0, best[0] + 4, im.width, best[1] - 4)), "band"
    # cutout car on a plain studio page: crop to the car
    hsv = np.asarray(im.convert("HSV"), dtype=np.int16)
    m = (hsv[..., 1] > 60) | (hsv[..., 2] < 90)
    m[: int(im.height * 0.16)] = False
    ys, xs = np.where(m)
    if len(xs) > 500:
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        if (x1 - x0) * (y1 - y0) < 0.7 * im.width * im.height:
            mx, my = int((x1 - x0) * 0.06), int((y1 - y0) * 0.12)
            return im.crop((max(0, x0 - mx), max(0, y0 - my), min(im.width, x1 + mx),
                            min(im.height, y1 + my))), "cutout"
    return im, "page"


def cover(img, scale=1.0):
    s = max(W / img.width, H / img.height) * scale
    return img.resize((int(img.width * s) + 2, int(img.height * s) + 2), Image.LANCZOS)


def fit_on_blur(img):
    s = max(W / img.width, H / img.height)
    bg = img.resize((int(img.width * s) + 2, int(img.height * s) + 2), Image.BILINEAR)
    l, t = (bg.width - W) // 2, (bg.height - H) // 2
    bg = bg.crop((l, t, l + W, t + H)).filter(ImageFilter.GaussianBlur(40))
    bg = ImageEnhance.Brightness(bg).enhance(0.45)
    fs = W / img.width
    fg = img.resize((W, int(img.height * fs)), Image.LANCZOS)
    if fg.height > H:
        fs = H / img.height
        fg = img.resize((int(img.width * fs), H), Image.LANCZOS)
    bg.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
    return bg


def ease(t):
    return 1 - (1 - t) ** 3


class Shot:
    """A source image with a camera move; frame(t) for t in [0,1]."""

    def __init__(self, img, move, rnd, kind="band"):
        if kind == "cutout" and move == "pan":
            move = "zoomin"
        self.move = move
        self.base = fit_on_blur(img) if (move == "fit" or kind == "cutout") else cover(img, 1.0)
        self.dir = rnd.choice([-1, 1])

    def frame(self, t):
        b = self.base
        if self.move == "pan":
            span = b.width - W
            x = int(span * (t if self.dir > 0 else 1 - t))
            y = (b.height - H) // 2
            return b.crop((x, y, x + W, y + H))
        if self.move == "punch":
            z = 1.28 - 0.28 * ease(min(1, t * 1.6))
        elif self.move == "zoomout":
            z = 1.14 - 0.12 * t
        elif self.move == "fit":
            z = 1.0 + 0.035 * t
        else:  # zoomin
            z = 1.0 + 0.12 * t
        s = min(b.width / W, b.height / H)  # largest 9:16 window inside the base
        cw, ch = int(W * s / z), int(H * s / z)
        l, tp = (b.width - cw) // 2, (b.height - ch) // 2
        return b.crop((l, tp, l + cw, tp + ch)).resize((W, H), Image.BILINEAR)


# ---------- text ----------
def text_block(fr, lines, y, size, color=(255, 255, 255), box=True, anim=1.0, ar=False):
    d = ImageDraw.Draw(fr, "RGBA")
    f = ar_font(size) if ar else font(size)
    yy = y + int((1 - anim) * 60)
    alpha = int(255 * anim)
    for ln in lines:
        kw = {"direction": "rtl", "language": "ar"} if ar else {}
        bb = d.textbbox((0, 0), ln, font=f, **kw)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        x = (W - tw) // 2
        if box:
            d.rounded_rectangle((x - 28, yy - 18, x + tw + 28, yy + th + 30), 18,
                                fill=(0, 0, 0, int(150 * anim)))
        d.text((x - bb[0], yy - bb[1]), ln, font=f, fill=color + (alpha,), **kw)
        yy += th + 44
    return fr


# ---------- transitions ----------
def whip(a, b, k, n, rnd_dir):
    """Horizontal whip: slide with motion blur."""
    t = (k + 1) / (n + 1)
    off = int(W * ease(t)) * rnd_dir
    canvas = Image.new("RGB", (W, H))
    canvas.paste(a, (-off, 0))
    canvas.paste(b, (W * rnd_dir - off, 0))
    return canvas.filter(ImageFilter.BoxBlur(18))


def flash(a, b, k, n):
    t = (k + 1) / (n + 1)
    src = a if t < 0.5 else b
    return Image.blend(src, Image.new("RGB", (W, H), (255, 255, 255)), 1 - abs(t - 0.5) * 2)


def fade(a, b, k, n):
    return Image.blend(a, b, (k + 1) / (n + 1))


# ---------- encoder ----------
class Enc:
    def __init__(self, out):
        self.p = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
             "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "9000k",
             "-bufsize", "12000k", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "64k",
             "-shortest", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
        self.n = 0

    def put(self, im):
        self.p.stdin.write(im.tobytes())
        self.n += 1

    def close(self):
        self.p.stdin.close()
        self.p.wait()
        return self.n / FPS


def render(out, plan, overlay, trans, tframes):
    """plan: list of (Shot, seconds). overlay(frame, t_seconds) draws text. trans(i) -> name."""
    enc = Enc(out)
    t0 = 0.0
    prev_last = None
    for i, (shot, sec) in enumerate(plan):
        n = max(2, int(sec * FPS))
        first = shot.frame(0)
        if prev_last is not None and tframes:
            kind = trans(i)
            for k in range(tframes):
                if kind == "whip":
                    fr = whip(prev_last, first, k, tframes, 1 if i % 2 else -1)
                elif kind == "flash":
                    fr = flash(prev_last, first, k, tframes)
                elif kind == "fade":
                    fr = fade(prev_last, first, k, tframes)
                else:
                    fr = first
                enc.put(overlay(fr.copy(), t0))
                t0 += 1 / FPS
        for k in range(n):
            fr = shot.frame(k / (n - 1))
            enc.put(overlay(fr, t0))
            t0 += 1 / FPS
        prev_last = shot.frame(1.0)
    return enc.close()


# ---------- platform recipes ----------
def pick_pages(album):
    pages = sorted(glob.glob(os.path.join(album, "p*.jpg")))
    return pages[0], pages[1:-1], pages[-1]  # cover, photos, BOOK IT NOW


def tiktok(F, album, out, rnd):
    cover_p, photos, book = pick_pages(album)
    imgs = [content(p) for p in photos][:14]
    hero, hk = imgs[0]
    plan = [(Shot(hero, "punch", rnd, hk), 1.2)]
    moves = ["pan", "zoomin", "pan", "zoomout"]
    rnd.shuffle(moves)
    for j, (im, kind) in enumerate(imgs[1:]):
        mv = "pan" if kind == "band" and j % 2 == 0 else moves[j % len(moves)]
        plan.append((Shot(im, mv, rnd, kind), rnd.choice([0.55, 0.6, 0.7])))
    plan.append((Shot(hero, "zoomin", rnd, hk), 1.6))  # back to first shot -> loop
    palette = rnd.choice([["whip", "flash"], ["whip", "cut"], ["flash", "cut", "whip"]])
    total = sum(s for _, s in plan)

    def ov(fr, t):
        if t < 1.6:
            fr = text_block(fr, [F["hook"]], int(H * 0.17), 92, anim=min(1, t / 0.25))
            fr = text_block(fr, [F["name"].upper()], int(H * 0.27), 50, color=GOLD, box=True)
        elif t > total - 1.6:
            fr = text_block(fr, [f'{F["price_aed"]} AED'], int(H * 0.2), 84,
                            anim=min(1, (t - (total - 1.6)) / 0.25))
            fr = text_block(fr, [WA], int(H * 0.29), 46, color=GOLD, box=True)
        else:
            fr = text_block(fr, [F["keyword_ar"]], int(H * 0.12), 52, box=True, ar=True)
        return fr

    return render(out, plan, ov, lambda i: palette[i % len(palette)], 4)


def instagram(F, album, out, rnd):
    cover_p, photos, book = pick_pages(album)
    imgs = [content(p) for p in photos][:12]
    plan = [(Shot(imgs[0][0], rnd.choice(["zoomin", "punch"]), rnd, imgs[0][1]), 2.0)]
    for j, (im, kind) in enumerate(imgs[1:]):
        plan.append((Shot(im, rnd.choice(["zoomin", "zoomout", "pan"]), rnd, kind), 0.9))
    plan.append((Shot(Image.open(book).convert("RGB"), "fit", rnd), 2.0))
    total = sum(s for _, s in plan)
    pts = F["points"][:3]

    def ov(fr, t):
        if t < 2.0:
            fr = text_block(fr, [F["hook"]], int(H * 0.16), 80, anim=min(1, t / 0.3))
        elif t < total - 2.0:
            seg = (t - 2.0) / max(0.1, total - 4.0)
            i = min(len(pts) - 1, int(seg * len(pts)))
            fr = text_block(fr, [pts[i]], int(H * 0.78), 48, box=True)
        else:
            fr = text_block(fr, [f'{F["price_aed"]} AED'], int(H * 0.12), 72)
        return fr

    tr = rnd.choice([["fade"], ["fade", "cut"], ["whip", "fade"]])
    return render(out, plan, ov, lambda i: tr[i % len(tr)], 6)


def facebook(F, album, out, rnd):
    cover_p, photos, book = pick_pages(album)
    pages = [cover_p] + photos[:8]
    plan = [(Shot(Image.open(p).convert("RGB"), "fit", rnd), 1.6) for p in pages]
    plan.append((Shot(Image.open(book).convert("RGB"), "fit", rnd), 2.4))
    caps = [
        [F["name"][:32], f'{F["year"]} · {F["km"]} km'],
        [F["hook"][:32]],
    ] + [[p[:32]] for p in F["points"][:4]] + [
        [f'{F["price_aed"]} AED', "Warranty"],
    ]
    total = sum(s for _, s in plan)
    end = total - plan[-1][1]  # BOOK IT NOW page carries its own CTA
    per = end / len(caps)

    def ov(fr, t):
        if t >= end:
            return fr
        i = min(len(caps) - 1, int(t / per))
        return text_block(fr, caps[i], int(H * 0.70), 54, box=True)

    return render(out, plan, ov, lambda i: "fade", 8)


def main():
    facts, album, outdir = sys.argv[1], sys.argv[2], sys.argv[3]
    F = json.load(open(facts))
    os.makedirs(outdir, exist_ok=True)
    seed = int(hashlib.md5(F["slug"].encode()).hexdigest()[:8], 16)
    for name, fn in (("tiktok", tiktok), ("instagram", instagram), ("facebook", facebook)):
        out = os.path.join(outdir, f'{F["slug"]}-{name}.mp4')
        secs = fn(F, album, out, random.Random(seed + len(name)))
        print(f"{out}  {secs:.1f}s  {os.path.getsize(out)/1e6:.1f} MB")


if __name__ == "__main__":
    main()
