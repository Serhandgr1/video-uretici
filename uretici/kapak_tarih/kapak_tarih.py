"""History covers (29 Oct): night-blue + gold (analysis agent's concept) and the competitor's painterly portrait
with a big gold serif name. Firavun D/E and Nefertiti A/B.
Run ciz.py first (draws the pictures with FLUX, ComfyUI alone on the graphics card), upscale the chosen ones with
buyut_cpu.py to big_<name>.png next to these scripts, then run this one."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance

W, H = 1920, 1080
S = Path(__file__).resolve().parent
V = Path(r"C:\Users\Gaming\Desktop\pykurulum_v2\videolar")
F = "C:/Windows/Fonts/"
SERIF = F + "georgiab.ttf"
DIGITS = F + "timesbd.ttf"           # Georgia has old-style numbers (the 3s hang below the line)
EMOJI = F + "seguiemj.ttf"


def fill(src, w=W, h=H):
    im = Image.open(src).convert("RGB")
    k = max(w / im.width, h / im.height)
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h)).convert("RGBA")


def gold(size, top=(255, 238, 170), mid=(232, 178, 72), bot=(140, 88, 28)):
    g = Image.new("RGB", (1, 256))
    for y in range(256):
        a, b, t = (top, mid, y / 128) if y < 128 else (mid, bot, (y - 128) / 128)
        g.putpixel((0, y), tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3)))
    return g.resize(size)


def words(canvas, xy, s, size, colour="gold", anchor="la", stroke=6, shadow=14, font=SERIF):
    """Text with a dark edge and a soft drop shadow; colour 'gold' = metallic gradient."""
    f = ImageFont.truetype(font, size)
    mask = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(mask).text(xy, s, font=f, anchor=anchor, fill=255)
    edge = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(edge).text(xy, s, font=f, anchor=anchor, fill=255, stroke_width=stroke, stroke_fill=255)
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sh.putalpha(edge.filter(ImageFilter.GaussianBlur(shadow)).point(lambda v: int(v * 0.85)))
    canvas.alpha_composite(sh, (6, 10))
    dark = Image.new("RGBA", canvas.size, (30, 16, 4, 255))
    dark.putalpha(edge)
    canvas.alpha_composite(dark)
    bbox = mask.getbbox()
    if colour == "gold":
        face = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        face.paste(gold((bbox[2] - bbox[0], bbox[3] - bbox[1])), bbox[:2])
    else:
        face = Image.new("RGBA", canvas.size, colour)
    face.putalpha(mask)
    canvas.alpha_composite(face)
    return bbox


def emoji(canvas, xy, ch, size=72):
    f = ImageFont.truetype(EMOJI, 109)               # the colour emoji font only draws at 109 px
    im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((10, 10), ch, font=f, embedded_color=True)
    im = im.crop(im.getbbox()).resize((size, size), Image.LANCZOS)
    canvas.alpha_composite(im, xy)


def bottom_shade(canvas, start=0.55, strength=235):
    g = Image.linear_gradient("L").resize((W, H))
    g = g.point(lambda v: 0 if v < start * 255 else int(strength * ((v - start * 255) / ((1 - start) * 255)) ** 1.2))
    d = Image.new("RGBA", (W, H), (12, 6, 0, 255))
    d.putalpha(g)
    return Image.alpha_composite(canvas, d)


def left_shade(canvas, width=0.6, strength=170, rgb=(4, 8, 24)):
    g = Image.linear_gradient("L").rotate(90).resize((W, H))      # 255 on the left, 0 on the right
    g = g.point(lambda v: int(strength * max(0.0, (v / 255 - (1 - width)) / width) ** 1.3))
    d = Image.new("RGBA", (W, H), rgb + (255,))
    d.putalpha(g)
    return Image.alpha_composite(canvas, d)


def subline(canvas, y, s, size=64):
    """Small gold caption with thin lines on both sides (competitor style)."""
    f = ImageFont.truetype(SERIF, size)
    tw = ImageDraw.Draw(canvas).textlength(s, font=f)
    words(canvas, (W // 2, y), s, size, anchor="mm", stroke=4, shadow=8, font=DIGITS if any(ch.isdigit() for ch in s) else SERIF)
    d = ImageDraw.Draw(canvas)
    for sign in (-1, 1):
        x0 = W // 2 + sign * (tw / 2 + 30)
        d.line((x0, y, x0 + sign * 170, y), fill=(232, 190, 100, 255), width=4)


def save(canvas, out):
    rgb = canvas.convert("RGB")
    rgb.save(out, "JPEG", quality=92)
    rgb.resize((W // 10, H // 10), Image.LANCZOS).save(out.with_name(out.stem + "_telefon_onizleme.png"))
    print(out, round(out.stat().st_size / 1e6, 2), "MB")


def want(name):
    """python kapak_tarih.py tutankamon  -> only that video's covers (no name: all)."""
    return not sys.argv[1:] or name in sys.argv[1:]


