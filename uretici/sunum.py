r"""A document (Word .docx, PDF, Markdown, .txt) -> an animated presentation video (Remotion composition 'sunumveri').

  sunum_yap.bat belge.docx                 automatic: the document's structure becomes the scenes, then the video
  sunum_yap.bat belge.pdf --sadece-plan    only the scene plan (sunum\<ad>\plan.json) - edit it, then:
  sunum_yap.bat belge.pdf --plan sunum\<ad>\plan.json            the video from that plan
  sunum_yap.bat belge.pdf --plan ... --kareler                   one still per scene + kontrol.jpg (no video)
  sunum_yap.bat belge.docx --cikar         only the extracted text (sunum\<ad>\icerik.md), for the /sunum skill

Automatic mode follows the structure (headings -> section cards, lists -> bullet scenes, tables -> table scenes,
code -> typed code). It does not summarise: for a designed presentation (short text, cards, flow diagrams) Claude
writes the plan with the /sunum skill (.claude/skills/sunum/SKILL.md), using the same scene types.
Scene types and fields: remotion/src/SunumVeri.tsx, example: sunum/ORNEK_PLAN.json. Processor only."""
import argparse
import html
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REMOTION = ROOT / "remotion"
OUT = ROOT / "sunum"
FPS = 30


# ---------- reading ----------
def _xml_text(x):
    x = re.sub(r"<w:tab/>", "    ", x)
    x = re.sub(r"<w:br[^>]*/>", "\n", x)
    return html.unescape("".join(re.findall(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>", x.replace("\n", "<w:t>\n</w:t>"))))


def read_docx(path):
    """-> blocks [{'k': h1/h2/h3/p/li/oli/code/table, 't': text, 'rows': [[...]]}] in document order."""
    x = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8")
    body = x[x.find("<w:body>"):]
    blocks = []
    for m in re.finditer(r"<w:tbl>.*?</w:tbl>|<w:p[ >].*?</w:p>", body, re.S):
        el = m.group(0)
        if el.startswith("<w:tbl>"):
            rows = []
            for r in re.findall(r"<w:tr[ >].*?</w:tr>", el, re.S):
                cells = [" ".join(_xml_text(p).split()) for p in re.findall(r"<w:tc>.*?</w:tc>", r, re.S)]
                if any(cells):
                    rows.append(cells)
            if rows:
                blocks.append({"k": "table", "rows": rows})
            continue
        st = (re.search(r'<w:pStyle w:val="([^"]+)"', el) or [None, ""])[1].lower()
        t = _xml_text(el).strip("\n")
        if not t.strip():
            continue
        mono = re.search(r'w:ascii="(Consolas|Courier New|Cascadia[^"]*|Menlo|Monaco)"', el)
        if st in ("title", "heading1", "baslik1"):
            k = "h1"
        elif st in ("heading2", "baslik2"):
            k = "h2"
        elif st.startswith("heading") or st == "baslik3":
            k = "h3"
        elif st in ("code", "kod", "sourcecode", "htmlpreformatted") or mono:
            k = "code"
        elif "<w:numPr>" in el or st in ("listparagraph", "listbullet", "listnumber"):
            k = "oli" if st == "listnumber" or re.match(r"^\s*\d+[.)]\s", t) else "li"
        else:
            k = "p"
        if k != "code":
            t = " ".join(t.split())
        if k == "code" and blocks and blocks[-1]["k"] == "code":
            blocks[-1]["t"] += "\n" + t
        else:
            blocks.append({"k": k, "t": t})
    return blocks


def read_pdf(path):
    from pypdf import PdfReader
    lines = []
    pages = [[l.rstrip() for l in (pg.extract_text() or "").splitlines()] for pg in PdfReader(str(path)).pages]
    # page headers/footers ('Kılavuz · 2', 'Sayfa 3'): the same line, numbers aside, on many pages - left out
    key = lambda l: re.sub(r"\d+", "#", l.strip().lower())
    count = {}
    for pg in pages:
        for k in {key(l) for l in pg if l.strip()}:
            count[k] = count.get(k, 0) + 1
    many = {k for k, n in count.items() if len(pages) >= 3 and n >= max(3, len(pages) * 0.3)}
    for pg in pages:
        lines += [l for l in pg if key(l) not in many] + [""]
    # a line going on with a small letter belongs to the line before it (a heading-looking first half)
    joined = []
    for l in lines:
        s = l.strip()
        if joined and joined[-1].strip() and s[:1].islower() and not re.match(r"^[•\-\*▪●◦]", s):
            joined[-1] = joined[-1].rstrip() + " " + s
        else:
            joined.append(l)
    lines = joined
    blocks, para = [], []

    def flush():
        if para:
            blocks.append({"k": "p", "t": " ".join(" ".join(para).split())})
            para.clear()
    for i, l in enumerate(lines):
        s = l.strip()
        if not s:
            flush()
            continue
        if re.match(r"^[•\-\*▪●◦]\s+", s):
            flush()
            blocks.append({"k": "li", "t": re.sub(r"^[•\-\*▪●◦]\s+", "", s)})
        elif re.match(r"^\d+[.)]\s+\S", s) and len(s) < 220:
            flush()
            blocks.append({"k": "oli", "t": re.sub(r"^\d+[.)]\s+", "", s)})
        elif len(s) < 70 and not s.endswith((".", ",", ";", ":")) and (i + 1 < len(lines)) and len(s.split()) <= 9 \
                and s[:1].isupper():
            flush()
            blocks.append({"k": "h2" if not any(b["k"] == "h1" for b in blocks) and i < 3 else "h3", "t": s})
        else:
            if blocks and blocks[-1]["k"] in ("li", "oli") and not para and s[:1].islower():
                blocks[-1]["t"] += " " + s                  # a wrapped list item
            else:
                para.append(s)
    flush()
    if blocks and blocks[0]["k"] in ("h2", "h3"):
        blocks[0]["k"] = "h1"
    return blocks


def read_md(path):
    blocks, code, buf = [], None, []
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    i = 0

    def flush():
        if buf:
            blocks.append({"k": "p", "t": " ".join(" ".join(buf).split())})
            buf.clear()
    while i < len(lines):
        l = lines[i]
        s = l.strip()
        if s.startswith("```"):
            flush()
            if code is None:
                code = []
            else:
                blocks.append({"k": "code", "t": "\n".join(code)})
                code = None
        elif code is not None:
            code.append(l)
        elif s.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                if not re.match(r"^\s*\|?\s*:?-{2,}", lines[i]):
                    rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            blocks.append({"k": "table", "rows": rows})
            continue
        elif re.match(r"^#{1,6}\s", s):
            flush()
            n = len(s) - len(s.lstrip("#"))
            blocks.append({"k": "h1" if n == 1 else "h2" if n == 2 else "h3", "t": s.lstrip("#").strip()})
        elif re.match(r"^[-*+]\s+", s):
            flush()
            blocks.append({"k": "li", "t": re.sub(r"^[-*+]\s+", "", s)})
        elif re.match(r"^\d+[.)]\s+", s):
            flush()
            blocks.append({"k": "oli", "t": re.sub(r"^\d+[.)]\s+", "", s)})
        elif not s:
            flush()
        else:
            buf.append(s)
        i += 1
    flush()
    for b in blocks:                                        # **bold** and `code` marks
        if "t" in b and b["k"] != "code":
            b["t"] = re.sub(r"\*\*(.+?)\*\*|`(.+?)`", lambda m: m.group(1) or m.group(2), b["t"])
    return blocks


def read_any(path):
    ext = Path(path).suffix.lower()
    if ext == ".docx":
        return read_docx(path)
    if ext == ".pdf":
        return read_pdf(path)
    if ext in (".md", ".markdown", ".txt"):
        return read_md(path)
    sys.exit(f"Bu dosya türü okunamıyor: {ext} (docx, pdf, md, txt)")


def as_markdown(blocks):
    """The extracted content as plain Markdown (what the /sunum skill reads)."""
    out = []
    for b in blocks:
        k = b["k"]
        if k == "table":
            r = b["rows"]
            out += ["| " + " | ".join(r[0]) + " |", "|" + "---|" * len(r[0])] + ["| " + " | ".join(x) + " |" for x in r[1:]] + [""]
        elif k == "code":
            out += ["```", b["t"], "```", ""]
        elif k in ("h1", "h2", "h3"):
            out += ["#" * int(k[1]) + " " + b["t"], ""]
        elif k == "li":
            out.append("- " + b["t"])
        elif k == "oli":
            out.append("1. " + b["t"])
        else:
            out += [b["t"], ""]
    return "\n".join(out).strip() + "\n"


# ---------- automatic plan (structure only, no summarising) ----------
def _short(t, n=170):
    t = " ".join(str(t).split())
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def _sentences(t):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ0-9\"'(])", t) if s.strip()]


def auto_plan(blocks, name):
    title = next((b["t"] for b in blocks if b["k"] == "h1"), name)
    first_p = next((b["t"] for b in blocks if b["k"] == "p"), "")
    scenes = [{"tur": "kapak", "baslik": _short(title, 90), "alt": _short(_sentences(first_p)[0], 110) if first_p else ""}]
    h2, h3, buf, buf_kind, sec_no = "", "", [], None, 0
    kick = lambda: (h2 or "").upper()[:48]

    def flush():
        nonlocal buf, buf_kind
        if not buf:
            return
        last = scenes[-1] if scenes else {}
        if len(buf) <= 2 and last.get("tur") in ("tablo", "kod", "bolum") and not last.get("not") and not last.get("alt"):
            # one or two sentences right after a table, code or section card: its note, not a scene of their own
            last["alt" if last["tur"] == "bolum" else "not"] = _short(" ".join(x.replace("::", ": ") for x in buf), 230)
            buf, buf_kind = [], None
            return
        for i in range(0, len(buf), 5):
            part = buf[i:i + 5]
            scenes.append({"tur": "maddeler", "ust": kick(), "baslik": _short(h3 or h2 or title, 70),
                           "maddeler": part, "numarali": buf_kind == "oli", "_h2": _short(h2 or title, 70)})
        buf, buf_kind = [], None
    seen_title = False
    for b in blocks:
        k = b["k"]
        if k == "h1":
            if seen_title:
                flush()
                h2, h3 = b["t"], ""
                sec_no += 1
                scenes.append({"tur": "bolum", "no": str(sec_no), "baslik": _short(b["t"], 70)})
            seen_title = True
        elif k == "h2":
            flush()
            h2, h3 = b["t"], ""
            sec_no += 1
            scenes.append({"tur": "bolum", "no": str(sec_no), "baslik": _short(b["t"], 70)})
        elif k == "h3":
            flush()
            h3 = b["t"]
        elif k in ("li", "oli"):
            buf_kind = k if buf_kind in (None, k) else "karisik"     # one scene per heading, lists and text together
            t = b["t"]
            m = re.match(r"^([^:—–]{3,60})[:—–]\s+(.+)$", t)      # 'Kısa ad: açıklama' -> bold + rest
            buf.append(f"{m.group(1).strip()}::{_short(m.group(2), 120)}" if m else _short(t, 160))
        elif k == "p":
            if b["t"] == first_p and len(scenes) == 1:
                continue
            buf_kind = "p" if buf_kind in (None, "p") else "karisik"
            buf += [_short(s, 170) for s in _sentences(b["t"])[:1]]     # the first sentence carries the point
        elif k == "table":
            note = ""
            if 0 < len(buf) <= 2:                       # a short lead-in sentence becomes this scene's note
                note = _short(" ".join(x.replace("::", ": ") for x in buf), 230)
                buf, buf_kind = [], None
            flush()
            rows = [r[:4] for r in b["rows"]]
            head, body = rows[0], rows[1:]
            # a column of commands / paths is shown in the code font (most of its cells must look like one)
            cmd = re.compile(r"(^|\s)(/plugin|claude mcp|npx |uvx |npm |pip |git |gh |~/|\./|\.claude/)|\.(md|json|sh|ya?ml)\b|https?://")
            mono = next((j for j in range(len(head)) if body and sum(bool(cmd.search(r[j])) for r in body if j < len(r))
                         >= max(2, (len(body) * 3 + 4) // 5)), -1)
            # long cells: fewer rows per scene, so the table never runs off the screen
            per = 8 if max((sum(len(c) for c in r) for r in body), default=0) < 90 else 5 if len(head) <= 3 else 4
            for i in range(0, max(1, len(body)), per):
                scenes.append({"tur": "tablo", "ust": kick(), "baslik": _short(h3 or h2 or "Tablo", 70),
                               "basliklar": [_short(c, 40).upper() for c in head],
                               "satirlar": [[_short(c, 90) for c in r] for r in body[i:i + per]], "kod_sutun": mono,
                               **({"not": note} if note and i == 0 else {})})
        elif k == "code":
            note = ""
            if 0 < len(buf) <= 2:                       # a short lead-in sentence becomes this scene's note
                note = _short(" ".join(x.replace("::", ": ") for x in buf), 230)
                buf, buf_kind = [], None
            flush()
            lines = b["t"].split("\n")                     # long code: at most 16 lines per scene
            for i in range(0, len(lines), 16):
                scenes.append({"tur": "kod", "ust": kick(), "baslik": _short(h3 or h2 or "Örnek", 70),
                               "kod": "\n".join(l[:95] for l in lines[i:i + 16]), **({"not": note} if note and i == 0 else {})})
    flush()
    # small bullet scenes of one section (sub-headings with a single paragraph) become one scene: 'Alt başlık::cümle'
    merged = []
    for s in scenes:
        prev = merged[-1] if merged else None
        small = lambda x: x.get("tur") == "maddeler" and len(x.get("maddeler", [])) <= 2 and not x.get("numarali")
        if prev is not None and small(s) and small(prev) and prev.get("ust") == s.get("ust")                 and len(prev["maddeler"]) + len(s["maddeler"]) <= 5:
            if not prev.get("_birlesik"):
                prev["maddeler"] = [m if "::" in m or prev["baslik"] == (prev.get("ust") or "").title() else f"{prev['baslik']}::{m}"
                                    for m in prev["maddeler"]]
                prev["baslik"], prev["_birlesik"] = prev.get("_h2") or prev["baslik"], True
            prev["maddeler"] += [m if "::" in m else f"{s['baslik']}::{m}" for m in s["maddeler"]]
            continue
        merged.append(s)
    for s in merged:
        s.pop("_birlesik", None)
        s.pop("_h2", None)
    merged.append({"tur": "kapanis", "baslik": _short(title, 90), "alt": "Teşekkürler."})
    return {"baslik": title, "sahneler": merged}


# ---------- rendering ----------
def _words(v):
    if isinstance(v, str):
        return len(v.split())
    if isinstance(v, list):
        return sum(_words(x) for x in v)
    if isinstance(v, dict):
        return sum(_words(x) for x in v.values())
    return 0


def scene_secs(s):
    """The same as sahneSure() in SunumVeri.tsx."""
    if s.get("sure"):
        return s["sure"]
    if s["tur"] == "kapak":
        return 9
    if s["tur"] == "bolum":
        return 6
    return max(8, min(45, round(7 + _words({k: v for k, v in s.items() if k != "tur"}) / 2.6)))


def check_plan(plan):
    types = {"kapak", "bolum", "maddeler", "kartlar", "tablo", "kod", "akis", "dongu", "katmanlar", "kapanis"}
    bad = [f"{i + 1}: '{s.get('tur')}'" for i, s in enumerate(plan.get("sahneler", [])) if s.get("tur") not in types]
    if bad:
        sys.exit("Bilinmeyen sahne türü: " + ", ".join(bad) + f"  (geçerli: {', '.join(sorted(types))})")


def render_video(plan, out):
    out = Path(out).resolve()                              # node runs in remotion/: relative paths would point there
    out.parent.mkdir(parents=True, exist_ok=True)
    jf = out.parent / "jobs.json"
    jf.write_text(json.dumps([{"id": "sunumveri", "props": {"plan": plan}, "out": str(out), "alpha": False}], ensure_ascii=False),
                  encoding="utf-8")
    secs = sum(scene_secs(s) for s in plan["sahneler"])
    print(f"Video çiziliyor: {len(plan['sahneler'])} sahne, {secs / 60:.1f} dk (işlemcide, yaklaşık {secs * 2.2 / 60:.0f} dk sürer) ...", flush=True)
    r = subprocess.run(["node", "toplu.mjs", str(jf)], cwd=REMOTION)
    if r.returncode or not out.exists():
        sys.exit("Video çizilemedi (yukarıdaki hataya bak). İlk kurulumda: cd remotion && npm install")
    print(f"Hazır: {out}")


def render_stills(plan, folder):
    folder = Path(folder).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("kare_*.jpg"):                   # stills of an earlier plan (our own files)
        old.unlink()
    pf = folder / "props.json"
    pf.write_text(json.dumps({"plan": plan}, ensure_ascii=False), encoding="utf-8")
    frames, at = [], 0
    for s in plan["sahneler"]:
        n = round(scene_secs(s) * FPS)
        frames.append(at + int(n * 0.8))                    # late in the scene: everything has come in
        at += n
    print(f"Kontrol kareleri: {len(frames)} sahne ...", flush=True)
    r = subprocess.run(["node", "kareler.mjs", "sunumveri", str(folder), ",".join(map(str, frames)), str(pf)], cwd=REMOTION)
    if r.returncode:
        sys.exit("Kareler çizilemedi. İlk kurulumda: cd remotion && npm install")
    try:
        import cv2
        import numpy as np
        ims = [cv2.resize(cv2.imread(str(f)), (640, 360)) for f in sorted(folder.glob("kare_*.jpg"))]
        while len(ims) % 4:
            ims.append(np.zeros_like(ims[0]))
        cv2.imwrite(str(folder / "kontrol.jpg"), np.vstack([np.hstack(ims[i:i + 4]) for i in range(0, len(ims), 4)]))
        print(f"Kontrol sayfası: {folder / 'kontrol.jpg'}")
    except Exception as e:                                   # opencv missing: the single stills are there anyway
        print(f"(kontrol sayfası yapılamadı: {e}; tek tek kareler: {folder})")


def main():
    ap = argparse.ArgumentParser(description="Belgeden animasyonlu sunum videosu")
    ap.add_argument("belge", help="docx, pdf, md ya da txt")
    ap.add_argument("--plan", help="bu sahne planını (JSON) kullan; yoksa belgenin yapısından otomatik plan")
    ap.add_argument("--sadece-plan", action="store_true", help="sadece plan.json yaz")
    ap.add_argument("--cikar", action="store_true", help="sadece belgenin metnini icerik.md olarak çıkar")
    ap.add_argument("--kareler", action="store_true", help="video yerine her sahneden bir kontrol karesi")
    ap.add_argument("--out", help="video dosyası (varsayılan: sunum\\<ad>\\<ad>.mp4)")
    a = ap.parse_args()
    src = Path(a.belge)
    if not src.exists():
        sys.exit(f"Belge bulunamadı: {src}")
    name = re.sub(r"[^\w\-]+", "_", src.stem, flags=re.U).strip("_")[:60] or "sunum"
    folder = OUT / name
    folder.mkdir(parents=True, exist_ok=True)
    if a.plan:
        plan = json.loads(Path(a.plan).read_text(encoding="utf-8-sig"))
    else:
        blocks = read_any(src)
        (folder / "icerik.md").write_text(as_markdown(blocks), encoding="utf-8")
        if a.cikar:
            print(f"Metin çıkarıldı: {folder / 'icerik.md'}  ({len(blocks)} parça)")
            return
        plan = auto_plan(blocks, src.stem)
        (folder / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Otomatik plan: {folder / 'plan.json'}  ({len(plan['sahneler'])} sahne)")
        if a.sadece_plan:
            return
    check_plan(plan)
    if a.kareler:
        render_stills(plan, folder / "kareler")
        return
    render_video(plan, Path(a.out) if a.out else folder / f"{name}.mp4")


if __name__ == "__main__":
    main()
