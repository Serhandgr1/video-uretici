"""YouTube thumbnail (kapak) maker.

Rules (from the channel's thumbnail guide):
- 1920x1080, RGB; at most 3 words, never the video title itself; heavy font, stroke + shadow, slight tilt.
- one big close-up subject, cut out from its background, bright and saturated, on a dark contrasting background.
- nothing important under the duration box (bottom right).
- check: the picture still reads at 10 % size (a phone feed); a small preview is saved next to it.

Example:
  python -m uretici.kapak --video gunesimiz_30dk --clip nasa_GSFC_20160601_Mercury_m12268_Transit_4K.mp4 --at 15 --text "1 MİLYON|DÜNYA"
"""
import argparse
import random
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

W, H = 1920, 1080
FONT = "C:/Windows/Fonts/ariblk.ttf"
DURATION_BOX = (1660, 960, W, H)  # YouTube draws the video length here
ROOT = Path(__file__).resolve().parent.parent


def grab(clip, at):
    """One frame of a video (or the picture itself) as an RGB image."""
    clip = Path(clip)
    if clip.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
        return Image.open(clip).convert("RGB")
    out = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", str(clip), "-frames:v", "1",
                          "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, check=True).stdout
    from io import BytesIO
    return Image.open(BytesIO(out)).convert("RGB")


def cut_out(img, mode):
    """Subject + alpha mask, cropped to the subject. 'dark': the subject is everything brighter than the
    (black) space around it - fits suns, planets, nebulae. 'none': the whole frame."""
    if mode == "none":
        return img, Image.new("L", img.size, 255)
    a = np.asarray(img.convert("L"), dtype=np.float32)
    m = np.clip((a - 18) * 6, 0, 255).astype(np.uint8)
    # fade out near the picture's own borders: a flare cut off by the photo edge must not end in a hard line
    hh, ww = m.shape
    fx = np.clip(np.minimum(np.arange(ww), np.arange(ww)[::-1]) / (ww * 0.06), 0, 1)
    fy = np.clip(np.minimum(np.arange(hh), np.arange(hh)[::-1]) / (hh * 0.06), 0, 1)
    m = (m * np.minimum.outer(fy, fx)).astype(np.uint8)
    mask = Image.fromarray(m).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(3))
    ys, xs = np.nonzero(np.asarray(mask) > 40)
    box = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)
    return img.crop(box), mask.crop(box)


def punch(img, saturation=1.35, contrast=1.15, brightness=1.12):
    """Brighter, more saturated and sharper so it stands out in the feed."""
    img = ImageEnhance.Brightness(img).enhance(brightness)
    img = ImageEnhance.Contrast(img).enhance(contrast)
    img = ImageEnhance.Color(img).enhance(saturation)
    return img.filter(ImageFilter.UnsharpMask(radius=3, percent=90, threshold=2))


def background(top=(8, 10, 40), bottom=(40, 12, 70), stars=900, seed=7):
    """Dark blue-to-purple night sky with faint stars - the opposite of a warm subject."""
    t = np.linspace(0, 1, H)[:, None, None]
    sky = (np.array(top) * (1 - t) + np.array(bottom) * t) * np.ones((1, W, 1))
    bg = Image.fromarray(sky.astype(np.uint8))
    d = ImageDraw.Draw(bg)
    rnd = random.Random(seed)
    for _ in range(stars):
        x, y, v = rnd.randrange(W), rnd.randrange(H), rnd.randrange(60, 200)
        r = rnd.choice((0, 0, 0, 1))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(v, v, min(255, v + 30)))
    return bg


def glow(layer_rgba, radius, strength):
    """Soft halo from the subject's own colours."""
    g = layer_rgba.filter(ImageFilter.GaussianBlur(radius))
    a = g.getchannel("A").point(lambda v: int(min(255, v * strength)))
    g.putalpha(a)
    return g


def text_layer(lines, colours, size, stroke, tilt):
    """Big heavy lines, dark stroke, drop shadow, slightly tilted. Returns an RGBA image."""
    font = ImageFont.truetype(FONT, size)
    gap = int(size * 0.08)
    boxes = [font.getbbox(l, stroke_width=stroke) for l in lines]
    w = max(b[2] - b[0] for b in boxes) + 60
    h = sum(b[3] - b[1] for b in boxes) + gap * (len(lines) - 1) + 60
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d, ds = ImageDraw.Draw(lay), ImageDraw.Draw(shadow)
    y = 30
    for l, b, c in zip(lines, boxes, colours):
        x = 30 - b[0]
        ds.text((x + 14, y - b[1] + 16), l, font=font, fill=(0, 0, 0, 200), stroke_width=stroke,
                stroke_fill=(0, 0, 0, 200))
        d.text((x, y - b[1]), l, font=font, fill=c, stroke_width=stroke, stroke_fill=(10, 8, 30))
        y += b[3] - b[1] + gap
    shadow = shadow.filter(ImageFilter.GaussianBlur(10))
    out = Image.alpha_composite(shadow, lay)
    return out.rotate(tilt, resample=Image.BICUBIC, expand=True)


