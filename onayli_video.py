#!/usr/bin/env python3
"""
Approval mode for make_video.py: everything is prepared automatically (voice, footage search, checks, ranking,
music), then a page opens in your browser where you

  * listen to the voice of every section (and record a section again if you do not like it),
  * see the chosen clips (green) and the backups (grey) - hover a card for a short preview, press the
    enlarge button to watch the clip itself at full resolution, click a card to take it out / put it in,
  * search more clips for a section (same terms, or your own English terms),
  * add your own video or photo to a section,
  * listen to the background music (or switch it off),

and press "Onayla ve videoyu üret". The video is then edited from YOUR choice, checked as usual, and the clips
you approved are saved to kutuphane/<category>/ so they are offered first next time.

Usage (same options as make_video.py):
  python onayli_video.py --script metin.txt
  onayli_video_yap.bat metin.txt
"""
import hashlib
import json
import math
import os
import re
import shutil
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import make_video as mv

MAX_CANDIDATES = 12          # cards per section when the page opens
AI_PER_PARA = 1              # AI pictures drawn for a paragraph whose stock clips do not match its note
AI_GOOD_STOCK = 0.29         # CLIP closeness to the note from which a stock clip counts as matching
# at most this many AI pictures per section, for the paragraphs with the weakest stock (Nefertiti, 29 Oct: 75+
# pictures took 70 min); the 'Yapay zeka ile üret' button on the page draws one for any other paragraph
AI_MAX_PER_SECTION = 5
MY_CLIPS = {}                # section number -> clips you uploaded
PARA_PICKS = {}              # section id -> {clip id: paragraph index} chosen on this page


def base_id(c):
    """The same id for a preview copy and its full-size file (any site): 'esa_x_preview' = 'esa_x_1920_cut'."""
    return re.sub(r"_(preview|\d{3,4})(_cut)?$", "", Path(c).stem)


def preview(clip, work):
    """A small, silent 6 s preview of a clip (or a 960 px copy of a still) for the cards."""
    out_dir = work / "review"
    out_dir.mkdir(exist_ok=True)
    if clip.suffix.lower() in mv.IMG_EXT:
        out = out_dir / f"{clip.stem}.jpg"
        if not out.exists():
            mv.run(["ffmpeg", "-y", "-i", str(clip), "-vf", "scale='min(960,iw)':-2", "-q:v", "4", str(out)])
        return out
    out = out_dir / f"{clip.stem}.mp4"
    if not out.exists():
        start = mv.CLIP_START.get(clip, 0.0)
        cmd = ["ffmpeg", "-y", "-ss", f"{start:.2f}", "-t", "6", "-i", str(clip), "-an",
               "-vf", "scale=480:-2,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
               "-movflags", "+faststart", str(out)]
        try:
            mv.run(cmd)
        except Exception:                           # a half-downloaded file (5 Nov: it stopped the page 3 times)
            mv.run(cmd[:1] + ["-err_detect", "ignore_err", "-fflags", "+discardcorrupt"] + cmd[1:])
    return out


