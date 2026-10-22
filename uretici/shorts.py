"""Shorts from a finished video: the most striking sentences, vertical 1080x1920, word-by-word captions.

  shorts_yap.bat metin.txt                 -> 4 Shorts in videolar/<name>/shorts/
  shorts_yap.bat metin.txt --count 6
  shorts_yap.bat metin.txt --pick 2,5,9    -> exactly these candidates (numbers from shorts/adaylar.txt)

How it works:
  1. Whisper listens to each section's voice with word times; the words are matched to the script, so the
     captions show the script's spelling (not what Whisper thought it heard). Kept in shorts/kelimeler.json.
  2. Every sentence gets a 'hook' score (numbers, comparisons, surprising facts +; breathing / relaxing
     instructions -). A Short starts with a hook sentence and goes on to the end of a sentence, 20-55 s.
  3. Pauses longer than 0.6 s are shortened (sleep narration is slow; a Short must not stand still).
  4. Picture: the video in the middle, a blurred copy of it behind; channel name and chapter at the top,
     captions below the picture (current word in gold), 'full journey on the channel' at the end. All text
     stays clear of the parts YouTube covers with its buttons (bottom and right).
"""
import argparse
import difflib
import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .metin import SETTINGS, parse_script
from .ortak import GPU, HERE, IMG_EXT, duration, keep_awake, norm, run, venc
from .ses import sentences, whisper

W, H = 1080, 1920
FG_Y, FG_H = 520, 860            # the video band in the middle
CAP_Y = 1470                     # centre of the caption line (below the video, above YouTube's buttons)
GOLD = (255, 211, 107)
FONTS = "C:/Windows/Fonts/"
MAX_GAP, KEEP_GAP = 0.6, 0.35    # pauses longer than MAX_GAP are cut down to KEEP_GAP

HOOK_PLUS = [
    (r"\b(milyon|milyar|bin|yüz binlerce|on binlerce|binlerce|milyonlarca|milyarlarca)\b", 3),
    (r"\b(sığar\w*|sığabil\w*|sığdır\w*|kat daha|kadar büyük|daha büyük|daha uzak|daha sıcak|en büyük|en uzak|en sıcak|en güçlü)", 2),   # no \b: Turkish endings (büyüktü)
    (r"\b(derece|kilometre|yıl önce|dakikada|saniyede|günde|yaşında)\b", 2),
    (r"\ben (eski|yaşlı|büyük|uzun|yüksek|derin|başarılı|güçlü|sıcak|soğuk|uzak|küçük|parlak|hızlı|nadir)\w*", 2),
    (r"\b(sır\w*|tuhaf|garip|şaşırtıcı|muazzam|dev|mucize\w*|hâlâ|bile|aslında|tesadüf\w*|kimse)\b", 1),
    (r"\b(ilk kez|tek bir|hiçbir zaman|asla)\b", 1),
]
HOOK_MINUS = [
    r"\b(nefes\w*|gözleriniz\w*|gevşe\w*|bedeniniz\w*|omuz\w*|rahat\w*|uyku\w*|uyu\w*|dinlen\w*)\b",
    r"\b(hoş geldiniz|teşekkür|iyi geceler|abone|hayal edin|düşünün|hissedin|bırakın|kapatın)\b",
    r"\b(siz de|sizin de|kendinizi)\b",
]
# a Short must not start in the middle of a thought ('Its waves ...', 'But ...', 'As if ...')
NEEDS_CONTEXT = (r"^(onun|onların|onlar|onu|ona|o |bu |bunlar|bunu|bunun|şu |ama|fakat|ancak|yani|ve |içinde|"
                 r"orada|burada|sanki|çünkü|böylece|sonra|hepsi|bazıları|zamanın içinde)")
NEEDS_RX = re.compile(norm(NEEDS_CONTEXT))     # the text is compared after norm() (ı -> i), so the words too


