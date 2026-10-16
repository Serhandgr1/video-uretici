r"""Short videos made from their OWN short script (kisalar/<name>.txt), not cut from a long video.

Every [SECTION] is one sentence with its own pictures; the first section is the question (shown big in the
middle of the screen), the rest get small one-line captions at the bottom with key words in yellow.
Full-screen vertical picture, a cut with every sentence, no pauses, a lively voice.

  1. seslendir.bat kisalar\kisa_ahududu.txt          (voice - the script's [SETTINGS] make it quick and lively)
  2. goruntu_bul.bat kisalar\kisa_ahududu.txt        (pictures per sentence, approval page)
  3. kisa_yap.bat kisalar\kisa_ahududu.txt           (this file: the vertical Short)

Key words in yellow: [SETTINGS | vurgu: ahududu, molekül, rom] (plus numbers)."""
import argparse
import json
import math
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from .metin import SETTINGS, parse_script
from .ortak import HERE, IMG_EXT, duration, fetch_part, keep_awake, norm, run, venc
from .shorts import FG_H, FG_Y, SANS_B, SANS_BLACK, align, font, header_layer, key_of, section_words, shadow_text, wrap

W, H = 1080, 1920
VIDEOS = HERE / "videolar"
YELLOW = (255, 214, 40)
CAP_Y = int(H * 0.80)


def find_file(cid, vdir, meta):
    """The best local file for a chosen clip id; a small preview copy is swapped for the full-size part."""
    work = HERE / "work" / "footage"
    hits = [f for d in (work, vdir / "klipler") if d.exists() for pat in (cid + "_*", cid + ".*")
            for f in d.glob(pat) if not f.name.endswith(".part") and ".tmp." not in f.name]
    full = [f for f in hits if "_preview" not in f.name]
    if full:
        return max(full, key=lambda f: f.stat().st_size)
    prev = next((f for f in hits if "_preview" in f.name), None)
    m = meta.get(str(prev)) or next((v for k, v in meta.items() if Path(k).name.startswith(cid)), {}) if prev else {}
    url = (m or {}).get("full_url")
    if prev and url:
        got = fetch_part(url, work / f"{cid}_full.mp4", duration(prev))
        if got and got.exists():
            return got
    return prev


def section_clips(vdir, sections):
    """{section number: [files]} from the approval / search choice (secim.json, else bolumler.json)."""
    sel = json.loads((vdir / "secim.json").read_text(encoding="utf-8")) if (vdir / "secim.json").exists() else {}
    res = json.loads((vdir / "bolumler.json").read_text(encoding="utf-8")) if (vdir / "bolumler.json").exists() else {}
    meta = {k: v for r in res.values() if isinstance(r, dict) for k, v in r.get("meta", {}).items()}
    out = {}
    for s in sections:
        ids = sel.get(s["id"]) or [re.sub(r"_(preview|cut|\d+)$", "", Path(c).stem) if not Path(c).stem.startswith("pixabay_")
                                   else "_".join(Path(c).stem.split("_")[:2]) for c in res.get(s["id"], {}).get("clips", [])]
        files = [f for f in (find_file(i, vdir, meta) for i in ids) if f]
        out[s["num"]] = files
    return out


def local_pool():
    """Pictures already on this computer (earlier downloads, clips of finished videos), full size only."""
    blocked = [l.split("#")[0].strip().lower() for l in (HERE / "blocklist.txt").read_text(encoding="utf-8").splitlines()
               if l.split("#")[0].strip()] if (HERE / "blocklist.txt").exists() else []
    seen, out = set(), []
    for d in [HERE / "work" / "footage", *sorted(VIDEOS.glob("*/klipler")), *sorted((HERE / "kutuphane").glob("*"))]:
        if not d.is_dir():
            continue
        for f in d.iterdir():
            if f.suffix.lower() not in {".mp4", ".jpg", ".jpeg", ".png"} or "_preview" in f.name or ".tmp." in f.name \
                    or f.name.startswith("prep_") or f.name.endswith(".part"):
                continue
            cid = "_".join(f.stem.split("_")[:2]) if f.stem.startswith("pixabay_") else f.stem
            if cid in seen or any(b in f.name.lower() for b in blocked):
                continue
            seen.add(cid)
            out.append(f)
    return out