class Page:
    """What the page shows, and what you chose."""

    def __init__(self, secs, ctx):
        self.secs, self.ctx = secs, ctx
        self.files = {}                               # id -> local file the page may load
        self.cards = [list(d["pool"][:max(MAX_CANDIDATES, len(d["clips"]))]) for d in secs]
        for d, cards in zip(secs, self.cards):        # chosen clips are always on the page
            cards += [c for c in d["clips"] if c not in cards]
        self.old = [mv.previously_used(d["queries"], " ".join(d["s"].get("look", [])), ctx["a"].category,
                                       exclude=cards) for d, cards in zip(secs, self.cards)]
        self.choice_file = ctx["out"].parent / "secim.json" if ctx.get("out") else None
        saved = json.loads(self.choice_file.read_text(encoding="utf-8")) \
            if self.choice_file and self.choice_file.exists() else {}
        work = Path(ctx["work"])
        dirs = [work / "footage", ctx["out"].parent / "klipler" if ctx.get("out") else None,
                mv.LIBRARY / ctx["a"].category]

        def saved_file(cid):
            """The file of a clip you chose last time, also when this run's search did not find it again."""
            hits = [f for d_ in dirs if d_ and d_.exists() for pat in (cid + "_*", cid + ".*") for f in d_.glob(pat)
                    if not f.name.endswith(".part") and ".tmp." not in f.name]
            full = [f for f in hits if "_preview" not in f.name]
            return (full or hits or [None])[0]

        for d, cards, old in zip(secs, self.cards, self.old):      # your choice of an earlier run comes back
            ids = mv.choice_for(saved, d) or []
            known = {mv.clip_id(c) for c in cards + old}
            for cid in ids:                           # (a new search finds other clips: add yours to the page)
                f = None if cid in known else saved_file(cid)
                if f and not mv.blocked(f):
                    cards.append(f)
                    d["scores"].setdefault(f, 1.0)
            again = sorted((c for c in cards + old if mv.clip_id(c) in ids), key=lambda c: ids.index(mv.clip_id(c)))
            if again:
                d["clips"] = again
        self.lens = saved.get("_lens", {})            # seconds you chose per clip last time
        self.mine = set()                             # clips you uploaded yourself
        for d, cards in zip(secs, self.cards):        # (kept when the page opens again after the final check)
            for c in MY_CLIPS.get(d["s"]["num"], []):
                if c.exists():
                    self.mine.add(c)
                    d["scores"][c] = 1.0
                    if c not in cards:
                        cards.insert(0, c)
                    if c not in d["clips"]:
                        d["clips"].append(c)
        self.saved_para = saved.get("_para", {})      # clips chosen under a paragraph last time
        self.saved_file = saved_file
        self.paras = [[] for _ in secs]               # per section: [{"p", "text", "terms", "cards"}]
        self.comfy = None                             # ComfyUI, open only after a 'Yapay zeka ile üret' click
        self.done = threading.Event()
        self.choice = None
        self.lock = threading.Lock()

    def search_paras(self, i, per_para=24.0):
        """Section i has '[gorsel: ... | ara: ...]' notes: every such paragraph gets its own search with its own
        words, so the page can show what will be on screen while that paragraph is spoken (the kohl paragraph
        gets kohl, not the section's pyramids). Clips found for one paragraph are not offered again below."""
        d, ctx = self.secs[i], self.ctx
        s = d["s"]
        terms = s.get("cue_terms") or {}
        if not terms:
            return
        paras = [p for p in s["text"].split("\n\n") if p.strip()]
        q = ctx["q"]
        bad = mv.section_style(s)[1]
        q.min_w = ctx["a"].min_width
        shown = {c for cards in self.cards for c in cards} | {c for sl in self.paras for x in sl for c in x["cards"]}
        mine = self.saved_para.get(s["id"], {})
        keep_style = q.style
        for p, words in sorted(terms.items()):
            note = (s.get("cues") or {}).get(p, "")
            # no 'wanted look' check here: one narrow note against the whole 'must not look like' list turned down
            # almost everything (a kohl-lined eye 'is not' a temple). The safety checks (modern objects, text,
            # brightness) still run; the clips are ranked by how close they are to the note, and you choose.
            q.style = None
            print(f"[{s['num']}] paragraph {p + 1}: {', '.join(words)}")
            mv.POOL_LOG.clear()
            with self.lock:
                mv.gather_clips(words, per_para, ctx["work"], ctx["sources"], ctx["keys"], q, ctx["max_clip"],
                                shown, ctx["durs"], None, None, 2.5)
            found = [c for c in dict.fromkeys(c for _, c in mv.POOL_LOG) if c not in shown]
            if note and mv.STYLE and found:
                t = mv.STYLE[0].texts([note])[0]
                rank = {c: float(v @ t) if (v := mv.picture_vec(c, ctx["work"])) is not None else -1.0 for c in found}
                found.sort(key=lambda c: -rank[c])
                for c in found:
                    d["scores"][c] = round(rank[c], 2)
            for cid, pp in mine.items():              # your choice of an earlier run comes back here
                if pp == p and not any(mv.clip_id(c) == cid for c in found):
                    f = self.saved_file(cid)
                    if f and not mv.blocked(f):
                        found.insert(0, f)
                        d["scores"].setdefault(f, 1.0)
            shown.update(found)
            text = " ".join(paras[p].split()[:28]) if p < len(paras) else ""
            self.paras[i].append({"p": p, "text": text, "terms": ", ".join(words), "cards": found[:8]})
            print(f"[{s['num']}] paragraph {p + 1}: {len(found[:8])} clip(s)")
        q.style = keep_style

    def para_slot(self, i, p):
        return next(x for x in self.paras[i] if x["p"] == p)

    def para_more(self, i, p, terms):
        """'Bu paragraf için bul': a new search for one paragraph (its own words, or the ones you typed)."""
        d, ctx = self.secs[i], self.ctx
        x = self.para_slot(i, p)
        words = [t.strip() for t in terms.split(",") if t.strip()] or [t.strip() for t in x["terms"].split(",")]
        note = (d["s"].get("cues") or {}).get(p, "")
        with self.lock:
            q = ctx["q"]
            keep = q.style
            q.style = None
            q.min_w = ctx["a"].min_width
            shown = {c for cards in self.cards for c in cards} | {c for sl in self.paras for y in sl for c in y["cards"]}
            print(f"[{d['s']['num']}] paragraph {p + 1}: searching {', '.join(words)}")
            mv.POOL_LOG.clear()
            mv.gather_clips(words, 30.0, ctx["work"], ctx["sources"], ctx["keys"], q, ctx["max_clip"], shown,
                            ctx["durs"], None, None, 2.5)
            q.style = keep
            new = [c for c in dict.fromkeys(c for _, c in mv.POOL_LOG) if c not in shown]
            if note and mv.STYLE and new:
                t = mv.STYLE[0].texts([note])[0]
                rank = {c: float(v @ t) if (v := mv.picture_vec(c, ctx["work"])) is not None else -1.0 for c in new}
                new.sort(key=lambda c: -rank[c])
                for c in new:
                    d["scores"][c] = round(rank[c], 2)
            x["cards"] += new
        print(f"[{d['s']['num']}] paragraph {p + 1}: {len(new)} new clip(s)")
        return {"cards": [dict(self.card(c, d, False), p=p) for c in new]}

    def para_ai(self, i, p, prompt):
        """'Yapay zeka ile üret': one picture drawn on this computer from the description you typed."""
        d, ctx = self.secs[i], self.ctx
        x = self.para_slot(i, p)
        prompt = prompt.strip() or (d["s"].get("cues") or {}).get(p, "")
        if not prompt:
            return {"error": "Bir tarif yaz (İngilizce daha iyi anlaşılır)."}
        try:
            from uretici import ai_gorsel
        except Exception as e:
            return {"error": f"Yapay zeka görsel aracı yüklenemedi: {e}"}
        if not ai_gorsel.available():
            return {"error": "Yapay zeka görsel aracı kurulu değil."}
        ai_gorsel.use_style(getattr(self.ctx.get("a"), "category", None))     # this video's look, not Egypt's
        work = Path(ctx["work"])
        n = sum(1 for c in x["cards"] if c.name.startswith("ai_"))
        out = work / "footage" / f"ai_{mv.short_hash(ai_gorsel.STYLE, prompt, n)}.png"
        with self.lock:                               # one picture at a time: the graphics card is never shared
            try:
                if self.comfy is not None and not ai_gorsel.ready():   # it stopped (crashed): open it again
                    self.comfy.__exit__(None, None, None)
                    self.comfy = None
                if self.comfy is None:                # opened on the first click, closed when you approve
                    self.comfy = ai_gorsel.Comfy().__enter__()
                ai_gorsel.make_all([(prompt, out, 2000 + 97 * p + n)], upscale=False)
            except Exception as e:
                return {"error": f"Görsel üretilemedi: {e}"}
        ctx["durs"][out] = math.inf
        mv.META[out] = {"source": "AI (FLUX.1 schnell, this computer)", "title": prompt, "credit": ""}
        mv.TRUSTED.add(out)
        d["scores"][out] = 1.0
        x["cards"].insert(0, out)
        print(f"[{d['s']['num']}] paragraph {p + 1}: AI picture made: {prompt[:60]}")
        return {"card": dict(self.card(out, d, True), p=p)}

    def ai_pictures(self, per_para=AI_PER_PARA):
        """Pictures drawn on this computer (FLUX.1 schnell) for every paragraph that has a picture note: put in
        front of that paragraph's stock clips, so a sentence stock cannot show (a kohl-lined eye, an alabaster
        perfume jar) still gets a matching picture. Only when ComfyUI is installed; a failure leaves the page as
        it is. Runs after every search, alone on the graphics card (ComfyUI opens, draws, closes)."""
        try:
            from uretici import ai_gorsel
        except Exception:
            return
        if not ai_gorsel.available():
            return
        ai_gorsel.use_style(getattr(self.ctx.get("a"), "category", None))     # this video's look, not Egypt's
        work = Path(self.ctx["work"])
        items, where, skipped, capped = [], [], 0, 0
        for i, sl in enumerate(self.paras):
            s, d = self.secs[i]["s"], self.secs[i]
            weak = []
            for x in sl:
                note = (s.get("cues") or {}).get(x["p"])
                if not note:
                    continue
                # only where stock has nothing that looks like the note (scores = CLIP closeness to the note)
                best = max([d["scores"].get(c, 0.0) for c in x["cards"]] or [0.0])
                if len([c for c in x["cards"] if d["scores"].get(c, 0.0) >= AI_GOOD_STOCK]) >= 2:
                    skipped += 1
                    continue
                weak.append((best, x, note))
            weak.sort(key=lambda t: t[0])                # weakest stock first
            capped += max(0, len(weak) - AI_MAX_PER_SECTION)
            for best, x, note in weak[:AI_MAX_PER_SECTION]:
                x["ai_why"] = "stokta uygun görüntü yok" if not x["cards"] else f"stok zayıf (en iyi uyum {best:.2f})"
                for v in range(per_para):
                    out = work / "footage" / f"ai_{mv.short_hash(ai_gorsel.STYLE, note, v)}.png"
                    items.append((note, out, 1000 + 97 * x["p"] + v))
                    where.append((i, x, out, note))
        print(f"AI pictures: {len(items)} paragraph(s) get one, {skipped} have good stock, "
              f"{capped} left to the page button (at most {AI_MAX_PER_SECTION} per section)")
        if not items:
            return
        print("  the graphics card is busy until they are done")
        try:
            with ai_gorsel.Comfy():
                ai_gorsel.make_all(items, upscale=False)      # upscaled after the page, only the chosen ones
                bad = self.ai_faults([out for _, out, _ in items])
                if bad:                                  # one more try with another seed, then left out
                    print(f"  {len(bad)} picture(s) drawn again (text on it, or another country/century)")
                    for out in bad:
                        out.unlink(missing_ok=True)
                        out.with_name(out.stem + "_raw.png").unlink(missing_ok=True)
                    again = [(n, o, s + 5000) for n, o, s in items if o in bad]
                    ai_gorsel.make_all(again, upscale=False)
                    for out in self.ai_faults([o for _, o, _ in again]):
                        print(f"  left out: {out.name}")
                        out.unlink(missing_ok=True)
                        out.with_name(out.stem + "_raw.png").unlink(missing_ok=True)
        except Exception as e:
            print(f"AI pictures stopped: {e} - the page opens with the stock clips")
        for i, x, out, note in reversed(where):       # (reversed + insert(0): picture 1 ends up first)
            if out.exists():
                d = self.secs[i]
                self.ctx["durs"][out] = math.inf
                mv.META[out] = {"source": "AI (FLUX.1 schnell, this computer)", "title": note, "credit": ""}
                mv.TRUSTED.add(out)
                d["scores"][out] = 1.0
                if out not in x["cards"]:
                    x["cards"].insert(0, out)

    def ai_faults(self, files):
        """AI pictures with made-up letters on them ('ARRV', 'Einish' on stone tablets) or of another country or
        century (the Great Wall, a Victorian carriage, a blonde princess - Nefertiti, 29 Oct). -> [path]"""
        from uretici import analiz
        work, category, bad = Path(self.ctx["work"]), self.ctx["a"].category, []
        for out in files:
            if not out.exists():
                continue
            old = work / "previews" / f"{out.stem}.jpg"         # (a drawn-again picture keeps its name)
            if old.exists() and old.stat().st_mtime < out.stat().st_mtime:
                old.unlink()
            sm = analiz.small_copy(out, work)
            try:
                with analiz.LOCKS["ocr"]:
                    found, _ = analiz.ocr_engine()(str(sm))
            except Exception:
                found = []
            letters = "".join(x[1] for x in (found or []) if float(x[2]) >= 0.5 and len(x[1].strip()) >= 2)
            why = analiz.forbidden_concept(sm, category, drawn=True) if category else ""
            if len(letters) >= 4 or why:            # (a lone 'NT' is usually hieroglyphs read as letters)
                print(f"  {out.name}: {why or 'letters ' + repr(letters[:30])}")
                bad.append(out)
        return bad

    def file_id(self, path):
        fid = hashlib.md5(str(path).encode()).hexdigest()[:12]
        self.files[fid] = Path(path)
        return fid

    def card(self, c, d, chosen, warn=""):
        durs, max_clip = self.ctx["durs"], self.ctx["max_clip"]
        dur = durs.get(c, 0) or 0
        if not dur and c.exists():                  # (clips of earlier videos / backups: measure them now)
            dur = durs[c] = (math.inf if c.suffix.lower() in mv.IMG_EXT else mv.duration(c)) or 0
        w, h = mv.probe_dims(c)
        m = mv.META.get(c, {})
        return {"id": self.file_id(c), "preview": self.file_id(preview(c, self.ctx["work"])),
                "still": c.suffix.lower() in mv.IMG_EXT, "name": c.name, "res": f"{w}x{h}",
                "source": "senin videon" if c in self.mine else m.get("source", "").split(" (")[0],
                "score": round(d["scores"].get(c, 0), 2), "chosen": chosen, "warn": warn,
                "full": m.get("full_url", ""), "used": ", ".join(mv.used_in(c)),
                "secs": round(min(mv.STILL_SECS[0], max_clip) if dur == math.inf
                              else self.lens.get(mv.clip_id(c), min(dur, max_clip)), 1),   # photos: 8 s
                "max": 0 if dur == math.inf else int(dur)}                               # usable seconds

    def safe_cards(self, clips, make):
        """Cards for the page; a clip whose preview cannot be made at all is left out (not the whole page)."""
        out = []
        for c in clips:
            try:
                out.append(make(c))
            except Exception as e:
                print(f"  left out of the page (file cannot be read): {Path(c).name} ({str(e)[:80]})")
                mv.BLOCKED.append(Path(c).stem.lower())
        return out

    def data(self):
        out = []
        for i, d in enumerate(self.secs):
            # a picture shown under a paragraph is not shown again among the section's general cards (it was,
            # after a reopened page: the counter added it twice - '50 klip, 418 sn' for 33 clips)
            in_para = {c for x in self.paras[i] for c in x["cards"]}
            general = [c for c in self.cards[i] if c not in in_para]
            starts = mv.PARA_START.get(d["s"]["num"], {})          # paragraph -> seconds from the section start
            nxt = sorted(starts)

            def para_secs(pi):
                if pi not in starts:
                    return 0
                later = [starts[k] for k in nxt if k > pi]
                return round((later[0] if later else d["length"]) - starts[pi], 1)
            out.append({"i": i, "num": d["s"]["num"], "title": d["s"]["title"], "length": round(d["length"], 1),
                        "text": " ".join(d["s"]["text"].split()[:40]), "voice": self.file_id(d["wav"]),
                        "terms": ", ".join(d["queries"]),
                        "cards": self.safe_cards(general, lambda c: self.card(c, d, c in d["clips"])),
                        "old": self.safe_cards(self.old[i], lambda c: self.card(c, d, c in d["clips"])),
                        "order": [self.file_id(c) for c in d["clips"]],
                        "paras": [{"p": x["p"], "text": x["text"], "terms": x["terms"], "secs": para_secs(x["p"]),
                                   "note": (d["s"].get("cues") or {}).get(x["p"], ""), "why": x.get("ai_why", ""),
                                   "cards": self.safe_cards(x["cards"], lambda c, x=x: dict(self.card(c, d, mv.clip_id(c) in
                                                            {k for k, v in self.saved_para.get(d["s"]["id"], {}).items()
                                                             if v == x["p"]}), p=x["p"]))}
                                  for x in self.paras[i]]})
        return out

    def retake(self, i):
        """Record section i again (every paragraph gets a new take)."""
        d, ctx = self.secs[i], self.ctx
        with self.lock:
            _, _, checks = mv.synth_section(d["s"]["num"], d["s"]["text"], ctx["work"], ctx["a"], ctx["lex"])
            for _, wav in checks:
                for f in mv.para_files(wav):
                    f.unlink(missing_ok=True)
            wav, length, _ = mv.synth_section(d["s"]["num"], d["s"]["text"], ctx["work"], ctx["a"], ctx["lex"])
            copy = wav.with_name(f"{wav.stem}_take{hashlib.md5(str(length).encode()).hexdigest()[:6]}.wav")
            shutil.copy2(wav, copy)                   # new name: the browser must not play the old take
            d["wav"], d["length"] = wav, length
            return {"voice": self.file_id(copy), "length": round(length, 1)}

    def more(self, i, terms, miss=0.0):
        """Search new candidates for section i (same terms, or the English terms you typed).
        miss = seconds of pictures the section still lacks: about twice that is searched (at least 45 s).
        Every new clip that passed the checks is shown (they are downloaded already), best first."""
        d, ctx = self.secs[i], self.ctx
        with self.lock:
            q = ctx["q"]
            q.style = mv.section_style(d["s"])
            q.min_w = ctx["a"].min_width
            queries = [t.strip() for t in terms.split(",") if t.strip()] or \
                list(dict.fromkeys(d["queries"] + ctx["fallback"]))
            shown = {c for cards in self.cards for c in cards}
            print(f"[{d['s']['num']}] searching more clips: {', '.join(queries)}")
            mv.POOL_LOG.clear()
            mv.gather_clips(queries, max(45.0, 2 * miss), ctx["work"], ctx["sources"], ctx["keys"], q,
                            ctx["max_clip"], shown, ctx["durs"], None, q.style, 1.0)
            new = []
            for score, c in sorted(mv.POOL_LOG, key=lambda x: -x[0]):
                if c not in shown and c not in new:
                    new.append(c)
                    d["scores"][c] = score
            self.cards[i] += new
            print(f"[{d['s']['num']}] {len(new)} new clip(s) on the page")
            return {"cards": [self.card(c, d, False) for c in new]}

    def upload(self, i, name, data):
        """Your own video/photo for section i: kept as it is (cropped to 16:9), marked as chosen."""
        d, ctx = self.secs[i], self.ctx
        ext = Path(name).suffix.lower()
        if ext not in mv.VIDEO_EXT | mv.IMG_EXT | {".avi", ".m4v"}:
            return {"error": "Bu dosya türü desteklenmiyor (mp4, mov, mkv, webm, jpg, png)."}
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(name).stem)[:60]
        dest = ctx["work"] / "footage" / f"user_{hashlib.md5(data[:1 << 20]).hexdigest()[:8]}_{safe}{ext}"
        dest.write_bytes(data)
        w, h = mv.probe_dims(dest)
        if not w:
            dest.unlink(missing_ok=True)
            return {"error": "Dosya okunamadı (bozuk ya da desteklenmeyen bir video)."}
        still = ext in mv.IMG_EXT
        dur = math.inf if still else mv.duration(dest)
        if not still and dur < 1:
            return {"error": "Video çok kısa ya da okunamadı."}
        warns = []
        if min(w, h * 16 / 9) < 1920:
            warns.append(f"1080p altı ({w}x{h})")
        if abs(w / max(h, 1) - 16 / 9) > 0.02:
            warns.append("16:9 değil, kırpılacak")
        ctx["durs"][dest] = dur
        mv.META[dest] = {"source": "your own clip", "title": name, "credit": ""}
        d["scores"][dest] = 1.0
        self.mine.add(dest)
        self.cards[i].append(dest)
        MY_CLIPS.setdefault(d["s"]["num"], []).append(dest)
        mv.TRUSTED.add(dest)
        print(f"[{d['s']['num']}] your own clip added: {name} ({w}x{h})")
        return {"card": self.card(dest, d, True, " · ".join(warns))}