def font(names, size):
    for n in names:
        try:
            return ImageFont.truetype(FONTS + n, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


SERIF_B = ["georgiab.ttf", "cambriab.ttf", "timesbd.ttf"]
SANS_B = ["seguisb.ttf", "segoeuib.ttf", "arialbd.ttf"]
SANS_BLACK = ["seguibl.ttf", "ariblk.ttf", "segoeuib.ttf", "arialbd.ttf"]


def key_of(w):
    """Word for matching: lower case, no punctuation, no circumflexes."""
    return re.sub(r"[^\w]", "", norm(w).translate(str.maketrans("âîû", "aiu")))


# ---------- 1. word times ----------
def section_words(wav, model, cache):
    """Whisper's words with times for one section's voice (cached by file size and date)."""
    tag = f"{wav.name}|{wav.stat().st_size}|{int(wav.stat().st_mtime)}|{model}"
    if cache.get(wav.name, {}).get("tag") == tag:
        return cache[wav.name]["words"]
    import numpy as np
    from .ses import pcm
    print(f"  listening for word times: {wav.name}")
    audio = np.frombuffer(pcm(wav, 16000), np.int16).astype(np.float32) / 32768
    segs, _ = whisper(model).transcribe(audio, language="tr", beam_size=5, word_timestamps=True,
                                        condition_on_previous_text=False)
    words = [[w.word.strip(), round(w.start, 3), round(w.end, 3)] for s in segs for w in (s.words or [])]
    cache[wav.name] = {"tag": tag, "words": words}
    return words


def align(script_words, heard):
    """Times for the script's own words: matched to Whisper's words, the rest filled in between."""
    a = [key_of(w) for w in script_words]
    b = [key_of(w[0]) for w in heard]
    times = [None] * len(a)
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            times[blk.a + k] = (heard[blk.b + k][1], heard[blk.b + k][2])
    known = [i for i, t in enumerate(times) if t]
    if not known:
        return None
    for i in range(len(times)):                 # unmatched words: spread over the gap, by length
        if times[i]:
            continue
        prev = max((k for k in known if k < i), default=None)
        nxt = min((k for k in known if k > i), default=None)
        lo = times[prev][1] if prev is not None else max(0.0, times[nxt][0] - 0.4)
        hi = times[nxt][0] if nxt is not None else times[prev][1] + 0.4
        run_ = [k for k in range((prev if prev is not None else -1) + 1, nxt if nxt is not None else len(a))]
        total = sum(len(script_words[k]) + 1 for k in run_) or 1
        need = total * 0.075                    # about how long these words take to say
        if hi - lo > need * 1.5:                # a pause is in the gap too: keep the words next to their sentence
            starts_sentence = prev is None or re.search(r"[.!?…]$", script_words[run_[0] - 1])
            if starts_sentence and nxt is not None:
                lo = hi - need                  # 'Panthalassa ...' after a paragraph pause: just before the next word
            else:
                hi = lo + need                  # end of a sentence before a pause: right after the word before
        t = lo
        for k in run_:
            d = (hi - lo) * (len(script_words[k]) + 1) / total
            times[k] = (t, t + d)
            t += d
    return times


def timed_sentences(sections, vdir, model):
    """[{'sec', 'para', 'text', 'words': [(word, start, end)], 'start', 'end'}] in video time."""
    cache_f = vdir / "shorts" / "kelimeler.json"
    cache = json.loads(cache_f.read_text(encoding="utf-8")) if cache_f.exists() else {}
    out, offset = [], 0.0
    for s in sections:
        wav = vdir / "ses" / f"bolum_{s['num']:02d}.wav"
        heard = section_words(wav, model, cache)
        cache_f.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        paras = [p.strip() for p in s["text"].split("\n\n") if p.strip()]
        sents = [(pi, st) for pi, p in enumerate(paras) for st in sentences(" ".join(p.split()))]
        flat = [w for _, st in sents for w in st.split()]
        times = align(flat, heard)
        if times:
            k = 0
            for pi, st in sents:
                ws = st.split()
                tw = [(w, offset + times[k + i][0], offset + times[k + i][1]) for i, w in enumerate(ws)]
                k += len(ws)
                out.append({"sec": s, "para": pi, "text": st, "words": tw, "start": tw[0][1], "end": tw[-1][2]})
        offset += duration(wav)
    return out


# ---------- 2. candidates ----------
# the text is compared after norm() (ı -> i, İ -> i), so the word lists are normalised the same way
_PLUS = [(re.compile(norm(rx)), p) for rx, p in HOOK_PLUS]
_MINUS = [re.compile(norm(rx)) for rx in HOOK_MINUS]
# a sentence that starts like this has its subject in the sentence before ('For millions of years ... it hardened')
SUBJECTLESS = re.compile(norm(r"^(milyonlarca|milyarlarca|binlerce|yüz binlerce|on binlerce|yaklaşık|zamanla|"
                              r"yavaş yavaş|her yıl|günde)"))


def hook_score(text):
    t = norm(text)
    score = sum(p for rx, p in _PLUS if rx.search(t))
    score -= 4 * sum(1 for rx in _MINUS if rx.search(t))
    n = len(text.split())
    score -= 2 if n < 7 else 0
    score -= 1 if n > 26 else 0
    return score


def candidates(sents, target, longest):
    """Every hook sentence -> a Short: that sentence and the ones after it in the same section."""
    out = []
    last_sec = max(x["sec"]["num"] for x in sents)
    for i, s in enumerate(sents):
        h = hook_score(s["text"])
        if h < 2 or NEEDS_RX.match(norm(s["text"])) or s["sec"]["num"] in (1, last_sec) and h < 4:
            continue                            # welcome and goodnight sections: only very strong hooks
        parts = [s]
        if SUBJECTLESS.match(norm(s["text"])):  # start one sentence earlier, where the subject is named
            p = sents[i - 1] if i else None
            if not p or p["sec"] is not s["sec"] or p["para"] != s["para"] or NEEDS_RX.match(norm(p["text"])) \
                    or hook_score(p["text"]) < -1:
                continue
            parts = [p, s]
        talk = sum(x["end"] - x["start"] for x in parts)
        for nx in sents[i + 1:]:
            if nx["sec"] is not s["sec"] or hook_score(nx["text"]) < -1:
                break
            d = nx["end"] - nx["start"]
            if talk + d > longest or talk >= 22 and nx["para"] != parts[-1]["para"]:
                break                           # a paragraph ends the thought: stop there if long enough
            parts.append(nx)
            talk += d
            if talk >= target:
                break
        if talk < 18:
            continue
        rest = [hook_score(p["text"]) for p in parts[1:]]
        last = hook_score(parts[-1]["text"]) if len(parts) > 1 else 0
        score = 2 * h + (sum(rest) / len(rest) if rest else 0) + max(0, last) / 2 - abs(talk - target) / 15
        j = sents.index(parts[0])
        prev_end = sents[j - 1]["end"] if j and sents[j - 1]["sec"] is parts[0]["sec"] else parts[0]["start"] - 1.0
        out.append({"parts": parts, "score": round(score, 1), "talk": talk, "prev_end": prev_end})
    out.sort(key=lambda c: -c["score"])
    kept = []                                   # nearly the same part twice: keep the better one
    for c in out:
        a0, a1 = c["parts"][0]["start"], c["parts"][-1]["end"]
        if not any(min(a1, k["parts"][-1]["end"]) - max(a0, k["parts"][0]["start"]) > 0.5 * (a1 - a0)
                   for k in kept):
            kept.append(c)
    return kept


def from_sentence(sents, start, target, longest):
    """A Short that starts at the sentence you name (its first words are enough), for a moment the hook
    score would not pick ('Güneş hiçbir zaman sönmez' has no numbers in it). -> candidate, or None"""
    key = norm(re.sub(r"[^\w\s]", "", start)).split()

    def has(words, inside):
        if words[:len(key)] == key:
            return True                         # a very short sentence is joined to the next one ('Sonra makyaj
        return inside and any(words[j:j + len(key)] == key for j in range(1, len(words)))   # gelirdi. Gözlerin ...')
    hits = [i for i, s in enumerate(sents) if has(norm(re.sub(r"[^\w\s]", "", s["text"])).split(), False)] or \
           [i for i, s in enumerate(sents) if has(norm(re.sub(r"[^\w\s]", "", s["text"])).split(), True)]
    for i in hits[:1]:
        s = sents[i]
        parts, talk = [s], s["end"] - s["start"]
        for nx in sents[i + 1:]:
            d = nx["end"] - nx["start"]
            # a usual Short ends with its paragraph; a long one you asked for (@45) runs on into the next
            if nx["sec"] is not s["sec"] or talk + d > longest or                     talk >= 18 and target <= 35 and nx["para"] != parts[-1]["para"]:
                break
            parts.append(nx)
            talk += d
            if talk >= target:
                break
        prev_end = sents[i - 1]["end"] if i and sents[i - 1]["sec"] is s["sec"] else s["start"] - 1.0
        return {"parts": parts, "score": 0, "talk": talk, "prev_end": prev_end}
    return None


def choose(cands, count):
    """Best ones that do not overlap; a second Short from the same section only if nothing else is left."""
    picked = []
    for same_ok in (False, True):
        for c in cands:
            if len(picked) >= count:
                return picked
            s0, s1 = c["parts"][0]["start"], c["parts"][-1]["end"]
            if any(s0 < p["parts"][-1]["end"] + 20 and p["parts"][0]["start"] < s1 + 20 for p in picked):
                continue
            if not same_ok and any(p["parts"][0]["sec"] is c["parts"][0]["sec"] for p in picked):
                continue
            picked.append(c)
    return picked


# ---------- 3. time map (pauses cut short) ----------
def quietest(voice, lo, hi):
    """The quietest 10 ms between lo and hi (seconds) in the narration: where a cut cannot catch a word."""
    if hi - lo < 0.03:
        return max(0.0, lo)
    import numpy as np
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, lo):.3f}", "-t", f"{hi - lo:.3f}", "-i", str(voice),
                        "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True)
    x = np.frombuffer(r.stdout, np.int16).astype(np.float32)
    n = len(x) // 160
    if n < 2:
        return max(0.0, lo)
    rms = np.sqrt((x[:n * 160].reshape(n, 160) ** 2).mean(axis=1))
    return max(0.0, lo) + (int(rms.argmin()) + 0.5) * 0.01