def fit_text(lines, colours, max_w, max_h, tilt, size=260):
    while size > 60:
        t = text_layer(lines, colours, size, max(8, size // 18), tilt)
        if t.width <= max_w and t.height <= max_h:
            return t
        size -= 8
    return t


def make(clip, at, words, out, cut="dark", subject_h=1.12, subject_x=0.70, tilt=4.0,
         colours=((255, 214, 40), (255, 255, 255), (255, 255, 255))):
    # Turkish capitals: i -> İ, ı -> I (str.upper would give I for both)
    lines = [l.strip().replace("i", "İ").replace("ı", "I").upper() for l in words.split("|") if l.strip()]
    n = sum(len(l.split()) for l in lines)
    if n > 3:
        raise SystemExit(f"Kapak yazısı en fazla 3 kelime olmalı, bu {n} kelime: {words}")

    img = punch(grab(clip, at))
    subj, mask = cut_out(img, cut)
    canvas = background().convert("RGBA")

    # the subject: big close-up, may run off the edges
    scale = H * subject_h / subj.height
    sw, sh = int(subj.width * scale), int(subj.height * scale)
    subj = subj.resize((sw, sh), Image.LANCZOS).convert("RGBA")
    subj.putalpha(mask.resize((sw, sh), Image.LANCZOS))
    sx, sy = int(W * subject_x - sw / 2), int((H - sh) / 2)
    halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    halo.alpha_composite(subj, (max(sx, 0), sy) if sx >= 0 else (0, sy), (0 if sx >= 0 else -sx, 0))
    canvas = Image.alpha_composite(canvas, glow(halo, 60, 1.4))
    canvas.alpha_composite(halo)

    # dark gradient behind the text so it jumps out
    shade = np.zeros((H, W, 4), np.uint8)
    shade[..., 3] = (np.clip(1 - np.linspace(0, 1, W) / 0.6, 0, 1) ** 1.5 * 170).astype(np.uint8)[None, :]
    canvas = Image.alpha_composite(canvas, Image.fromarray(shade))

    txt = fit_text(lines, colours, int(W * 0.56), int(H * 0.80), tilt)
    tx, ty = 40, int((H - txt.height) / 2) - 20
    canvas.alpha_composite(txt, (tx, max(ty, 20)))

    final = canvas.convert("RGB")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    q = 92
    while True:  # YouTube takes at most 2 MB
        final.save(out, "JPEG", quality=q, dpi=(72, 72), optimize=True)
        if out.stat().st_size < 1_950_000 or q <= 70:
            break
        q -= 4
    small = final.resize((W // 10, H // 10), Image.LANCZOS)
    small.save(out.with_name(out.stem + "_telefon_onizleme.png"))
    return out


def main():
    p = argparse.ArgumentParser(description="YouTube kapak resmi yapar")
    p.add_argument("--video", required=True, help="videolar/ altındaki klasör adı, ör. gunesimiz_30dk")
    p.add_argument("--clip", required=True, help="klipler/ içindeki dosya (video ya da resim)")
    p.add_argument("--at", type=float, default=0.0, help="videodan alınacak saniye")
    p.add_argument("--text", required=True, help="en fazla 3 kelime; satırları | ile ayır")
    p.add_argument("--cut", default="dark", choices=("dark", "none"),
                   help="dark: özneyi karanlık uzaydan ayır; none: tüm kare")
    p.add_argument("--size", type=float, default=1.12, help="öznenin yüksekliği / kapak yüksekliği")
    p.add_argument("--x", type=float, default=0.70, help="öznenin yatay merkezi (0-1)")
    p.add_argument("--tilt", type=float, default=4.0, help="yazının açısı (derece)")
    p.add_argument("--out", default=None)
    a = p.parse_args()
    vdir = ROOT / "videolar" / a.video
    clip = Path(a.clip) if Path(a.clip).exists() else vdir / "klipler" / a.clip
    out = a.out or vdir / "kapak_1920x1080.jpg"
    print(make(clip, a.at, a.text, out, a.cut, a.size, a.x, a.tilt))


if __name__ == "__main__":
    main()