PAGE = r"""<!doctype html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Video onayı</title>
<style>
:root{--bg:#121417;--card:#1d2126;--text:#e8eaed;--muted:#9aa0a6;--ok:#2ea043;--warn:#d29922;--line:#30363d}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,Segoe UI,sans-serif}
header{position:sticky;top:0;z-index:5;background:#0d0f12ee;border-bottom:1px solid var(--line);padding:12px 20px;
display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header h1{font-size:18px;margin:0 12px 0 0}
main{padding:16px 20px 80px;max-width:1500px;margin:auto}
section{border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:16px 0;background:#16191d}
section h2{margin:0 0 4px;font-size:17px}
.text{color:var(--muted);font-size:14px;margin:4px 0 10px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px}
.count{font-weight:600}.count.ok{color:var(--ok)}.count.warn{color:var(--warn)}.count.bad{color:#f85149}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px}
.cardx{background:var(--card);border:3px solid #444;border-radius:8px;overflow:hidden;cursor:pointer;position:relative}
.cardx.on{border-color:var(--ok)}
.cardx.old{border-style:dashed}
.oldhead{margin:14px 0 6px;color:var(--muted);font-size:14px}
.para{border-top:1px solid var(--line);padding:10px 0 12px}
.ptext{font-size:15px;margin-bottom:2px}
.prow{margin:6px 0}.prow input.pq{min-width:240px}.prow input.pai{min-width:360px;flex:1}
.cardx video,.cardx img{width:100%;aspect-ratio:16/9;object-fit:cover;display:block;background:#000}
.meta{padding:6px 8px;font-size:12px;color:var(--muted)}
.meta .w{color:var(--warn)}
.badge{position:absolute;top:6px;left:6px;background:#000a;color:#fff;font-size:12px;padding:2px 7px;border-radius:10px}
.cardx.on .badge{background:var(--ok)}
.mv{position:absolute;top:30px;left:6px;display:none;gap:4px}.cardx.on.inpara .mv{display:flex}
.mv button{padding:1px 8px;font-size:13px;background:#000c;border:1px solid #fff6}
.big{position:absolute;top:6px;right:6px;background:#000c;color:#fff;border:1px solid #fff6;border-radius:6px;
font-size:16px;line-height:1;padding:5px 8px}
.big:hover{background:#2b3138}
button{background:#2b3138;color:var(--text);border:1px solid var(--line);border-radius:6px;padding:7px 12px;cursor:pointer;font-size:14px}
button.main{background:var(--ok);border-color:var(--ok);font-weight:600;padding:9px 18px}
button:disabled{opacity:.5;cursor:wait}
input[type=text]{background:#0d0f12;color:var(--text);border:1px solid var(--line);border-radius:6px;padding:7px 10px;
min-width:280px;font-size:14px}
.hint{color:var(--muted);font-size:13px}
#done{display:none;padding:40px;text-align:center;font-size:18px}
#modal{display:none;position:fixed;inset:0;z-index:20;background:#000e;align-items:center;justify-content:center;
flex-direction:column;gap:10px}
#modal video,#modal img{max-width:94vw;max-height:84vh;background:#000}
#modal .bar{display:flex;gap:12px;align-items:center;color:var(--muted);font-size:14px}
</style></head><body>
<header><h1>Video onayı</h1>
<span class="hint">Yeşil = videoda kullanılacak, numara = videodaki sırası (tıklama sıran). Karta tıkla: çıkar / ekle. Üzerine gel: önizleme. ⤢ = büyük izle.</span>
<span style="flex:1"></span>
<label>Fon müziği <audio controls preload="none" src="/file?id=__MUSIC__"></audio></label>
<label><input type="checkbox" id="music" checked> müzik olsun</label>
<button class="main" id="go">Onayla ve videoyu üret</button></header>
<main id="m"></main><div id="done">Seçimin alındı. Video üretiliyor, bu sayfayı kapatabilirsin.<br>
<span class="hint">İlerlemeyi komut penceresinden takip edebilirsin.</span></div>
<div id="modal"><div id="mbox"></div><div class="bar"><span id="minfo"></span>
<button id="mclose">Kapat (Esc)</button></div></div>
<script>
const S = __DATA__;
const m = document.getElementById('m');
function esc(t){const d=document.createElement('div');d.textContent=t;return d.innerHTML}
function cover(sec){   // t: seconds as chosen, m: seconds the clips can give at most (photos 1.5x)
  let t=0,m=0,n=0;
  sec.cards.forEach(c=>{if(c.chosen){n++;t+=c.secs;m+=c.still?c.secs*1.5:Math.max(c.max||0,c.secs)}});
  return {t,m,n};
}
function count(sec){
  const el=document.getElementById('c'+sec.i), {t,m,n}=cover(sec), L=sec.length;
  let msg=`Bölüm ${L} sn — seçili ${n} klip, ${t.toFixed(0)} sn görüntü`;
  el.className='count';
  // (under 2 s difference is only rounding and frame timing: not worth a warning)
  if(n===0){msg+=' — klip seç'; el.classList.add('bad');}
  else if(t>=L-2){el.classList.add('ok');}
  else if(m>=L-2){msg+=` — ${(L-t).toFixed(0)} sn eksik: klipler biraz daha uzun gösterilecek, sorun değil`; el.classList.add('warn');}
  else {msg+=` — ${(L-t).toFixed(0)} sn eksik; klipler uzatılsa bile ${(L-m).toFixed(0)} sn kalıyor: o kadar süre bir klip tekrar edecek. Klip eklemen iyi olur.`; el.classList.add('bad');}
  el.textContent=msg;
  (sec.paras||[]).forEach(x=>pcount(sec,x));
}
function pcount(sec,x){  // one paragraph: is it covered by the pictures chosen under it? (3 Nov: 1-2 picks for a
  const el=document.getElementById(`pc${sec.i}_${x.p}`); if(!el||!x.secs) return;   // 25 s paragraph = repeats)
  let n=0,t=0,m=0;
  sec.cards.forEach(c=>{if(c.chosen&&c.p===x.p){n++;t+=c.secs;m+=c.still?c.secs*1.5:Math.max(c.max||0,c.secs)}});
  const L=x.secs; el.className='count pcount';
  if(n===0){el.textContent=`Paragraf ${L.toFixed(0)} sn — bu paragrafa görsel seçilmedi: bölümün genel adaylarından doldurulur`;el.classList.add('warn');}
  else if(t>=L-2){el.textContent=`Paragraf ${L.toFixed(0)} sn — ${n} görsel, ${t.toFixed(0)} sn: yeterli`;el.classList.add('ok');}
  else if(m>=L-2){el.textContent=`Paragraf ${L.toFixed(0)} sn — ${n} görsel, ${t.toFixed(0)} sn: biraz uzun gösterilecek, sorun değil`;el.classList.add('ok');}
  else {const need=Math.max(1,Math.ceil((L-m)/8));
    el.textContent=`Paragraf ${L.toFixed(0)} sn — ${n} görsel, en fazla ${m.toFixed(0)} sn: ${(L-m).toFixed(0)} sn eksik, görseller tekrar eder ya da başka paragraflardan görsel gelir — ${need} görsel daha seç`;
    el.classList.add('bad');}
}
function openBig(c){
  const box=document.getElementById('mbox');
  box.innerHTML = c.still ? `<img src="/file?id=${c.id}">`
    : `<video src="${c.full || '/file?id='+c.id}" controls autoplay muted loop></video>`;
  document.getElementById('minfo').textContent=`${c.name} · ${c.res} · ${c.source}`
    + (c.full ? ' · 4K hâli internetten oynatılıyor' : '');
  document.getElementById('modal').style.display='flex';
}
function closeBig(){document.getElementById('mbox').innerHTML='';document.getElementById('modal').style.display='none'}
document.getElementById('mclose').onclick=closeBig;
document.getElementById('modal').onclick=e=>{if(e.target.id==='modal')closeBig()};
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeBig()});
function renumber(sec){        // under a paragraph: shown in the order you clicked them (1., 2., 3. inside it)
  sec.cards.forEach(c=>{ if(!c.el) return;
    const mine=sec.order.filter(id=>{const k=sec.cards.find(x=>x.id===id); return k&&k.chosen&&k.p===c.p});
    const n=mine.indexOf(c.id);
    c.el.querySelector('.badge').textContent = !c.chosen || n<0 ? 'yedek'
      : (c.p!==undefined ? `${n+1}. sıra` : 'seçili');
    c.el.classList.toggle('inpara', c.p!==undefined && mine.length>1); });
}
function addCard(sec,c,grid,first){
  const k=document.createElement('div'); k.className='cardx'+(c.chosen?' on':'');
  const media = c.still ? `<img src="/file?id=${c.preview}" loading="lazy">`
    : `<video muted loop playsinline preload="none" src="/file?id=${c.preview}"></video>`;
  c.el=k; if(c.chosen && !sec.order.includes(c.id)) sec.order.push(c.id);
  k.innerHTML=`${media}<span class="badge">yedek</span><span class="mv"><button class="up" title="Bu paragrafta bir sıra öne">◀</button><button class="dn" title="Bu paragrafta bir sıra arkaya">▶</button></span><button class="big" title="Büyük izle">⤢</button>
    <div class="meta">${esc(c.source)} · ${c.res} · <span class="sx">${c.secs}</span> sn · uyum ${c.score}${c.still?' · fotoğraf':''}
    ${c.warn?`<br><span class="w">⚠ ${esc(c.warn)}</span>`:''}</div>`;
  const v=k.querySelector('video');
  if(v){k.onmouseenter=()=>v.play().catch(()=>{});k.onmouseleave=()=>v.pause();}
  k.querySelector('.big').onclick=e=>{e.stopPropagation();openBig(c)};
  const move=(e,d)=>{e.stopPropagation();                 // swap with the neighbour in this paragraph's order
    const mine=sec.order.filter(id=>{const x=sec.cards.find(q=>q.id===id); return x&&x.chosen&&x.p===c.p});
    const i=mine.indexOf(c.id), j=i+d; if(i<0||j<0||j>=mine.length) return;
    const a=sec.order.indexOf(mine[i]), b=sec.order.indexOf(mine[j]);
    [sec.order[a],sec.order[b]]=[sec.order[b],sec.order[a]];
    const other=sec.cards.find(q=>q.id===mine[j]).el;            // the cards change places on the page too
    if(d<0) other.before(k); else other.after(k);
    renumber(sec);};
  k.querySelector('.up').onclick=e=>move(e,-1);
  k.querySelector('.dn').onclick=e=>move(e,1);
  if(!c.still && c.max > Math.min(c.secs,15) + 3){        // longer clip: choose how long it is shown
    const def=Math.min(c.max,15), sel=document.createElement('select');
    [...new Set([def,20,30,45,60,c.secs,c.max])].filter(x=>x>=def&&x<=c.max).sort((a,b)=>a-b).forEach(x=>{
      const o=document.createElement('option'); o.value=x;
      o.textContent = x===c.max ? `tamamı (${x} sn)` : `${x} sn`; if(x===c.secs) o.selected=true; sel.appendChild(o)});
    sel.onclick=e=>e.stopPropagation();
    sel.onchange=()=>{c.secs=+sel.value; k.querySelector('.sx').textContent=c.secs; count(sec)};
    const m=k.querySelector('.meta'); m.append(' · göster: '); m.appendChild(sel);
  }
  if(c.p===undefined && sec.paras && sec.paras.length){   // a general card: put it under a paragraph of your choice
    const ps=document.createElement('select');
    ps.innerHTML='<option value="">Paragrafa ata…</option>'+sec.paras.map(x=>`<option value="${x.p}">Paragraf ${x.p+1}</option>`).join('');
    ps.onclick=e=>e.stopPropagation();
    ps.onchange=()=>{ if(ps.value==='') return;
      c.p=+ps.value; const to=document.getElementById(`pg${sec.i}_${c.p}`);
      if(!c.chosen){c.chosen=true;k.classList.add('on');}
      sec.order=sec.order.filter(x=>x!==c.id); sec.order.push(c.id);   // last in that paragraph's order
      if(to){const none=to.querySelector('.pnone'); if(none) none.remove(); to.appendChild(k);}
      ps.remove(); renumber(sec); count(sec); };
    k.querySelector('.meta').append(document.createElement('br'), ps);
  }
  k.onclick=()=>{c.chosen=!c.chosen;k.classList.toggle('on',c.chosen);
    sec.order=sec.order.filter(x=>x!==c.id); if(c.chosen) sec.order.push(c.id);
    renumber(sec);count(sec);};
  if(first) grid.prepend(k); else grid.appendChild(k);
  renumber(sec);
}
S.forEach(sec=>{
  sec.order=(sec.order||[]).slice();     // chosen clips in video order (saved order comes back)
  const box=document.createElement('section');
  box.innerHTML=`<h2>${sec.num}. ${esc(sec.title)}</h2><div class="text">${esc(sec.text)} …</div>
   <div class="row"><audio controls preload="none" id="v${sec.i}" src="/file?id=${sec.voice}"></audio>
   <button id="r${sec.i}">Bu bölümü yeniden seslendir</button>
   <span class="count" id="c${sec.i}"></span></div>
   <div class="row"><input type="text" id="t${sec.i}" placeholder="Başka arama (İngilizce) — boş bırak: aynı terimler">
   <button id="mo${sec.i}">Daha fazla klip bul</button>
   <button id="up${sec.i}">Kendi videomu / fotoğrafımı ekle</button>
   <input type="file" id="f${sec.i}" accept="video/*,image/*" style="display:none">
   <span class="hint" id="h${sec.i}">Arama terimleri: ${esc(sec.terms)}</span></div>
   <div id="pp${sec.i}"></div>
   <div class="oldhead" id="gh${sec.i}"></div>
   <div class="grid" id="g${sec.i}"></div>
   <div class="oldhead" id="oh${sec.i}"></div><div class="grid" id="o${sec.i}"></div>`;
  m.appendChild(box);
  const g=document.getElementById('g'+sec.i);
  if(sec.paras && sec.paras.length){      // one row per paragraph: what is on screen while it is spoken
    const pp=document.getElementById('pp'+sec.i);
    sec.paras.forEach(x=>{
      const b=document.createElement('div'); b.className='para';
      b.innerHTML=`<div class="ptext"><b>Paragraf ${x.p+1}:</b> ${esc(x.text)} …</div>
        <div class="hint">aranan: ${esc(x.terms)} — bu paragraf okunurken ekranda olmasını istediğini seç
        ${x.why?` · yapay zeka görseli üretildi (${esc(x.why)})`:''}</div>
        <div class="row prow">
          <input type="text" class="pq" placeholder="Bu paragraf için arama (İngilizce) — boş: aynı terimler">
          <button class="pmore">Bu paragraf için bul</button>
          <input type="text" class="pai" value="${esc(x.note||'')}" title="Yapay zeka tarifi (İngilizce)">
          <button class="pgen">Yapay zeka ile üret</button>
          <span class="hint pst"></span></div>
        <div class="count pcount" id="pc${sec.i}_${x.p}"></div>
        <div class="grid pgrid" id="pg${sec.i}_${x.p}"></div>`;
      pp.appendChild(b);
      const pg=b.querySelector('.pgrid'), st=b.querySelector('.pst');
      if(!x.cards.length) pg.innerHTML='<span class="hint pnone">Bu paragraf için uygun klip bulunamadı.</span>';
      x.cards.forEach(c=>{sec.cards.push(c);addCard(sec,c,pg,false)});
      b.querySelector('.pmore').onclick=async e=>{
        const bt=e.target; bt.disabled=true; bt.textContent='Aranıyor…'; st.textContent='';
        const q=encodeURIComponent(b.querySelector('.pq').value);
        const j=await (await fetch(`/pmore?i=${sec.i}&p=${x.p}&q=${q}`,{method:'POST'})).json();
        const none=pg.querySelector('.pnone'); if(none && j.cards.length) none.remove();
        j.cards.forEach(c=>{sec.cards.push(c);addCard(sec,c,pg,true)});
        st.textContent = j.cards.length ? `${j.cards.length} yeni klip (en başta)` : 'Yeni klip bulunamadı — başka kelime dene';
        bt.disabled=false; bt.textContent='Bu paragraf için bul';
      };
      b.querySelector('.pgen').onclick=async e=>{
        const bt=e.target; bt.disabled=true; bt.textContent='Üretiliyor… (~1,5 dk)'; st.textContent='';
        const q=encodeURIComponent(b.querySelector('.pai').value);
        const j=await (await fetch(`/pai?i=${sec.i}&p=${x.p}&q=${q}`,{method:'POST'})).json();
        if(j.error){ st.textContent='⚠ '+j.error; }
        else { const none=pg.querySelector('.pnone'); if(none) none.remove();
               sec.cards.push(j.card); addCard(sec,j.card,pg,true); count(sec); st.textContent='Görsel eklendi ve seçildi.'; }
        bt.disabled=false; bt.textContent='Yapay zeka ile üret';
      };
    });
    document.getElementById('gh'+sec.i).textContent='Bölümün genel adayları (paragrafa bağlı değil, montaj en uygun yere koyar):';
  }
  sec.cards.forEach(c=>addCard(sec,c,g,false));
  if(sec.old.length){
    document.getElementById('oh'+sec.i).textContent='Daha önce kullandıklarımız (bu bölümle ilgili) — istersen tıklayıp ekle:';
    const og=document.getElementById('o'+sec.i);
    sec.old.forEach(c=>{sec.cards.push(c);addCard(sec,c,og,false);og.lastChild.classList.add('old');
      og.lastChild.querySelector('.meta').insertAdjacentHTML('beforeend',`<br>daha önce: ${esc(c.used||'kütüphane')}`)});
  }
  count(sec);
  document.getElementById('r'+sec.i).onclick=async e=>{
    const b=e.target; b.disabled=true; b.textContent='Seslendiriliyor…';
    const r=await fetch('/retake?i='+sec.i,{method:'POST'}); const j=await r.json();
    sec.length=j.length; const a=document.getElementById('v'+sec.i); a.src='/file?id='+j.voice; a.play();
    b.disabled=false; b.textContent='Bu bölümü yeniden seslendir'; count(sec);
  };
  document.getElementById('mo'+sec.i).onclick=async e=>{
    const b=e.target, h=document.getElementById('h'+sec.i);
    b.disabled=true; b.textContent='Aranıyor… (birkaç dakika sürebilir)';
    const t=encodeURIComponent(document.getElementById('t'+sec.i).value);
    const miss=Math.max(0, sec.length-cover(sec).t);          // only search for what is missing
    const j=await (await fetch(`/more?i=${sec.i}&q=${t}&miss=${miss.toFixed(0)}`,{method:'POST'})).json();
    j.cards.forEach(c=>{sec.cards.push(c);addCard(sec,c,g,true)});
    h.textContent = j.cards.length ? `${j.cards.length} yeni klip eklendi (en başta).`
                                   : 'Yeni uygun klip bulunamadı — başka bir arama terimi dene.';
    b.disabled=false; b.textContent='Daha fazla klip bul';
  };
  const fi=document.getElementById('f'+sec.i);
  document.getElementById('up'+sec.i).onclick=()=>fi.click();
  fi.onchange=async()=>{
    const file=fi.files[0]; if(!file) return;
    const b=document.getElementById('up'+sec.i), h=document.getElementById('h'+sec.i);
    b.disabled=true; b.textContent='Yükleniyor…';
    const j=await (await fetch(`/upload?i=${sec.i}&name=${encodeURIComponent(file.name)}`,{method:'POST',body:file})).json();
    if(j.error){ h.textContent='⚠ '+j.error; }
    else { sec.cards.push(j.card); addCard(sec,j.card,g,true); count(sec);
           h.textContent='Videon eklendi ve seçildi.' + (j.card.warn?' Uyarı: '+j.card.warn:''); }
    b.disabled=false; b.textContent='Kendi videomu / fotoğrafımı ekle'; fi.value='';
  };
});
document.getElementById('go').onclick=async()=>{
  const empty=S.filter(s=>!s.cards.some(c=>c.chosen));
  if(empty.length){alert('Her bölümde en az bir klip seçili olmalı: '+empty.map(s=>s.num).join(', '));return}
  const short=S.filter(s=>{const {m,n}=cover(s);return n>0 && m<s.length-2});
  if(short.length && !confirm('Şu bölümlerde görüntü yetmiyor, bazı klipler tekrar edecek: '+short.map(s=>s.num).join(', ')+'. Yine de devam?'))return;
  const body={music:document.getElementById('music').checked,
    sections:Object.fromEntries(S.map(s=>[s.i,s.order.filter(id=>s.cards.some(c=>c.id===id&&c.chosen))])),
    lens:Object.fromEntries(S.flatMap(s=>s.cards.filter(c=>c.chosen&&!c.still).map(c=>[c.id,c.secs]))),
    para:Object.fromEntries(S.map(s=>[s.i,Object.fromEntries(s.cards.filter(c=>c.chosen&&c.p!==undefined).map(c=>[c.id,c.p]))]))};
  await fetch('/done',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  m.style.display='none'; document.querySelector('header').style.display='none';
  document.getElementById('done').style.display='block';
};
</script></body></html>"""