def speech_onset(voice, lo, hi, level_db=-45):
    """First moment between lo and hi where the narration gets louder than level_db (None: never)."""
    import numpy as np
    if hi - lo < 0.02:
        return None
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, lo):.3f}", "-t", f"{hi - lo:.3f}", "-i", str(voice),
                        "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True)
    x = np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768
    n = len(x) // 160
    if n < 1:
        return None
    rms = np.sqrt((x[:n * 160].reshape(n, 160) ** 2).mean(axis=1))
    loud = np.nonzero(20 * np.log10(rms + 1e-9) > level_db)[0]
    return max(0.0, lo) + loud[0] * 0.01 if len(loud) else None


def pause_after(voice, t, span, level_db=-45, min_quiet=0.15):
    """(start, end) of the first pause of at least min_quiet seconds after t in the narration: the end of a
    sentence (Whisper often puts a word's end a little early, so the word itself must not count as the
    next sentence). end = where the voice starts again, or the end of the span. None: no pause."""
    import numpy as np
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-t", f"{span:.3f}", "-i", str(voice),
                        "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True)
    x = np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768
    n = len(x) // 160
    if n < 2:
        return None
    quiet = 20 * np.log10(np.sqrt((x[:n * 160].reshape(n, 160) ** 2).mean(axis=1)) + 1e-9) <= level_db
    need, run_ = int(min_quiet / 0.01), 0
    for i, q in enumerate(quiet):
        run_ = run_ + 1 if q else 0
        if run_ == need:
            a = i - need + 1
            b = a
            while b < n and quiet[b]:
                b += 1
            return max(0.0, t) + a * 0.01, max(0.0, t) + b * 0.01
    return None


