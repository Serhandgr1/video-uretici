"""One command from the script to the finished upload folder: voice -> footage -> montaj -> Shorts ->
cover -> YUKLEME.txt. It only calls the existing tools (seslendir / goruntu_bul / montaj / shorts_yap /
kapak_yap do exactly what they did before); finished steps are skipped, a failed step is tried again.

  paket_yap.bat metin.txt          everything automatic, no page opens
  onayli_paket_yap.bat metin.txt   the approval page opens for the clips, the rest is automatic

The creative choices can be written at the top of the script, one per line (all optional):
  [PAKET baslik: Yıldızlar: Gökyüzündeki Işıkların Hikâyesi | Derin Uyku İçin Rahatlatıcı Uzay Anlatımı 🌙]
  [PAKET kapak: Artık / Yoklar]                      (cover words, at most 3, '/' = new line)
  [PAKET kapak_klip: nasa_xxx.mp4 @ 24]              (picture and second for the cover; else the most striking clip)
  [PAKET short: Cümlenin ilk kelimeleri = Short başlığı ☀️]     (one line per Short; else the 4 best sentences)
  [PAKET etiketler: uyku için, derin uyku, ...]
  [PAKET giris: the first paragraph of the YouTube description]
  [PAKET liste: Uzay Serisi]                         (playlist)
  [PAKET yorum: the question for the pinned comment]
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VIDEOS = ROOT / "videolar"
TRIES = 3
BELOW_NORMAL = 0x00004000                       # Windows: the computer stays usable while it works

TAGS = {
    "sleep_space": "uyku için, derin uyku, uyurken dinle, uyku belgeseli, uzay belgeseli, uzay uyku, evren, yıldızlar, "
                   "rahatlatıcı, sakinleştirici anlatım, uykusuzluk, bilim anlatımı, derin zaman",
    "nature": "uyku için, derin uyku, uyurken dinle, doğa belgeseli, doğa sesleri, rahatlatıcı, sakinleştirici anlatım, "
              "uykusuzluk, bilim anlatımı, derin zaman",
    "egypt": "uyku için, derin uyku, uyurken dinle, tarih belgeseli, antik mısır, firavun, mısır tarihi, "
             "piramitler, rahatlatıcı, sakinleştirici anlatım, uykusuzluk, tarih anlatımı, derin zaman",
}
LISTS = {"sleep_space": "Uzay Serisi", "nature": "Doğa Serisi", "egypt": "Tarih Serisi"}


def paket_fields(script):
    """[PAKET key: value] lines of the script."""
    f, shorts = {}, []
    for line in Path(script).read_text(encoding="utf-8-sig").splitlines():
        m = re.match(r"^\s*\[\s*PAKET\s+([\w_ıöüçşğ]+)\s*:\s*(.*)\]\s*$", line, re.I)
        if not m:
            continue
        key, val = m.group(1).lower(), m.group(2).strip()
        if key == "short":
            start, _, title = val.partition("=")
            shorts.append((start.strip(), title.strip()))
        else:
            f[key] = val
    f["shorts"] = shorts
    return f


def script_info(script):
    sys.path.insert(0, str(ROOT))
    from uretici.metin import SETTINGS, parse_script
    sections = parse_script(script)
    first = next((l.strip() for l in Path(script).read_text(encoding="utf-8-sig").splitlines() if l.strip()), "")
    return sections, dict(SETTINGS), first


class Log:
    def __init__(self, path):
        self.path = path

    def __call__(self, msg):
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        print(line, flush=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def run_step(name, cmd, log, logfile):
    """Run one tool (its output goes to the screen and the log); try again on failure."""
    env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    for attempt in range(1, TRIES + 1):
        log(f"{name}: başlıyor" + (f" (deneme {attempt}/{TRIES})" if attempt > 1 else ""))
        t0 = time.time()
        tail = []
        with subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, encoding="utf-8", errors="replace",
                              creationflags=BELOW_NORMAL if os.name == "nt" else 0) as p, \
                open(logfile, "a", encoding="utf-8") as fh:
            for line in p.stdout:
                sys.stdout.write(line)
                fh.write(line)
                tail = (tail + [line.rstrip()])[-15:]
            code = p.wait()
        mins = (time.time() - t0) / 60
        if code == 0:
            log(f"{name}: bitti ({mins:.0f} dk)")
            return True
        log(f"{name}: HATA (çıkış kodu {code}). Son satırlar:\n    " + "\n    ".join(tail))
        if attempt < TRIES:
            time.sleep(30)
    return False


GORSEL_LINE = re.compile(r"^\ufeff?\s*\[\s*g[öo]rsel\s*:", re.I)


PAKET_LINE = re.compile(r"^﻿?\s*\[\s*PAKET\b", re.I)


def file_hash(path, skip_paket=True):
    """Hash of the script without its [gorsel: ...] lines: picture notes added later only change the montaj,
    they must not start the voice and the clip search again. [PAKET ...] lines (title, cover, Shorts) are left
    out too: fixing a Short's start sentence restarted the whole Nefertiti package (29 Oct)."""
    raw = Path(path).read_bytes()
    kept = []
    for l in raw.splitlines(keepends=True):
        t = l.decode("utf-8", "ignore")
        if not GORSEL_LINE.match(t) and not (skip_paket and PAKET_LINE.match(t)):
            kept.append(l)
    return hashlib.md5(b"".join(kept)).hexdigest()[:12]