CTYPES = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
          ".mkv": "video/x-matroska", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
          ".wav": "audio/wav", ".mp3": "audio/mpeg"}


def make_handler(page, music_id):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, code, body, ctype, extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, obj):
            self.send(200, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json")

        def do_GET(self):
            url = urlparse(self.path)
            if url.path == "/":
                body = PAGE.replace("__DATA__", json.dumps(page.data(), ensure_ascii=False)) \
                           .replace("__MUSIC__", music_id)
                return self.send(200, body.encode("utf-8"), "text/html; charset=utf-8")
            if url.path == "/file":
                f = page.files.get(parse_qs(url.query).get("id", [""])[0])
                if not f or not f.exists():
                    return self.send(404, b"not found", "text/plain")
                ctype = CTYPES.get(f.suffix.lower(), "application/octet-stream")
                size = f.stat().st_size
                rng = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
                try:
                    if rng:                           # lets the big player jump around in large videos
                        start = int(rng.group(1) or 0)
                        end = min(int(rng.group(2) or size - 1), size - 1, start + (8 << 20) - 1)
                        with open(f, "rb") as fh:
                            fh.seek(start)
                            body = fh.read(end - start + 1)
                        return self.send(206, body, ctype, {"Accept-Ranges": "bytes",
                                                            "Content-Range": f"bytes {start}-{end}/{size}"})
                    return self.send(200, f.read_bytes(), ctype, {"Accept-Ranges": "bytes"})
                except (ConnectionError, OSError):
                    return                            # the browser stopped loading (e.g. player closed)
            self.send(404, b"not found", "text/plain")

        def do_POST(self):
            url = urlparse(self.path)
            args = parse_qs(url.query)
            i = int(args.get("i", ["0"])[0])
            n = int(self.headers.get("Content-Length", 0))
            if url.path == "/retake":
                return self.send_json(page.retake(i))
            if url.path == "/pmore":
                return self.send_json(page.para_more(i, int(args.get("p", ["0"])[0]), unquote(args.get("q", [""])[0])))
            if url.path == "/pai":
                return self.send_json(page.para_ai(i, int(args.get("p", ["0"])[0]), unquote(args.get("q", [""])[0])))
            if url.path == "/more":
                return self.send_json(page.more(i, unquote(args.get("q", [""])[0]),
                                                float(args.get("miss", ["0"])[0] or 0)))
            if url.path == "/upload":
                data = self.rfile.read(n)
                return self.send_json(page.upload(i, unquote(args.get("name", ["video.mp4"])[0]), data))
            if url.path == "/done":
                page.choice = json.loads(self.rfile.read(n) or b"{}")
                self.send(200, b"ok", "text/plain")
                page.done.set()
                return
            self.send(404, b"not found", "text/plain")
    return Handler


def full_versions(picked, cards, ctx, num):
    """Swap preview copies for the 4K files (downloaded now). A refused one is left out (the others are shown a bit
    longer); a backup only when nothing of yours is left - a 'backup' was a card you had just taken out (3 Nov)."""
    final, tried, refused = [], set(picked), []
    for c in picked:
        full, why = mv.fetch_full(c, ctx["q"], ctx["durs"], sharp=False)   # you saw it: no second blur test
        if full:
            final.append(full)
            continue
        print(f"[{num}] {c.name}: {why} - left out")
        refused.append(c)
    for c in (refused if not final else []):
        print(f"[{num}] nothing of your choice is left - a backup for {c.name}")
        for b in cards:
            if b in tried:
                continue
            tried.add(b)
            fb, why_b = mv.fetch_full(b, ctx["q"], ctx["durs"])
            if fb and fb not in final:
                final.append(fb)
                print(f"[{num}]   -> {fb.name}")
                break
    return final


def review(secs, ctx):
    """The approval step: called by make_video.py after every section is prepared."""
    a, work = ctx["a"], ctx["work"]
    print("\nPreparing the approval page (previews of the clips) ...")
    total = sum(d["length"] for d in secs)
    seed = int(hashlib.md5("".join(s["text"] for s in ctx["sections"]).encode()).hexdigest()[:8], 16)
    music, _, note = mv.build_music_bed(total, a, work, ctx["fs_key"], seed) if a.music != "none" else (None, [], "")
    page = Page(secs, ctx)
    for i in range(len(secs)):                        # paragraph searches ([gorsel: ... | ara: ...] notes)
        page.search_paras(i)
    page.ai_pictures()                                # then AI pictures for the same paragraphs (graphics card)
    music_id = page.file_id(music) if music else ""
    page.data()                                       # makes all previews before the page opens
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(page, music_id))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"Approval page: {url}\n(opening it in your browser; the program waits until you press the button)")
    if not os.environ.get("ONAY_NO_BROWSER"):          # (set only by automatic tests)
        webbrowser.open(url)
    page.done.wait()
    server.shutdown()
    if page.comfy is not None:
        page.comfy.__exit__(None, None, None)
    choice = page.choice or {}
    if not choice.get("music", True):
        a.music = "none"
    try:                                              # AI pictures: only the ones you chose are upscaled
        from uretici import ai_gorsel
        ai_gorsel.finish([page.files[x] for ids in choice.get("sections", {}).values() for x in ids
                          if x in page.files and page.files[x].name.startswith("ai_")])
    except Exception as e:
        print(f"AI pictures: not upscaled ({e}) - the drawn copies are used")
    for i, d in enumerate(secs):
        ids = choice.get("sections", {}).get(str(i)) or []
        for x, seconds in choice.get("lens", {}).items():        # seconds you chose per clip
            if x in page.files and float(seconds or 0) > 0.5:
                mv.PER_CLIP[mv.clip_id(page.files[x])] = float(seconds)
        picked = [page.files[x] for x in ids if x in page.files]
        removed = [c for c in d["clips"] if c not in picked]       # compared before the 4K swap
        para_pick = {base_id(page.files[x]): p for x, p in choice.get("para", {}).get(str(i), {}).items()
                     if x in page.files}
        picked = full_versions(picked, page.cards[i], ctx, d["s"]["num"])
        if d["s"].get("cue_terms"):                   # paragraph choice, by the id of the file the video uses
            PARA_PICKS[d["s"]["id"]] = {mv.clip_id(c): para_pick[base_id(c)] for c in picked if base_id(c) in para_pick}
        if picked:
            for c in removed:                         # you did not want it: not offered again in this run
                mv.BLOCKED.append(c.stem.lower())
            d["clips"] = picked
            mv.APPROVED.update(picked)
            print(f"[{d['s']['num']}] your choice: {len(picked)} clip(s)"
                  + (f", {len(removed)} taken out" if removed else ""))
    if page.choice_file:                              # remembered: a restart opens the page with this choice
        f = page.choice_file                          # keep the choice of sections not on this page
        saved = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        mv.remember_choice(saved, secs)
        saved["_lens"] = {**saved.get("_lens", {}), **mv.PER_CLIP}
        saved["_music"] = bool(choice.get("music", True))          # 'music on/off' on the page (montaj uses it)
        saved["_para"] = {**saved.get("_para", {}), **PARA_PICKS}
        mv.PARA_CHOICE.update(PARA_PICKS)
        page.choice_file.write_text(json.dumps(saved), encoding="utf-8")
    print("Thanks - building the video from your choice ...\n")


def main():
    if "--library" not in sys.argv:
        sys.argv.append("--library")               # clips you approved go to the library
    if "--preview-first" not in sys.argv:
        sys.argv.append("--preview-first")         # small copies first, 4K only for your choice
    mv.REVIEW = review
    mv.main()


if __name__ == "__main__":
    main()