def pieces_of(c, tail):
    """Pieces of the video to keep: speech, with long pauses shortened; then 'tail' seconds for the end card.
    The Short starts at the quietest moment between the word before and its first word (a fixed lead-in
    caught the end of the word before when the narration ran on without a pause)."""
    words = [w for p in c["parts"] for w in p["words"]]
    start = words[0][1] - 0.15
    if c.get("voice") and c.get("prev_end") is not None:
        on = speech_onset(c["voice"], c["prev_end"] + 0.05, words[0][1] + 1.0)
        if on is not None and on - c["prev_end"] >= 0.4:
            # a real pause before the first word: start just before the voice really begins, and show the
            # first caption then (Whisper's time for a word after a pause can be off by a few tenths)
            w0 = c["parts"][0]["words"][0]
            c["parts"][0]["words"][0] = (w0[0], on, max(w0[2], on + 0.2))
            words[0] = c["parts"][0]["words"][0]
            start = on - 0.12
        else:
            # no pause (or a very short one): the quietest moment around the boundary of the two words
            start = quietest(c["voice"], min(c["prev_end"], words[0][1]) - 0.25, words[0][1] + 0.1)
    pieces = [[max(0.0, start), words[0][2]]]
    for w in words[1:]:
        if w[1] - pieces[-1][1] > MAX_GAP:
            pieces[-1][1] += KEEP_GAP / 2
            pieces.append([w[1] - KEEP_GAP / 2, w[2]])
        else:
            pieces[-1][1] = max(pieces[-1][1], w[2])
    # where the voice must stop: in the quiet before the next sentence of the narration (the end card's
    # 'tail' seconds would otherwise play the start of that sentence and fade it out mid-word)
    last = words[-1][2]
    c["speech_end"] = last + 0.3
    if c.get("voice"):
        gap = pause_after(c["voice"], last - 0.1, 3.0 + tail)
        c["speech_end"] = quietest(c["voice"], gap[0], gap[1]) if gap else last + 0.4
    pieces[-1][1] += tail
    return pieces


def remap(t, pieces):
    """Video time -> time in the Short."""
    acc = 0.0
    for a, b in pieces:
        if t <= b:
            return acc + max(0.0, t - a)
        acc += b - a
    return acc


# ---------- 4. picture ----------
def shadow_text(img, xy, text, f, fill, anchor="mm", stroke=0):
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text(xy, text, font=f, fill=(0, 0, 0, 200), anchor=anchor, stroke_width=stroke + 4,
                            stroke_fill=(0, 0, 0, 200))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)))
    ImageDraw.Draw(img).text(xy, text, font=f, fill=fill, anchor=anchor, stroke_width=stroke,
                             stroke_fill=(0, 0, 0, 255))


def wrap(text, f, width, draw):
    lines, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}".strip()
        if cur and draw.textlength(t, font=f) > width:
            lines.append(cur)
            cur = w
        else:
            cur = t
    return lines + ([cur] if cur else [])


def hook_title(c):
    """The words on top of the Short: its first sentence (to the last comma before 60 letters if longer).
    The Shorts feed is decided in the first second - the topic must be on screen at once."""
    t = re.sub(r"\s*\.\.\.\s*", ", ", c["parts"][0]["text"]).strip(" ,.")
    if len(t) <= 62:
        return t
    cut = t[:62].rfind(", ")
    return t[:cut] if cut >= 25 else t[:58].rsplit(" ", 1)[0] + "…"


def header_layer(channel, title):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f_ch = font(SANS_B, 32)
    text = "  ".join(channel.upper())           # letter-spaced channel name
    shadow_text(img, (W / 2, 200), text, f_ch, GOLD)
    f_t = font(SANS_BLACK, 66)
    # emoji (✨ 🌙 ☀️) are not in the font and showed as empty boxes: they stay in the upload title only
    title = " ".join(re.sub(r"[←-⯿☀-➿️\U0001f000-\U0001faff]", "", title).split())
    lines = wrap(title, f_t, W - 150, d)[:3]
    y = {1: 360, 2: 320, 3: 285}[len(lines)]
    for ln in lines:
        shadow_text(img, (W / 2, y), ln, f_t, (255, 255, 255), stroke=3)
        y += 78
    return img