if want("firavun"):
    # Firavun D: night blue + gold, hook text on the left over the sky
    c = fill(S / "big_fA_11.png")
    c = left_shade(c, 0.55, 120)
    words(c, (90, 120), "3300 YIL", 230, "gold", stroke=7, font=DIGITS)
    words(c, (90, 345), "ÖNCE", 210, (255, 255, 255, 255), stroke=7)
    words(c, (98, 600), "Firavunun Bir Günü", 78, (236, 214, 160, 255), stroke=4, shadow=8)
    emoji(c, (950, 598), "\U0001F319", 84)
    save(c, V / "firavun_30dk" / "kapak_D_1920x1080.jpg")

    # Firavun E: painterly portrait, big gold serif name at the bottom
    c = fill(S / "big_fB_22.png")
    c = bottom_shade(c, 0.5, 240)
    words(c, (W // 2, 845), "FİRAVUN", 230, "gold", anchor="mm", stroke=8)
    subline(c, 975, "3300 YIL ÖNCE BİR GÜN")
    save(c, V / "firavun_30dk" / "kapak_E_1920x1080.jpg")


if want("nefertiti"):
    # Nefertiti A: the real bust (Commons, CC BY 2.0, credited in the description) on a night-blue Amarna sky
    c = fill(S / "big_nA_11.png")
    bust = Image.open(r"C:\Users\Gaming\Desktop\pykurulum_v2\work\footage\commonsimg_9fcca33bda.jpg").convert("RGB")
    bust = ImageEnhance.Contrast(ImageEnhance.Color(bust).enhance(1.15)).enhance(1.08)
    bh = int(H * 1.08)
    bust = bust.resize((int(bust.width * bh / bust.height), bh), Image.LANCZOS)
    m = Image.new("L", bust.size, 0)
    ImageDraw.Draw(m).ellipse((int(bust.width * 0.16), int(bh * -0.05), int(bust.width * 0.84), int(bh * 1.2)), fill=255)
    m = m.filter(ImageFilter.GaussianBlur(95))
    bust = bust.convert("RGBA")
    bust.putalpha(m)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gm = Image.new("L", (W, H), 0)
    bx = int(W * 0.74 - bust.width / 2)
    ImageDraw.Draw(gm).ellipse((bx + 60, 80, bx + bust.width - 60, H + 200), fill=110)
    glow = Image.new("RGBA", (W, H), (255, 190, 90, 255))
    glow.putalpha(gm.filter(ImageFilter.GaussianBlur(120)))
    c = Image.alpha_composite(c, glow)
    c.alpha_composite(bust, (bx, H - bh + 40))
    c = left_shade(c, 0.5, 140)
    words(c, (90, 150), "KAYIP", 230, "gold", stroke=8)
    words(c, (90, 395), "KRALİÇE", 200, (255, 255, 255, 255), stroke=7)
    words(c, (98, 660), "Nefertiti'nin Sırrı", 78, (236, 214, 160, 255), stroke=4, shadow=8)
    emoji(c, (830, 660), "\U0001F319", 84)
    save(c, V / "nefertiti_35dk" / "kapak_A_1920x1080.jpg")

    # Nefertiti B: competitor style
    c = fill(S / "big_nB_11.png")
    c = bottom_shade(c, 0.5, 240)
    words(c, (W // 2, 845), "NEFERTİTİ", 220, "gold", anchor="mm", stroke=8)
    subline(c, 975, "KAYIP KRALİÇE")
    save(c, V / "nefertiti_35dk" / "kapak_B_1920x1080.jpg")


if want("tutankamon"):
    # Tutankamon A: the real gold mask (Commons, CC BY 4.0, Dawid Wdowczyk, credited in the description) on a
    # night-blue Valley of the Kings with a candle-lit tomb door
    c = fill(S / "big_tA_11.png")
    mask = Image.open(r"C:\Users\Gaming\Desktop\pykurulum_v2\work\footage\commonsimg_61955cbb8c.jpg").convert("RGB")
    mask = ImageEnhance.Contrast(ImageEnhance.Color(mask).enhance(1.1)).enhance(1.08)
    mh = int(H * 1.05)
    mask = mask.resize((int(mask.width * mh / mask.height), mh), Image.LANCZOS)
    m = Image.new("L", mask.size, 0)
    ImageDraw.Draw(m).ellipse((int(mask.width * 0.2), int(mh * -0.04), int(mask.width * 0.8), int(mh * 1.25)), fill=255)
    m = m.filter(ImageFilter.GaussianBlur(100))
    mask = mask.convert("RGBA")
    mask.putalpha(m)
    mx = int(W * 0.77 - mask.width / 2)
    gm = Image.new("L", (W, H), 0)
    ImageDraw.Draw(gm).ellipse((mx + 40, 60, mx + mask.width - 40, H + 200), fill=120)
    glow = Image.new("RGBA", (W, H), (255, 190, 90, 255))
    glow.putalpha(gm.filter(ImageFilter.GaussianBlur(120)))
    c = Image.alpha_composite(c, glow)
    c.alpha_composite(mask, (mx, H - mh + 30))
    c = left_shade(c, 0.5, 140)
    words(c, (80, 160), "MÜHÜRLÜ", 180, "gold", stroke=8)
    words(c, (90, 395), "ODA", 230, (255, 255, 255, 255), stroke=7)
    b = words(c, (98, 670), "Tutankamon'un Sırrı", 78, (236, 214, 160, 255), stroke=4, shadow=8)
    emoji(c, (b[2] + 24, 668), "\U0001F319", 84)
    save(c, V / "tutankamon_35dk" / "kapak_A_1920x1080.jpg")

    # Tutankamon B: competitor style
    c = fill(S / "big_tB_22.png")
    c = bottom_shade(c, 0.5, 240)
    words(c, (W // 2, 845), "TUTANKAMON", 200, "gold", anchor="mm", stroke=8)
    subline(c, 975, "ÇOCUK KRAL")
    save(c, V / "tutankamon_35dk" / "kapak_B_1920x1080.jpg")


# --- 31 Oct: competitor outlier study - the covers that beat their channel 10-660x say WHAT KIND of video it is,
# big and white at the top left ("UYKU BELGESELİ"); the subject goes small at the bottom as name + epithet
HEAVY = F + "impact.ttf"


def genre(canvas, x=70, y=40, size=170):
    words(canvas, (x, y), "UYKU", size, (255, 255, 255, 255), stroke=9, shadow=16, font=HEAVY)
    words(canvas, (x, y + int(size * 1.02)), "BELGESELİ", size, (255, 214, 64, 255), stroke=9, shadow=16, font=HEAVY)


def cutout(canvas, src, cx, height, ell=(0.2, -0.04, 0.8, 1.25), blur=100, glow=120):
    """A photo (bust, mask) faded into the background at its edges, with a warm glow behind it."""
    im = Image.open(src).convert("RGB")
    im = ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(1.1)).enhance(1.08)
    im = im.resize((int(im.width * height / im.height), height), Image.LANCZOS)
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).ellipse((int(im.width * ell[0]), int(height * ell[1]), int(im.width * ell[2]), int(height * ell[3])), fill=255)
    im = im.convert("RGBA")
    im.putalpha(m.filter(ImageFilter.GaussianBlur(blur)))
    x = int(cx - im.width / 2)
    gm = Image.new("L", (W, H), 0)
    ImageDraw.Draw(gm).ellipse((x + 40, 60, x + im.width - 40, H + 200), fill=glow)
    g = Image.new("RGBA", (W, H), (255, 190, 90, 255))
    g.putalpha(gm.filter(ImageFilter.GaussianBlur(120)))
    canvas = Image.alpha_composite(canvas, g)
    canvas.alpha_composite(im, (x, H - height + 30))
    return canvas


def name_line(canvas, name, epithet, x=None):
    """Gold serif name with a small caption under it; centred, or left-aligned at x."""
    if x is None:
        words(canvas, (W // 2, 860), name, 150, "gold", anchor="mm", stroke=7)
        subline(canvas, 975, epithet, 58)
    else:
        words(canvas, (x, 780), name, 130, "gold", stroke=7)
        words(canvas, (x + 6, 935), epithet, 62, (236, 214, 160, 255), stroke=4, shadow=8,
              font=DIGITS if any(ch.isdigit() for ch in epithet) else SERIF)


SRC = r"C:\Users\Gaming\Desktop\pykurulum_v2\work\footage"
if want("uyku"):
    for vid, (one, two) in {
        "tutankamon_35dk": (("big_tA_11.png", SRC + r"\commonsimg_61955cbb8c.jpg", "TUTANKAMON", "MÜHÜRLÜ ODANIN SIRRI"),
                            ("big_tB_22.png", None, "TUTANKAMON", "ÇOCUK KRAL")),
        "nefertiti_35dk": (("big_nA_11.png", SRC + r"\commonsimg_9fcca33bda.jpg", "NEFERTİTİ", "KAYIP KRALİÇE"),
                           ("big_nB_11.png", None, "NEFERTİTİ", "AMARNA'NIN KRALİÇESİ")),
        "firavun_30dk": (("big_fA_11.png", None, "FİRAVUNUN", "3300 YIL ÖNCE BİR GÜN"),
                         ("big_fB_22.png", None, "FİRAVUN", "NİL KIYISINDA BİR GÜN")),
    }.items():
        # U1: night blue, the real object on the right, genre top left, name bottom left
        bg, photo, name, ep = one
        c = fill(S / bg)
        if photo:
            c = cutout(c, photo, int(W * 0.77), int(H * 1.05))
        c = left_shade(c, 0.55, 150)
        c = bottom_shade(c, 0.62, 200)
        genre(c)
        name_line(c, name, ep, x=80)
        save(c, V / vid / "kapak_U1_1920x1080.jpg")
        # U2: painterly portrait, genre top left, name centred at the bottom (competitor bio style)
        bg, _, name, ep = two
        c = fill(S / bg)
        c = left_shade(c, 0.45, 110)
        c = bottom_shade(c, 0.55, 235)
        genre(c, size=150)
        name_line(c, name, ep)
        save(c, V / vid / "kapak_U2_1920x1080.jpg")


# --- 3 Nov: science / general-facts covers. No "UYKU BELGESELİ" here (user): A and C are our old "100 Bilgi"
# style (white serif on the left, a real object on the right, gold caption and a small pill); B is the style of
# Sleepy Science (the channel the 100-mysteries idea came from): title top centre, one object centred, brand line.
SANS = F + "seguisb.ttf"
DL = Path(r"C:\Users\Gaming\AppData\Local\Temp\claude\C--Users-Gaming-Desktop-pykurulum-v2"
          r"\e009eb9b-096c-4b49-866d-5281dca3c3cf\scratchpad\kapak_bilim_dl")


def starfield(seed=7):
    import random
    rnd = random.Random(seed)
    c = Image.new("RGB", (W, H), (5, 7, 16))
    g = Image.linear_gradient("L").resize((W, H)).point(lambda v: int(v * 0.35))
    c.paste(Image.new("RGB", (W, H), (14, 20, 44)), mask=g)
    d = ImageDraw.Draw(c)
    for _ in range(900):
        x, y, b = rnd.randrange(W), rnd.randrange(H), rnd.randrange(60, 230)
        r = 1 if rnd.random() < 0.92 else 2
        d.ellipse((x - r, y - r, x + r, y + r), fill=(b, b, min(255, b + 20)))
    return c.filter(ImageFilter.GaussianBlur(0.6)).convert("RGBA")


def put_object(canvas, src, cx, cy, size, crop=None, black=0, feather=False, gain=1.0):
    """A space photo on a black background, scaled to `size` px wide, blended in with 'lighter' (black vanishes).
    black: grey level that becomes black (a Hubble picture's sky is grey), feather: fade its edges in an ellipse."""
    from PIL import ImageChops
    Image.MAX_IMAGE_PIXELS = None                   # (the Hubble picture is 91 megapixels)
    im = Image.open(src).convert("RGB")
    if crop:
        w, h = im.size
        im = im.crop((int(w * crop[0]), int(h * crop[1]), int(w * crop[2]), int(h * crop[3])))
    im = im.resize((size, int(im.height * size / im.width)), Image.LANCZOS)
    if black or gain != 1.0:
        im = im.point(lambda v: max(0, min(255, int((v - black) * gain * 255 / (255 - black)))))
    if feather:
        m = Image.new("L", im.size, 0)
        ImageDraw.Draw(m).ellipse((im.width * 0.08, im.height * 0.08, im.width * 0.92, im.height * 0.92), fill=255)
        im = Image.composite(im, Image.new("RGB", im.size, (0, 0, 0)), m.filter(ImageFilter.GaussianBlur(size // 12)))
    layer = Image.new("RGB", (W, H), (0, 0, 0))
    layer.paste(im, (int(cx - im.width / 2), int(cy - im.height / 2)))
    return Image.merge("RGBA", (*ImageChops.lighter(canvas.convert("RGB"), layer).split(), Image.new("L", (W, H), 255)))


LOGO = Path(r"C:\Users\Gaming\Desktop\pykurulum_v2\youtube_kanal\profil_800x800.png")


def brand(canvas, x, y, centre=False, size=70):
    """Channel logo (round) + 'DERİN ZAMAN' - the same line on every science cover, so the channel is recognised."""
    lg = Image.open(LOGO).convert("RGBA").resize((size, size), Image.LANCZOS)
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).ellipse((0, 0, size - 1, size - 1), fill=255)
    lg.putalpha(m)
    f = ImageFont.truetype(SANS, int(size * 0.62))
    s = "D E R İ N   Z A M A N"
    tw = ImageDraw.Draw(canvas).textlength(s, font=f)
    x0 = int(x - (size + 22 + tw) / 2) if centre else x
    ring = Image.new("RGBA", (size + 8, size + 8), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse((0, 0, size + 7, size + 7), outline=(222, 186, 110, 255), width=3)
    canvas.alpha_composite(ring, (x0 - 4, y - 4))
    canvas.alpha_composite(lg, (x0, y))
    words(canvas, (x0 + size + 22, y + size // 2), s, int(size * 0.62), (236, 214, 160, 255), anchor="lm",
          stroke=3, shadow=8, font=SANS)


def pill(canvas, xy, s, size=36):
    f = ImageFont.truetype(SANS, size)
    d = ImageDraw.Draw(canvas)
    l, t, r, b = d.textbbox(xy, s, font=f)
    d.rounded_rectangle((l - 26, t - 16, r + 26, b + 16), radius=14, fill=(12, 16, 34, 255), outline=(222, 186, 110, 255), width=3)
    d.text(xy, s, font=f, fill=(245, 240, 228, 255))


def old_style(obj, crop, size, ocx, title, sub, out, digits=DIGITS, **look):
    c = starfield()
    c = put_object(c, obj, ocx, H // 2, size, crop, **look)
    c = left_shade(c, 0.55, 150, (3, 5, 14))
    y = 130
    for line in title:
        b = words(c, (80, y), line, 165, (255, 255, 255, 255), stroke=5, shadow=14,
                  font=digits if line[:1].isdigit() else SERIF)
        y = b[3] + 30
    words(c, (86, y + 20), sub, 58, (232, 196, 120, 255), stroke=3, shadow=8, font=SANS)
    pill(c, (110, y + 125), "UYKU İÇİN  •  45 DK")
    brand(c, 84, H - 130)
    save(c, out)


if want("bilim"):
    V100 = V / "bilim_100_gizem"
    V100.mkdir(parents=True, exist_ok=True)
    # A: the Earth from Apollo 17 (NASA, public domain)
    old_style(DL / "earth_apollo17.jpg", (0.02, 0.02, 0.98, 0.98), 940, int(W * 0.76),
              ["Cevapsız", "100 Soru"], "Evrenden zihnimize", V100 / "kapak_A_1920x1080.jpg")
    # C: the Whirlpool galaxy (ESA/Hubble, CC BY 4.0 - credited in the description)
    old_style(DL / "m51_hubble.jpg", (0.26, 0.2, 0.74, 0.8), 980, int(W * 0.77),
              ["Bunu Bilim de", "Bilmiyor"], "Kara deliklerden rüyalara", V100 / "kapak_C_1920x1080.jpg",
              black=55, feather=True, gain=1.15)
    # B: Sleepy Science style - the first picture of a black hole (EHT Collaboration / ESO, CC BY 4.0)
    c = starfield(11)
    c = put_object(c, DL / "eht_m87.jpg", W // 2, 670, 1250, (0.22, 0.06, 0.78, 0.94), gain=1.2, feather=True)
    words(c, (W // 2, 150), "100 GİZEM", 190, "gold", anchor="mm", stroke=8, shadow=16, font=DIGITS)
    words(c, (W // 2, 300), "Evrenin Cevapsız Soruları", 72, (255, 255, 255, 255), anchor="mm", stroke=4, shadow=10)
    brand(c, W // 2, H - 105, centre=True, size=64)
    save(c, V100 / "kapak_B_1920x1080.jpg")

    # D: the scene of the 1.8M Sleepy Science cover (a glowing sphere in a dark observatory, a silhouette),
    # drawn by us (ciz.py bD): gold title over the dome, the brand line under it
    c = fill(S / "big_bD_11.png")
    top = Image.linear_gradient("L").rotate(180).resize((W, H)).point(lambda v: 0 if v < 150 else int((v - 150) * 1.6))
    sh = Image.new("RGBA", (W, H), (4, 6, 16, 255))
    sh.putalpha(top)
    c = Image.alpha_composite(c, sh)
    c = bottom_shade(c, 0.78, 190)
    words(c, (W // 2, 140), "100 GİZEM", 200, "gold", anchor="mm", stroke=9, shadow=18, font=DIGITS)
    words(c, (W // 2, 292), "Evrenin En Derin Soruları", 70, (255, 255, 255, 255), anchor="mm", stroke=4, shadow=10)
    brand(c, W // 2, H - 105, centre=True, size=64)
    save(c, V100 / "kapak_D_1920x1080.jpg")


# --- 6 Nov: solar-system 100 facts. B = our old "100 Bilgi" style with a real Cassini Saturn (NASA/JPL PIA06193,
# public domain); A = Sleepy Science style (gold title top centre, one drawn golden solar system, brand line).
# Cover text never repeats the video title (user, 3 Nov).
GDL = Path(r"C:\Users\Gaming\AppData\Local\Temp\claude\e7ffd96d968bb457"
           r"\e009eb9b-096c-4b49-866d-5281dca3c3cf\scratchpad\kapak_gunes_dl")
if want("gunes"):
    VG = V / "gunes_sistemi_100"
    old_style(GDL / "PIA06193.jpg", (0.0, 0.0, 1.0, 1.0), 1180, int(W * 0.72),
              ["Suda Yüzen", "Gezegen"], "Güneş Sistemi Hakkında 100 Bilgi", VG / "kapak_B_1920x1080.jpg", black=22, gain=1.12)
    # C: like our old "Uzayın 100 Sırrı" cover (user, 6 Nov: the "100" belongs on the cover like the old series);
    # Saturn at equinox, NASA/JPL/SSI PIA12567 (public domain)
    old_style(GDL / "PIA12567.jpg", (0.0, 0.0, 1.0, 1.0), 1250, int(W * 0.70),
              ["Gezegenlerin", "100 Sırrı"], "Güneş'ten Oort bulutuna", VG / "kapak_C_1920x1080.jpg", black=22, gain=1.25,
              digits=SERIF)                        # Georgia "100", as on the old Uzayın 100 Sırrı cover
    for raw in [S / "big_gA_22.png"]:                   # (seed 22 chosen: sun centred, room for the title)
        c = fill(raw)
        top = Image.linear_gradient("L").rotate(180).resize((W, H)).point(lambda v: 0 if v < 150 else int((v - 150) * 1.6))
        sh = Image.new("RGBA", (W, H), (4, 6, 16, 255))
        sh.putalpha(top)
        c = Image.alpha_composite(c, sh)
        c = bottom_shade(c, 0.8, 190)
        words(c, (W // 2, 140), "8 DÜNYA", 200, "gold", anchor="mm", stroke=9, shadow=18, font=DIGITS)
        words(c, (W // 2, 292), "Tek Yıldızın Çevresinde 100 Bilgi", 70, (255, 255, 255, 255), anchor="mm", stroke=4, shadow=10)
        brand(c, W // 2, H - 105, centre=True, size=64)
        save(c, VG / "kapak_A_1920x1080.jpg")