def local_pick(sections, vdir):
    """For every sentence the best matching picture from the local pool (CLIP: picture vs the sentence's search
    words). Seconds instead of minutes of searching; each picture used once."""
    import numpy as np
    from .analiz import Style
    st = Style()
    cache_f = HERE / "work" / "kisa_vektor.json"
    cache = json.loads(cache_f.read_text(encoding="utf-8")) if cache_f.exists() else {}
    tmp = HERE / "work" / "kisa_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    pool, vecs = [], []
    for f in local_pool():
        key = f"{f.name}|{f.stat().st_size}"
        if key not in cache:
            img = f
            if f.suffix.lower() == ".mp4":
                img = tmp / "v.jpg"
                run(["ffmpeg", "-y", "-ss", f"{duration(f) * 0.4:.2f}", "-i", str(f), "-frames:v", "1",
                     "-vf", "scale=448:-2", str(img)])
            try:
                cache[key] = [round(float(x), 5) for x in st.embed(img)]
            except Exception:
                continue
        pool.append(f)
        vecs.append(cache[key])
    cache_f.write_text(json.dumps(cache), encoding="utf-8")
    m = np.array(vecs, np.float32)
    out, used = {}, set()
    for s in sections:
        prompts = [f"a photo of {q}" for q in (s.get("queries") or [s["title"]])]
        t = st.texts(prompts).mean(axis=0)
        t /= np.linalg.norm(t)
        order = np.argsort(-(m @ t))
        pick = [pool[i] for i in order if pool[i] not in used][:3]
        used.add(pick[0])
        out[s["num"]] = pick
        print(f"  [{s['num']}] {pick[0].name}")
    return out


def is_key(word, keys):
    k = key_of(word)
    return bool(re.search(r"\d", word)) or any(k.startswith(x) for x in keys if len(x) >= 3)


def question_layer(text):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = font(SANS_BLACK, 92)
    lines = wrap(text, f, W - 150, d)
    while len(lines) > 5 and f.size > 60:
        f = font(SANS_BLACK, f.size - 6)
        lines = wrap(text, f, W - 150, d)
    step = int(f.size * 1.2)
    y = H / 2 - step * (len(lines) - 1) / 2
    for i, ln in enumerate(lines):
        shadow_text(img, (W / 2, y), ln, f, YELLOW if i == len(lines) - 1 else (255, 255, 255), stroke=5)
        y += step
    return img