def caption_chunks(words):
    """Words -> short caption lines (up to about 22 letters, never across a sentence end, no lonely words)."""
    chunks, cur = [], []
    for w in words:
        if cur and len(" ".join(x[0] for x in cur + [w])) > 22:
            chunks.append(cur)
            cur = []
        cur.append(w)
        if re.search(r"[.!?;:]$", w[0]) or w[0].endswith(",") and len(cur) >= 2:
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    out = []
    for ch in chunks:                           # a single word joins the line before it if it fits
        if out and len(ch) == 1 and not re.search(r"[.!?]$", out[-1][-1][0]) \
                and len(" ".join(x[0] for x in out[-1] + ch)) <= 26:
            out[-1] = out[-1] + ch
        else:
            out.append(ch)
    return out


def caption_layer(chunk, active, f):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    texts = [w[0] for w in chunk]
    space = d.textlength(" ", font=f)
    widths = [d.textlength(t, font=f) for t in texts]
    total = sum(widths) + space * (len(texts) - 1)
    if total > W - 140:                         # one long word: smaller
        f = font(SANS_BLACK, int(f.size * (W - 140) / total))
        space = d.textlength(" ", font=f)
        widths = [d.textlength(t, font=f) for t in texts]
        total = sum(widths) + space * (len(texts) - 1)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((W / 2, CAP_Y), " ".join(texts), font=f, fill=(0, 0, 0, 170), anchor="mm",
                            stroke_width=12, stroke_fill=(0, 0, 0, 170))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(12)))
    x = (W - total) / 2
    for i, (t, wd) in enumerate(zip(texts, widths)):
        d.text((x, CAP_Y), t, font=f, fill=GOLD if i == active else (255, 255, 255), anchor="lm",
               stroke_width=7, stroke_fill=(0, 0, 0))
        x += wd + space
    return img


def end_layer():
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f1, f2 = font(SANS_B, 52), font(SANS_B, 34)
    t1, t2 = "Daha fazlası için abone ol", "Tam yolculuk kanalımızda"
    w1 = max(d.textlength(t1, font=f1), d.textlength(t2, font=f2))
    d.rounded_rectangle((W / 2 - w1 / 2 - 50, CAP_Y - 70, W / 2 + w1 / 2 + 50, CAP_Y + 80), 40,
                        fill=(12, 18, 40, 225), outline=GOLD, width=3)
    d.text((W / 2, CAP_Y - 18), t1, font=f1, fill=(255, 255, 255), anchor="mm")
    d.text((W / 2, CAP_Y + 40), t2, font=f2, fill=GOLD, anchor="mm")
    # a red subscribe button under the card (the familiar shape makes the ask clear at a glance)
    f3 = font(SANS_B, 36)
    t3 = "ABONE OL"
    w3 = d.textlength(t3, font=f3)
    d.rounded_rectangle((W / 2 - w3 / 2 - 34, CAP_Y + 110, W / 2 + w3 / 2 + 34, CAP_Y + 176), 14, fill=(204, 0, 0, 240))
    d.text((W / 2, CAP_Y + 143), t3, font=f3, fill=(255, 255, 255), anchor="mm")
    return img


def overlay_states(c, pieces, header, total, speed=1.0):
    """[(png image, seconds)] for the whole Short: header always, the caption that is being spoken, end card.
    Times in the Short are divided by 'speed' (the Short is played a little faster than the narration)."""
    f = font(SANS_BLACK, 82)
    words = [(w, remap(a, pieces) / speed, remap(b, pieces) / speed) for p in c["parts"] for w, a, b in p["words"]]
    events = []                                 # (start, end, chunk, active index)
    for ch in caption_chunks(words):
        for i, w in enumerate(ch):
            end = ch[i + 1][1] if i + 1 < len(ch) else w[2]
            events.append((w[1], end, ch, i))
    speech_end = words[-1][2]
    states, t = [], 0.0

    def add(img, until):
        nonlocal t
        if until - t > 0.001:
            states.append((img, until - t))
            t = until

    blank = header
    for k, (a, b, ch, i) in enumerate(events):
        nxt = events[k + 1][0] if k + 1 < len(events) else speech_end + 0.3
        add(blank, a)
        layer = header.copy()
        layer.alpha_composite(caption_layer(ch, i, f))
        add(layer, nxt if nxt - b < 0.5 else b + 0.25)   # short gaps: keep the line on screen
    end = header.copy()
    end.alpha_composite(end_layer())
    add(blank, min(total, speech_end + 0.3))
    add(end, total)
    return states


SHOT = 3.5            # seconds per picture in a Short (fast cuts; the long video's shots are 9-25 s)


def colour_score(f, cache):
    """How striking a clip looks: colourful and bright, not dark (-1 for a dark clip). Cached by file."""
    key = f"{f.name}|{f.stat().st_size}"
    if key not in cache:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(f), "-vf",
                            f"fps={4 / max(duration(f), 1):.4f},scale=320:-2,signalstats,metadata=print",
                            "-frames:v", "4", "-f", "null", "-"], capture_output=True, text=True,
                           encoding="utf-8", errors="ignore")
        y = [float(x) for x in re.findall(r"YAVG=([\d.]+)", r.stderr)]
        sat = [float(x) for x in re.findall(r"SATAVG=([\d.]+)", r.stderr)]
        ya, sa = (sum(y) / len(y) if y else 0), (sum(sat) / len(sat) if sat else 0)
        cache[key] = -1.0 if ya < 30 else round(sa + min(ya, 110) * 0.5, 1)
    return cache[key]