def best_cover_clip(vdir):
    """The most colourful, bright video among the video's chosen clips -> (file, second)."""
    from uretici.ortak import duration
    from uretici.shorts import colour_score
    sel = json.loads((vdir / "secim.json").read_text(encoding="utf-8")) if (vdir / "secim.json").exists() else {}
    ids = {i for k, v in sel.items() if not k.startswith("_") and isinstance(v, list) for i in v}
    files = [f for f in (vdir / "klipler").glob("*") if f.suffix.lower() in (".mp4", ".jpg", ".jpeg", ".png")
             and "_preview" not in f.name and any(f.name.startswith(i) for i in ids)]
    cache = {}
    scored = []
    for f in files:
        if f.suffix.lower() != ".mp4":
            continue
        try:
            scored.append((colour_score(f, cache), f))
        except Exception:
            continue
    scored = [x for x in scored if x[0] >= 0]
    if not scored:
        return None, 0.0
    f = max(scored, key=lambda x: x[0])[1]
    return f, round(duration(f) / 2, 1)


def dark_border(frame):
    """True when the picture's edges are dark (a sun, a planet, a nebula on black space): the subject can be cut out."""
    import numpy as np
    a = np.asarray(frame.convert("L"), dtype=np.float32)
    h, w = a.shape
    edge = np.concatenate([a[: h // 12].ravel(), a[-h // 12:].ravel(), a[:, : w // 16].ravel(), a[:, -w // 16:].ravel()])
    return float(edge.mean()) < 25


def make_cover(vdir, fields, topic, log):
    from uretici import kapak
    words = fields.get("kapak") or topic
    words = "|".join(x.strip() for x in words.split("/") if x.strip())
    if sum(len(x.split()) for x in words.split("|")) > 3:
        words = "|".join(words.replace("|", " ").split()[:3])
        log(f"kapak: yazı 3 kelimeye kısaltıldı: {words}")
    clip, at = None, 0.0
    if fields.get("kapak_klip"):
        name, _, sec = fields["kapak_klip"].partition("@")
        clip = vdir / "klipler" / name.strip()
        at = float(sec.strip() or 0)
        if not clip.exists():
            log(f"kapak: {clip.name} bulunamadı, en çarpıcı klip seçiliyor")
            clip = None
    if clip is None:
        clip, at = best_cover_clip(vdir)
    if clip is None:
        log("kapak: uygun klip bulunamadı, kapak yapılmadı")
        return None
    cut = "dark" if dark_border(kapak.grab(clip, at)) else "none"
    out = kapak.make(clip, at, words, vdir / "kapak_1920x1080.jpg", cut=cut,
                     subject_h=1.0 if cut == "dark" else 1.12, subject_x=0.71 if cut == "dark" else 0.62)
    log(f"kapak: {out.name}  ({clip.name} @ {at}s, '{words}', {'özne kesildi' if cut == 'dark' else 'tüm kare'})")
    return out


def tr_lower(s):
    return s.replace("I", "ı").replace("İ", "i").lower()


def tr_title(s):
    """'GÖKYÜZÜNDEKİ IŞIKLAR' -> 'Gökyüzündeki Işıklar' (str.title does not know Turkish I/İ)."""
    return " ".join(w[:1] + tr_lower(w[1:]) for w in s.split())


def default_title(first_line, category):
    topic = tr_title(first_line.split(":")[0].strip()) if first_line else "Derin Zaman"
    rest = tr_title(first_line.split(":", 1)[1].strip()) if ":" in first_line else ""
    kind = {"sleep_space": "Uzay", "nature": "Doğa", "egypt": "Tarih"}.get(category, "Belgesel")
    return f"{topic}: {rest} | Derin Uyku İçin Rahatlatıcı {kind} Anlatımı 🌙" if rest else \
        f"{topic} | Derin Uyku İçin Rahatlatıcı {kind} Anlatımı 🌙"


def mmss(sec):
    sec = int(round(sec))
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def compact_credits(lines):
    """'• title - author, CC BY 2.0 (commons.wikimedia.org/wiki/File:...)' lines -> one line per author and
    licence ('• David Berkowitz: Luxor Temple at Night (18 görsel), CC BY 2.0, Wikimedia Commons'). Thirty
    Commons photos took 6000 of the 5000 characters YouTube allows (Firavun, 21 Oct); title, author, source
    and licence are all still named. Lines in another form are kept as they are."""
    groups, other = {}, []
    for line in lines:
        s = line[1:].strip()
        k = s.rfind(" (commons.wikimedia.org")
        rest = s[:k] if k > 0 and s.endswith(")") else ""
        if ", " not in rest or " - " not in rest.rsplit(", ", 1)[0]:
            other.append(line)
            continue
        ta, lic = rest.rsplit(", ", 1)
        title, author = ta.rsplit(" - ", 1)
        title = re.sub(r"\s*\(\d+\)\s*$|\s*\(\d+\)(?=\s*-)", "", title).strip()   # Flickr numbers
        groups.setdefault((author.strip(), lic.strip()), []).append(title)
    out = []
    for (author, lic), titles in groups.items():
        names = list(dict.fromkeys(titles))
        shown = "; ".join(names[:3]) + ("; ..." if len(names) > 3 else "")
        count = f" ({len(titles)} görsel)" if len(titles) > 1 else ""
        out.append(f"• {author}: {shown}{count}, {lic}, Wikimedia Commons")
    return out + other


def write_upload_guide(vdir, stem, fields, sections, settings, first_line, log):
    from uretici.ortak import duration
    category = settings.get("category", "")
    video = vdir / f"{stem}.mp4"
    title = fields.get("baslik") or default_title(first_line, category)
    hook = fields.get("giris") or (sections[0]["text"].split("\n\n")[0].strip() + " 🌙" if sections else "")
    gen = vdir / f"{stem}_youtube_aciklama.txt"
    chapters, credits = [], []
    if gen.exists():
        txt = gen.read_text(encoding="utf-8")
        chapters = re.findall(r"^\d+:\d\d(?::\d\d)? .+$", txt, re.M)
        if "Kaynaklar:" in txt:
            credits = ["Kaynaklar:"] + compact_credits(
                [l for l in txt.split("Kaynaklar:", 1)[1].splitlines() if l.startswith("•")])
    # the topic hashtag: "Güneş Sistemi Hakkında 100 Sakin Bilgi | ..." -> #güneşsistemi (not the whole title)
    topic = re.split(r"[:|]", first_line)[0].strip()
    topic = re.split(r"\s+(?:hakkında|\d+)\b", topic, maxsplit=1, flags=re.I)[0]
    topic = tr_lower(topic).replace(" ", "").replace("'", "")
    tags_line = f"#uyku #derinuyku #{ {'sleep_space': 'uzay', 'egypt': 'tarih'}.get(category, 'doğa') } #{topic} #rahatlatıcı"
    # our own comment question replaces the default one (both together repeated "nereden dinliyorsunuz", 6 Nov)
    question = fields.get("yorum") or "Bu geceyi nereden dinliyorsunuz? Bir sonraki yolculuk nereye olsun? 🌙"
    used_ai = any(p.name.startswith("ai_") for p in (vdir / "klipler").glob("*")) if (vdir / "klipler").exists() else category == "egypt"
    desc = [hook, "", "🕰️ Bölümler", *chapters, "",
            "🎧 Kulaklıkla, düşük seste dinlemenizi öneririz.",
            "🔔 Yeni uyku yolculukları için abone olabilirsiniz.",
            f"💬 Yorumlarda buluşalım: {question}", "",
            "Videoda kullanılan bilgiler genel ve basitleştirilmiş bir anlatımdır.",
            "Seslendirme yapay zekâ sesiyle yapılmıştır."
        + (" Bazı görseller yapay zekâ ile üretilmiş canlandırmalardır." if used_ai else ""), "", tags_line, "", *credits]
    desc_txt = "\n".join(desc).strip()
    if len(desc_txt) > 5000:
        log(f"UYARI: açıklama {len(desc_txt)} karakter (YouTube sınırı 5000)")
    shorts_txt = vdir / "shorts" / "shorts_metinleri.txt"
    shorts = []
    if shorts_txt.exists():
        for name, t in re.findall(r"=== (short_\d+)\.mp4 ===\s*\nBaşlık\s*:\s*(.+)", shorts_txt.read_text(encoding="utf-8")):
            shorts.append(f"{name}  {t.strip()}")
    length = mmss(duration(video)) if video.exists() else "?"
    has_cover = (vdir / "kapak_1920x1080.jpg").exists()
    lines = [
        "=" * 69, f" {first_line.split(':')[0].strip()} - YÜKLEME REHBERİ  (paket_yap ile otomatik hazırlandı)", "=" * 69, "",
        f"Video dosyası : videolar\\{stem}\\{stem}.mp4  ({length})", "",
        "BAŞLIK", title, "",
        f"AÇIKLAMA ({len(desc_txt)} karakter - YouTube sınırı 5000) - aşağıdaki çizgiye kadar kopyala",
        "-" * 69, desc_txt, "-" * 69, "",
        "ETİKETLER (virgüllerle olduğu gibi yapıştır)",
        fields.get("etiketler") or TAGS.get(category, TAGS["sleep_space"]), "",
        "AYARLAR",
        "Kapak görseli      : " + ('kapak_1920x1080.jpg (bu klasörde; "Küçük resim > Dosya yükle")' if has_cover
                                   else "(yapılamadı - kapak_yap.bat ile yap)"),
        f"Oynatma listesi    : \"{fields.get('liste') or LISTS.get(category, 'Derin Zaman')}\"",
        "Kitle              : Hayır, çocuklar için yapılmadı",
        "Değiştirilmiş içerik: Evet (gerçekçi yapay zekâ görüntüleri var)",
        "Kategori           : Eğitim     Dil: Türkçe",
        "Bitiş ekranı       : \"Abone ol\" + bir önceki video",
        f"Sabitlenmiş yorum  : \"{question}\"", "",
        "SHORTS (shorts\\ klasörü; başlık ve açıklamalar shorts\\shorts_metinleri.txt içinde)",
        *(shorts or ["(Shorts yapılamadı - shorts_yap.bat ile yap)"]),
        "Her Short'ta \"İlgili video\" = bu uzun video. Önce uzun videoyu yükle; Shorts'ları günde bir tane yayınla.",
    ]
    (vdir / "YUKLEME.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"YUKLEME.txt yazıldı (açıklama {len(desc_txt)} karakter)")


def main():
    ap = argparse.ArgumentParser(description="Metinden yüklemeye hazır paket: ses, görüntü, montaj, Shorts, kapak, YUKLEME.txt")
    ap.add_argument("--script", required=True)
    ap.add_argument("--onay", action="store_true", help="klipler için onay sayfasını aç")
    ap.add_argument("--yeniden", action="store_true", help="biten adımları da baştan yap")
    a, extra = ap.parse_known_args()
    script = Path(a.script)
    if not script.is_absolute():
        script = (Path.cwd() / script) if (Path.cwd() / script).exists() else ROOT / script
    if not script.exists():
        sys.exit(f"Metin bulunamadı: {a.script}")
    stem = script.stem
    vdir = VIDEOS / stem
    vdir.mkdir(parents=True, exist_ok=True)
    logfile = vdir / "paket_log.txt"
    log = Log(logfile)
    state_f = vdir / "paket_durum.json"
    state = {} if a.yeniden or not state_f.exists() else json.loads(state_f.read_text(encoding="utf-8"))
    h = file_hash(script)
    if state.get("metin") == file_hash(script, skip_paket=False):     # saved before PAKET lines were left out
        state["metin"] = h
    if state.get("metin") != h:                     # the script changed: everything again
        state = {"metin": h}
    fields = paket_fields(script)
    sections, settings, first_line = script_info(script)
    log(f"PAKET: {script.name}  ({len(sections)} bölüm, {'onaylı' if a.onay else 'otomatik'})")

    py = sys.executable
    steps = [
        ("ses", "Seslendirme", [py, str(ROOT / "make_video.py"), "--script", str(script), "--stage", "voice", *extra]),
        ("goruntu", "Görüntü seçimi",
         [py, str(ROOT / ("onayli_video.py" if a.onay else "make_video.py")), "--script", str(script),
          "--stage", "footage", "--preview-first", *extra]),     # small copies first, 4K only for the chosen
        ("montaj", "Montaj", [py, str(ROOT / "make_video.py"), "--script", str(script), "--stage", "assemble", *extra]),
    ]
    shorts_cmd = [py, "-m", "uretici.shorts", "--script", str(script)]
    if fields["shorts"]:
        shorts_cmd += ["--from", "|".join(s for s, _ in fields["shorts"])]
        if all(t for _, t in fields["shorts"]):
            shorts_cmd += ["--titles", "|".join(t for _, t in fields["shorts"])]
    steps.append(("shorts", "Shorts", shorts_cmd))

    t0 = time.time()
    for key, name, cmd in steps:
        if state.get(key):
            log(f"{name}: daha önce bitti, atlanıyor")
            continue
        if not run_step(name, cmd, log, logfile):
            log(f"DURDU: '{name}' {TRIES} denemede de olmadı. Ayrıntı: {logfile}\n"
                f"Sorun giderilince aynı komutu yeniden çalıştır; biten adımlar atlanır.")
            sys.exit(1)
        state[key] = time.strftime("%Y-%m-%d %H:%M")
        state_f.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")

    try:
        make_cover(vdir, fields, first_line.split(":")[0].strip(), log)
    except Exception as e:
        log(f"kapak: HATA {e} - kapak_yap.bat ile elle yapılabilir")
    write_upload_guide(vdir, stem, fields, sections, settings, first_line, log)
    log(f"PAKET HAZIR ({(time.time() - t0) / 60:.0f} dk): {vdir}\n"
        f"    Yüklemeden önce: videoya hızlıca göz at, kapak ve Shorts'lara bak, YUKLEME.txt'yi aç.")


if __name__ == "__main__":
    main()