def caption_layer(words, keys):
    """One small line at the bottom, key words in yellow."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = font(SANS_B, 58)
    texts = [w for w in words]
    space = d.textlength(" ", font=f)
    widths = [d.textlength(t, font=f) for t in texts]
    total = sum(widths) + space * (len(texts) - 1)
    if total > W - 120:
        f = font(SANS_B, int(58 * (W - 120) / total))
        space = d.textlength(" ", font=f)
        widths = [d.textlength(t, font=f) for t in texts]
        total = sum(widths) + space * (len(texts) - 1)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((W / 2, CAP_Y), " ".join(texts), font=f, fill=(0, 0, 0, 180), anchor="mm",
                            stroke_width=10, stroke_fill=(0, 0, 0, 180))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)))
    x = (W - total) / 2
    for t, wd in zip(texts, widths):
        d.text((x, CAP_Y), t, font=f, fill=YELLOW if is_key(t, keys) else (255, 255, 255), anchor="lm",
               stroke_width=5, stroke_fill=(0, 0, 0))
        x += wd + space
    return img


def chunks_of(words, longest=24):
    """Script words with times -> caption lines of a few words."""
    out, cur = [], []
    for w in words:
        if cur and len(" ".join(x[0] for x in cur + [w])) > longest:
            out.append(cur)
            cur = []
        cur.append(w)
        if re.search(r"[.!?;:,]$", w[0]) and len(cur) >= 2:
            out.append(cur)
            cur = []
    if cur:
        if out and len(cur) == 1:
            out[-1] = out[-1] + cur
        else:
            out.append(cur)
    return out


def segment(src, dst, length, still):
    """The channel's band style (like shorts_yap.bat): the picture in a band in the middle, the same picture
    blurred and darker behind it, filling the vertical frame. A photo moves with a slow zoom."""
    frames = int(round(length * 30))
    band = (f"split[x][y];[x]scale=-2:{H},crop={W}:{H},gblur=sigma=28,eq=brightness=-0.18:saturation=0.8[bg];"
            f"[y]scale=-2:{FG_H},crop={W}:{FG_H}[fg];[bg][fg]overlay=0:{FG_Y},setsar=1,format=yuv420p")
    if still:
        run(["ffmpeg", "-y", "-loop", "1", "-i", str(src), "-filter_complex",
             f"[0:v]scale=3840:2160:force_original_aspect_ratio=increase,crop=3840:2160,"
             f"zoompan=z='1+0.08*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1920x1080:fps=30,"
             + band, "-frames:v", str(frames), "-an", *venc(18), str(dst)])
        return
    d = duration(src)
    ss = max(0.0, min(d * 0.25, d - length - 0.2))
    run(["ffmpeg", "-y", "-ss", f"{ss:.2f}", "-i", str(src), "-filter_complex", "[0:v]fps=30," + band,
         "-frames:v", str(frames), "-an", *venc(18), str(dst)])


# Background music: CC0 only (public domain - no credit line needed in a Short's description)
CC0_MUSIC = ["fsmusic_701545.mp3", "fsmusic_854842.mp3", "fsmusic_417884.mp3", "fsmusic_677438.mp3",
             "fsmusic_686838.mp3"]
MUSIC_DB = -22.0        # music this many dB under the voice (soft bed, the voice stays clear)


def pick_music(name):
    """[SETTINGS | muzik: file or 'yok'] or one of the CC0 tracks (the same script always gets the same one)."""
    choice = str(SETTINGS.get("muzik", "")).strip()
    if choice.lower() in ("yok", "none", "no"):
        return None
    mdir = HERE / "work" / "music"
    for c in ([Path(choice), mdir / choice] if choice else []):
        if c.exists():
            return c
    pool = [mdir / f for f in CC0_MUSIC if (mdir / f).exists()]
    return pool[sum(map(ord, name)) % len(pool)] if pool else None


SHOT_MIN = 6.0         # a picture stays at least this long (one per sentence was far too fast)


def own_voice(script, vdir):
    """Your own recording, if there is one: kisalar/<name>.m4a/.mp3/.wav (or [SETTINGS | ses: file]).
    Used as it is; only the parts listed in 'kes:' are cut out."""
    script = Path(script)
    named = str(SETTINGS.get("ses", "")).strip()
    cands = ([script.parent / named, Path(named)] if named else []) +         [script.with_suffix(x) for x in (".m4a", ".mp3", ".wav", ".aac", ".ogg", ".opus")]
    rec = next((c for c in cands if c.exists() and c.is_file()), None)
    if not rec:
        return None
    out = vdir / "ses_tek.wav"
    # parts to throw away (a sentence read twice, a slip): [SETTINGS | kes: 9.3-12.7, 22.2-28.4] in seconds
    cuts = [tuple(float(x) for x in c.split("-")) for c in str(SETTINGS.get("kes", "")).replace(" ", "").split(",")
            if re.fullmatch(r"[\d.]+-[\d.]+", c)]
    # your recording as it is: only the parts you read twice are cut out (no filters - cleaning made a good
    # recording sound distant and amateur); the cut joins get 15 ms fades so they do not click
    keep, t = [], 0.0
    for a_, b in sorted(cuts):
        keep.append((t, a_))
        t = b
    keep.append((t, duration(rec)))
    parts = "".join(f"[0:a]atrim={a_:.3f}:{b:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.015,"
                    f"afade=t=out:st={max(0.0, b - a_ - 0.015):.3f}:d=0.015[p{k}];" for k, (a_, b) in enumerate(keep))
    run(["ffmpeg", "-y", "-i", str(rec), "-filter_complex",
         parts + "".join(f"[p{k}]" for k in range(len(keep))) + f"concat=n={len(keep)}:v=0:a=1,"
         # the silence before the first and after the last word is cut (leaving 0.1 s); nothing else is touched
         "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.1,areverse,"
         "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.1,areverse,aresample=48000[a]",
         "-map", "[a]", "-ac", "1", str(out)])
    print(f"  voice: your recording {rec.name}")
    return out


def one_voice(sections, vdir):
    """The whole script read in ONE go (natural flow between sentences; reading sentence by sentence and gluing
    them sounded chopped). -> wav, loudness-normalised."""
    from types import SimpleNamespace
    from xml.sax.saxutils import escape
    from .ses import azure_tts
    from .ortak import short_hash
    a = SimpleNamespace(voice=SETTINGS.get("voice", "it-IT-GiuseppeMultilingualNeural"), voice_lang="tr-TR",
                        rate=SETTINGS.get("rate", "+8%"), pitch=SETTINGS.get("pitch", "+0Hz"))
    body = "".join(escape(" ".join(s["text"].split())) + ('<break time="300ms"/>' if s["num"] == 1 else " ") for s in sections)
    raw = vdir / f"ses_tek_{short_hash(body, a.rate, a.pitch)}.wav"
    if not raw.exists():
        azure_tts(body, raw, a)
    out = vdir / "ses_tek.wav"
    trim = "silenceremove=start_periods=1:start_threshold=-50dB"
    run(["ffmpeg", "-y", "-i", str(raw), "-af", f"{trim},areverse,{trim},areverse,highpass=f=70,"
         "loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000", "-ac", "1", str(out)])
    return out


def make(script):
    sections = parse_script(script)
    vdir = VIDEOS / Path(script).stem
    vdir.mkdir(parents=True, exist_ok=True)
    keys = [key_of(x) for x in str(SETTINGS.get("vurgu", "")).split(",") if x.strip()]
    tmp = HERE / "work" / "kisa_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    wav = own_voice(script, vdir) or one_voice(sections, vdir)
    total = duration(wav) + 0.3
    cache_f = vdir / "kelimeler.json"
    cache = json.loads(cache_f.read_text(encoding="utf-8")) if cache_f.exists() else {}
    words = [w for s in sections for w in s["text"].split()]
    owner = [s["num"] for s in sections for _ in s["text"].split()]
    heard = section_words(wav, "small", cache)
    cache_f.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    times = align(words, heard) or [(total * i / len(words), total * (i + 1) / len(words)) for i in range(len(words))]
    start = {}
    for (a_, _), n in zip(times, owner):
        start.setdefault(n, a_)
    end = {n: max(b for (_, b), m in zip(times, owner) if m == n) for n in start}

    # shots: the question alone, then sentences grouped until the shot is at least SHOT_MIN seconds
    shots, cur = [[1]], []
    for s in sections[1:]:
        cur.append(s["num"])
        if end[cur[-1]] - start[cur[0]] >= SHOT_MIN:
            shots.append(cur)
            cur = []
    if cur:
        if len(shots) > 1 and end[cur[-1]] - start[cur[0]] < SHOT_MIN * 0.6:
            shots[-1] += cur
        else:
            shots.append(cur)
    bounds = [0.0] + [start[g[0]] - 0.05 for g in shots[1:]] + [total]
    by_num = {s["num"]: s for s in sections}
    shot_sections = [dict(by_num[g[0]], queries=[q for n in g for q in by_num[n].get("queries", [])], num=k + 1)
                     for k, g in enumerate(shots)]
    # pictures you name yourself, one per shot: [SETTINGS | gorseller: file1; file2; ...] (a file name in
    # work/footage or the video's clips, or a path); an empty place = chosen automatically
    named = [x.strip() for x in str(SETTINGS.get("gorseller", "")).split(";")]
    named = [next((c for c in (Path(n), HERE / "work" / "footage" / n, vdir / "klipler" / n) if n and c.exists()), None)
             for n in named]
    chosen = section_clips(vdir, sections) if (vdir / "secim.json").exists() else {}
    clips = ({k + 1: chosen.get(g[0], []) for k, g in enumerate(shots)}
             if chosen and all(chosen.get(g[0]) for g in shots) else local_pick(shot_sections, vdir))

    overlays = []
    # the big question stays only while the question itself is spoken (up to the first '?');
    # the rest of the first section gets normal captions
    first = sections[0]["text"].split()
    q_words = next((i + 1 for i, w in enumerate(first) if w.endswith("?")), len(first))
    q_end = times[q_words - 1][1] + 0.15
    overlays.append((question_layer(str(SETTINGS.get("soru", "")).strip() or " ".join(first[:q_words])), 0.0,
                     q_end if q_words < len(first) else start.get(2, q_end) - 0.02))
    timed = [(w, a_, b) for w, (a_, b) in zip(words[q_words:], times[q_words:])]
    chs = chunks_of(timed)
    for i, ch in enumerate(chs):                       # a line stays until the next one starts (never two at once)
        nxt = chs[i + 1][0][1] if i + 1 < len(chs) else total
        overlays.append((caption_layer([w for w, _, _ in ch], keys), ch[0][1], min(ch[-1][2] + 0.25, nxt) - 0.01))

    # channel name and title on top all the time; question and captions switched on and off with exact times.
    # Done shot by shot (a few layers at a time): all layers in one command ran out of memory.
    header = header_layer(str(SETTINGS.get("kanal", "Derin Zaman")),
                          str(SETTINGS.get("baslik", "")).strip() or sections[0]["text"])
    hdr = tmp / "header.png"
    header.save(hdr)
    pngs = []
    for k, (img, a_, b) in enumerate(overlays):
        pth = tmp / f"ov_{k:03d}.png"
        img.save(pth)
        pngs.append((pth, a_, b))
    pieces = []
    for k in range(len(shots)):
        t0, t1 = bounds[k], bounds[k + 1]
        length = t1 - t0
        src = named[k] if k < len(named) and named[k] else clips[k + 1][0]
        raw = tmp / f"raw_{k:02d}.mp4"
        segment(src, raw, length, src.suffix.lower() in IMG_EXT)
        mine = [(pth, max(0.0, a_ - t0), min(length, b - t0)) for pth, a_, b in pngs if a_ < t1 and b > t0]
        ins = ["-i", str(raw), "-loop", "1", "-framerate", "30", "-t", f"{length:.3f}", "-i", str(hdr)]
        graph, last = ["[1:v]format=rgba[hd];[0:v][hd]overlay=0:0[l0]"], "l0"
        for j, (pth, a_, b) in enumerate(mine):
            ins += ["-loop", "1", "-framerate", "30", "-t", f"{length:.3f}", "-i", str(pth)]
            graph.append(f"[{j + 2}:v]format=rgba[o{j}];[{last}][o{j}]overlay=0:0:"
                         f"enable='between(t,{a_:.3f},{b:.3f})'[l{j + 1}]")
            last = f"l{j + 1}"
        graph.append(f"[{last}]format=yuv420p[v]")
        seg = tmp / f"seg_{k:02d}.mp4"
        run(["ffmpeg", "-y", *ins, "-filter_complex", ";".join(graph), "-map", "[v]",
             "-frames:v", str(int(round(length * 30))), "-r", "30", "-an", *venc(18), str(seg)])
        pieces.append(seg)
    (tmp / "segs.txt").write_text("\n".join(f"file '{p.as_posix()}'" for p in pieces), encoding="utf-8")

    out = vdir / f"{Path(script).stem}.mp4"
    music = pick_music(Path(script).stem)
    from .muzik import measure_lufs
    m_lufs = measure_lufs(["-i", str(wav)], [])           # music sits MUSIC_DB under the voice as it really is
    voice_i = float(m_lufs["input_i"]) if m_lufs else -16.0
    m_in = ["-stream_loop", "-1", "-i", str(music)] if music else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono"]
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "segs.txt"), "-i", str(wav), *m_in,
         "-filter_complex",
         f"[2:a]aresample=48000,aformat=channel_layouts=mono,loudnorm=I={max(-50.0, voice_i + MUSIC_DB):.0f}:LRA=7,"
         f"afade=t=in:d=0.6,atrim=0:{total:.3f}[m];"
         f"[1:a]apad,atrim=0:{total:.3f}[vo];[vo][m]amix=inputs=2:normalize=0:duration=first,"
         f"afade=t=out:st={max(0.0, total - 0.6):.3f}:d=0.6[a]",
         "-map", "0:v", "-map", "[a]", "-t", f"{total:.3f}", "-r", "30", *venc(18), "-c:a", "aac", "-b:a", "192k",
         "-ac", "2", "-movflags", "+faststart", str(out)])
    for p in tmp.glob("*"):
        p.unlink(missing_ok=True)
    write_upload_text(script, sections, vdir, total)
    print(f"Short: {out}  ({total:.1f} s)")
    print(f"  title and description: {vdir / 'yukleme_metni.txt'}")
    return out


def write_upload_text(script, sections, vdir, total):
    """yukleme_metni.txt: title (the question, or [SETTINGS | baslik: ...]), description, hashtags."""
    question = " ".join(sections[0]["text"].split())
    title = str(SETTINGS.get("baslik", "")).strip() or question
    if len(title) > 95:
        title = title[:93].rsplit(" ", 1)[0] + "…"
    answer = " ".join(" ".join(s["text"].split()) for s in sections[1:3])
    tags = str(SETTINGS.get("etiketler", "")).strip() or "#uzay #evren #bilim #astronomi"
    lines = [
        f"BAŞLIK  : {title} #shorts",
        "",
        "AÇIKLAMA:",
        question,
        answer,
        "",
        "Uykudan önce dinlenecek sakin uzay yolculukları kanalımızda. 🌙",
        "Yorumlarda buluşalım: Sizce uzayın en şaşırtıcı sırrı hangisi?",
        "",
        f"#shorts {tags} #derinzaman",
        "",
        "ETİKETLER (Studio > Daha fazla göster > Etiketler; virgüllerle olduğu gibi yapıştır):",
        str(SETTINGS.get("tags", "")).strip() or ", ".join(
            [x.strip() for x in str(SETTINGS.get("vurgu", "")).split(",") if x.strip()]
            + ["uzay", "uzay bilgileri", "ilginç bilgiler", "bilim", "astronomi", "evren", "shorts", "derin zaman"]),
        "",
        f"Süre    : {total:.0f} sn",
        "İlgili video: yüklerken 'İlgili video' alanında konuyla ilgili uzun videomuzu seç.",
    ]
    (vdir / "yukleme_metni.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="Kendi kısa metninden dikey Short yapar")
    ap.add_argument("--script", required=True)
    a = ap.parse_args()
    keep_awake()
    from .ortak import GPU
    GPU[0] = False                              # the AMD encoder is off by default (driver crashes)
    make(a.script)


if __name__ == "__main__":
    main()