def striking_clips(c, vdir):
    """The section's chosen video clips (secim.json), most striking first. A Short opens on its best
    picture instead of whatever the long video shows at that moment."""
    try:
        sel = json.loads((vdir / "secim.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    blocked = [l.split("#")[0].strip().lower() for l in (HERE / "blocklist.txt").read_text(encoding="utf-8").splitlines()
               if l.split("#")[0].strip()] if (HERE / "blocklist.txt").exists() else []
    cache_f = vdir / "shorts" / "renk.json"
    cache = json.loads(cache_f.read_text(encoding="utf-8")) if cache_f.exists() else {}
    out = []
    for cid in sel.get(c["parts"][0]["sec"]["id"], []):
        if any(b in cid.lower() for b in blocked):
            continue
        files = [f for f in (HERE / "work" / "footage").glob(cid + "_*.mp4")
                 if "_preview" not in f.name and ".tmp." not in f.name]
        if files:
            f = max(files, key=lambda x: x.stat().st_size)
            sc = colour_score(f, cache)
            if sc >= 0:
                out.append((sc, f))
    cache_f.write_text(json.dumps(cache), encoding="utf-8")
    return [f for _, f in sorted(out, key=lambda x: -x[0])]


def render(c, video, out, channel, n, tmp, title=None, speed=1.12, clips=None):
    tail = 2.4 * speed                          # the end card stays about 2.4 s after the speed-up
    pieces = pieces_of(c, tail)
    vlen = duration(video)
    pieces[-1][1] = min(pieces[-1][1], vlen)
    total = sum(b - a for a, b in pieces) / speed
    header = header_layer(channel, title or hook_title(c))
    tmp.mkdir(parents=True, exist_ok=True)
    lst = []
    for k, (img, d) in enumerate(overlay_states(c, pieces, header, total, speed)):
        p = tmp / f"o{n:02d}_{k:03d}.png"
        img.save(p)
        lst.append(f"file '{p.as_posix()}'\nduration {d:.3f}")
    lst.append(f"file '{(tmp / f'o{n:02d}_{k:03d}.png').as_posix()}'")   # concat needs the last file twice
    (tmp / f"o{n:02d}.txt").write_text("\n".join(lst), encoding="utf-8")

    # keep only the pieces (pauses shortened), joined with very short sound fades
    g, cat, acat, extra = [], "", "", []
    own = clips and len(clips) >= 3
    for i, (a, b) in enumerate(pieces):
        if not own:
            g.append(f"[0:v]trim={a:.3f}:{b:.3f},setpts=PTS-STARTPTS[v{i}]")
        g.append(f"[0:a]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS,"
                 f"afade=t=in:d={0.1 if i == 0 else 0.04},afade=t=out:st={max(0.0, b - a - 0.04):.3f}:d=0.04"
                 + (f",afade=t=out:st={max(0.0, c['speech_end'] - a - 0.12):.3f}:d=0.12" if i == len(pieces) - 1 else "")
                 + f"[a{i}]")
        cat += f"[v{i}][a{i}]"
        acat += f"[a{i}]"
    if own:
        # the section's most striking clips, SHOT seconds each, best first (fast cuts for the Shorts feed)
        shots, t, used = [], 0.0, {}
        k = 0
        while total - t > 0.05:
            f = clips[k % len(clips)]
            k += 1
            d = min(SHOT, total - t)
            if total - t - d < 1.0:             # no tiny last shot
                d = total - t
            ln = duration(f)
            ss = min(ln * 0.15 + used.get(f, 0.0), max(0.0, ln - d - 0.2))
            used[f] = used.get(f, 0.0) + SHOT
            shots.append((f, ss, d))
            t += d
        sc = ""
        for i, (f, ss, d) in enumerate(shots):
            if Path(f).suffix.lower() in IMG_EXT:   # a photo (e.g. NASA's Pale Blue Dot): held for the shot
                extra += ["-loop", "1", "-t", f"{d + 0.3:.3f}", "-i", str(f)]
            else:
                extra += ["-ss", f"{ss:.3f}", "-t", f"{d + 0.3:.3f}", "-i", str(f)]
            g.append(f"[{2 + i}:v]trim=duration={d:.3f},setpts=PTS-STARTPTS,"
                     f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,setsar=1,"
                     f"format=yuv420p[s{i}]")
            sc += f"[s{i}]"
        g.append(f"{sc}concat=n={len(shots)}:v=1:a=0[cv]")
        g.append(f"{acat}concat=n={len(pieces)}:v=0:a=1[ca0]")
    else:
        g.append(f"{cat}concat=n={len(pieces)}:v=1:a=1[cv0][ca0]")
        g.append(f"[cv0]setpts=PTS/{speed:.3f}[cv]")
    # a little faster than the sleep narration (atempo keeps the pitch of the voice)
    g.append(f"[ca0]atempo={speed:.3f}[ca]")
    g.append("[cv]split[x][y]")
    g.append(f"[x]scale=-2:{H},crop={W}:{H},gblur=sigma=28,eq=brightness=-0.18:saturation=0.8[bg]")
    g.append(f"[y]scale=-2:{FG_H},crop={W}:{FG_H}[fg]")
    g.append(f"[bg][fg]overlay=0:{FG_Y}[base]")
    g.append("[1:v]format=rgba[ov]")
    g.append(f"[base][ov]overlay=0:0:eof_action=repeat,fade=t=in:d=0.1,"
             f"fade=t=out:st={total - 0.5:.3f}:d=0.5,format=yuv420p[v]")
    g.append(f"[ca]afade=t=out:st={total - 1.2:.3f}:d=1.2[a]")
    run(["ffmpeg", "-y", "-ss", f"{pieces[0][0]:.3f}", "-t", f"{pieces[-1][1] - pieces[0][0]:.3f}",
         "-i", str(video), "-f", "concat", "-safe", "0", "-i", str(tmp / f"o{n:02d}.txt"), *extra,
         "-filter_complex", ";".join(_shift(g, pieces[0][0])),
         "-map", "[v]", "-map", "[a]", "-r", "30", *venc(18), "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-t", f"{total:.3f}", "-movflags", "+faststart", str(out)])
    return total


def _shift(graph, t0):
    """trim times are given in video time; the input is opened at t0 -> shift them."""
    def fix(m):
        a, b = float(m.group(2)), float(m.group(3))
        return f"{m.group(1)}={a - t0:.3f}:{b - t0:.3f}"
    return [re.sub(r"\b(a?trim)=([\d.]+):([\d.]+)", fix, x) for x in graph]


# ---------- 5. texts for uploading ----------
HASHTAGS = {"sleep_space": "#uzay #evren #bilim", "nature": "#doğa #belgesel #doğaharikaları",
            "prehistory": "#dünyatarihi #tarihöncesi #bilim", "history": "#tarih #belgesel",
            "ancient": "#tarih #antikçağ #belgesel", "egypt": "#antikmısır #tarih #firavun", "": "#bilim #belgesel"}


def upload_text(c, total, own_title=None):
    hook = re.sub(r"\s*\.\.\.\s*", ", ", c["parts"][0]["text"].strip()).strip(" ,")
    title = hook if len(hook) <= 90 else hook[:88].rsplit(" ", 1)[0].rstrip(",") + "…"
    cat = SETTINGS.get("category", "")
    tags = HASHTAGS.get(cat, HASHTAGS[""])
    return "\n".join([
        f"Başlık : {own_title or title} #shorts",
        "Açıklama:",
        f"  {hook}",
        "  Tam yolculuk kanalımızda: uyku için sakin, uzun anlatım. 🌙",
        "  Yorumlarda buluşalım: Bir sonraki yolculuk nereye olsun? 🌙",
        "  Müzik ve görüntü kaynakları uzun videonun açıklamasındadır.",   # CC BY music/pictures are in Shorts too
        f"  #shorts #uyku {tags}",
        "İlgili video: yüklerken 'İlgili video' alanında bu Short'un alındığı uzun videoyu seç.",
        f"Süre   : {total:.0f} sn",
    ])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--script", required=True)
    ap.add_argument("--count", type=int, default=4, help="how many Shorts (default 4)")
    ap.add_argument("--pick", help="exactly these candidates, e.g. 2,5,9 (numbers from shorts/adaylar.txt)")
    ap.add_argument("--length", type=float, default=29, help="aimed speaking time of the narration in seconds "
                    "(default 29 = about 26 s in the Short after the speed-up)")
    ap.add_argument("--max-length", type=float, default=38, help="longest speaking time (default 38)")
    ap.add_argument("--speed", type=float, default=1.12, help="play the Short this much faster (default 1.12)")
    ap.add_argument("--same-picture", action="store_true",
                    help="show what the long video shows at that moment (default: the section's most striking "
                         "clips, 3.5 s each, best first)")
    ap.add_argument("--titles", help="your own words on top, one per Short: 'Title 1|Title 2|...'")
    ap.add_argument("--from", dest="starts", help="Shorts that start at these sentences (first words are "
                    "enough): 'Güneş hiçbir zaman sönmez|Bir benzetme yapalım'; '@45' after one = that Short "
                    "about 45 s long")
    ap.add_argument("--channel", help="channel name at the top (default: SETTINGS channel, or 'Derin Zaman')")
    ap.add_argument("--whisper-model", default="small")
    ap.add_argument("--gpu", action="store_true", help="use the graphics card (off by default, see make_video)")
    ap.add_argument("--no-gpu", action="store_true", help="(the default)")
    a = ap.parse_args(argv)
    keep_awake()
    GPU[0] = a.gpu and not a.no_gpu

    busy = []
    for f in (HERE / "work").glob("calisiyor_*.txt"):
        pid = f.stem.split("_")[-1]
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"],
                             capture_output=True, text=True).stdout if pid.isdigit() else ""
        if f'"{pid}"' in out and "python" in out.lower():
            busy.append(f)
        else:                                   # left over after a crash or power cut (the number may now
            f.unlink(missing_ok=True)           # belong to another program, e.g. the browser)
    if busy:                                    # two video encodes at once can crash the graphics driver
        sys.exit("A video is being made right now (seslendir / goruntu_bul / montaj). "
                 "Start shorts_yap.bat after it has finished.")
    script = Path(a.script)
    name = script.stem
    vdir = HERE / "videolar" / name
    video = vdir / f"{name}.mp4"
    sections = parse_script(script)
    wavs = [vdir / "ses" / f"bolum_{s['num']:02d}.wav" for s in sections]
    if not video.exists() or not all(w.exists() for w in wavs):
        sys.exit(f"Finished video or voice not found in {vdir}. Run seslendir.bat and montaj.bat first.")
    voice_len = sum(duration(w) for w in wavs)
    if abs(duration(video) - voice_len) > 2 or video.stat().st_mtime < max(w.stat().st_mtime for w in wavs):
        sys.exit("The video is older than the voice-over (or a different length). Run montaj.bat first, "
                 "otherwise the captions would not match the picture.")
    channel = a.channel or SETTINGS.get("channel") or SETTINGS.get("kanal") or "Derin Zaman"
    sdir = vdir / "shorts"
    sdir.mkdir(exist_ok=True)

    print("1/3 word times ...")
    sents = timed_sentences(sections, vdir, a.whisper_model)
    print("2/3 choosing the most striking parts ...")
    cands = candidates(sents, a.length, a.max_length)
    if not cands:
        sys.exit("No part of the text looks suitable for a Short.")
    shown = cands[:15]
    lines = ["SHORTS ADAYLARI - en iyiden kötüye. Başka seçmek için:  shorts_yap.bat metin.txt --pick 2,5,9", ""]
    for i, c in enumerate(shown, 1):
        t = int(c["parts"][0]["start"])
        lines.append(f"{i:2d}. [{t // 60}:{t % 60:02d}, {c['talk']:.0f} sn, puan {c['score']}]  "
                     f"{' '.join(p['text'] for p in c['parts'])}")
        lines.append("")
    (sdir / "adaylar.txt").write_text("\n".join(lines), encoding="utf-8")
    if a.starts:
        picked = []
        for st in [x.strip() for x in a.starts.split("|") if x.strip()]:
            st, _, secs = st.partition("@")             # 'Gökyüzüne dikkatle baktığınızda @45' = about 45 s long
            st, target, longest = st.strip(), a.length, a.max_length
            if secs.strip():
                target = (float(secs) - 2.4) * a.speed  # speaking time before the speed-up, end card not counted
                longest = target + 5
            c = from_sentence(sents, st, target, longest)
            if not c:
                sys.exit(f"No sentence starts with '{st}' in the script.")
            picked.append(c)
    elif a.pick:
        nums = [int(x) for x in re.split(r"[,\s]+", a.pick) if x.strip()]
        bad = [k for k in nums if not 1 <= k <= len(shown)]
        if bad:
            sys.exit(f"No candidate {bad} - see {sdir / 'adaylar.txt'} (1-{len(shown)}).")
        picked = [shown[k - 1] for k in nums]
    else:
        picked = choose(cands, a.count)

    print(f"3/3 making {len(picked)} Short(s) ...")
    for old in sdir.glob("short_*.mp4"):
        old.unlink()
    texts = []
    tmp = HERE / "work" / "shorts_tmp"
    for n, c in enumerate(picked, 1):
        c["voice"] = vdir / "ses" / "ses_tam.wav"   # the narration alone: where to cut without catching a word
        out = sdir / f"short_{n:02d}.mp4"
        own = (a.titles.split("|") + [""] * 20)[n - 1].strip() if a.titles else ""
        # with [gorsel: ...] notes the long video already shows, under each paragraph, the clips that match it:
        # the Short keeps that picture (the section's most colourful clips had nothing to do with the words)
        clips = [] if a.same_picture or c["parts"][0]["sec"].get("cues") else striking_clips(c, vdir)
        same = sum(1 for x in picked[:n - 1] if x["parts"][0]["sec"] is c["parts"][0]["sec"])
        if clips and same:                      # another Short of this section came before: start elsewhere
            k = (same * 3) % len(clips)
            clips = clips[k:] + clips[:k]
        total = render(c, video, out, channel, n, tmp, own or None, a.speed, clips)
        print(f"  {out.name}  ({total:.0f} s)  {c['parts'][0]['text'][:70]}")
        texts.append(f"=== {out.name} ===\n{upload_text(c, total, own or None)}\n")
    (sdir / "shorts_metinleri.txt").write_text("\n".join(texts), encoding="utf-8")
    for p in tmp.glob("o*"):
        p.unlink()
    print(f"Done: {sdir}\n  candidates: {sdir / 'adaylar.txt'}\n  titles and descriptions: {sdir / 'shorts_metinleri.txt'}")


if __name__ == "__main__":
    main()
