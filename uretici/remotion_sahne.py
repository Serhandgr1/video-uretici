"""Remotion scenes in a video: [remotion: <type> key=value ...] above a paragraph of the script.

  [remotion: karsilastirma baslik="Taç yüzeyden sıcak" a="Yüzey" a_deger=5500 a_metin="5.500 °C" b="Taç" b_deger=2000000 b_metin="milyonlarca °C" log=evet]
  [remotion: sayac baslik="En hızlı araç" deger=690000 birim="km/saat"]
  [remotion: dalga baslik="Güneş titreşir" not="Her beş dakikada bir"]
  [remotion: karakter yas=5 hareket=zipla kask=evet]        (hareket: dur, yuru, zipla, bak, el)
  [remotion: yorunge baslik="Eve giden yol" not="İki gezegen 26 ayda bir yaklaşır"]
  [remotion: baslik baslik="Sol 1" ust="MARS • YIL 2061"]

The montage draws the scene over the FIRST picture/clip you chose for that paragraph on the approval page (the
background) and shows it for the whole paragraph instead of the paragraph's clips. The scene is rendered once
(work/footage/rm_<hash>.mp4) by the Remotion project in remotion/ - on the processor, never the graphics card.
"""
import hashlib
import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path

from .ortak import HERE, IMG_EXT, duration, short_hash

REMOTION = HERE / "remotion"
NEW_TYPES = {"boyut", "halka", "noktalar", "zaman", "isaret", "sinyal", "daktilo", "rota"}   # remotion/src/Sablonlar.tsx
NEW_FILES = {"Sablonlar.tsx", "Sunum.tsx", "SunumVeri.tsx"}
BOOLS = {"kask", "ince", "log", "figur", "alan", "net"}
TYPES = {"dalga", "karsilastirma", "sayac", "karakter", "yorunge", "baslik"} | NEW_TYPES
YES = {"evet", "yes", "true", "1", "e"}


def available():
    return (REMOTION / "node_modules" / "remotion").is_dir() and shutil.which("npx") is not None


def parse(spec):
    """'sayac deger=690000 birim="km/saat"' -> ('sayac', {'deger': 690000.0, 'birim': 'km/saat'})"""
    parts = shlex.split(spec.replace("“", '"').replace("”", '"'), posix=True)
    if not parts or parts[0].lower() not in TYPES:
        return None, {}
    props = {}
    for p in parts[1:]:
        k, sep, v = p.partition("=")
        if not sep:
            continue
        k = k.strip().lower()
        if v.lower() in YES and (k in BOOLS or not v.isdigit()):
            props[k] = True
        elif v.lower() in {"hayir", "hayır", "no", "false", "0", "h"} and k in BOOLS:
            props[k] = False
        else:
            try:
                props[k] = float(v) if k not in {"baslik", "ust", "not", "a", "b", "a_metin", "b_metin", "birim", "on", "metin", "alt", "etiket", "olaylar", "bas_etiket", "son_etiket", "mesafe", "renk"} else v
            except ValueError:
                props[k] = v
    return parts[0].lower(), props


def _code_key(kind=None):
    """Hash of the scene code: a cached render is redrawn when it changes. Root.tsx only registers the scenes (and
    the 'bas' delay, which changes nothing when bas is 0): its 9 Nov version (root_anahtar.txt) stands in for it,
    so adding the delay did not redraw every finished scene."""
    import hashlib
    h = hashlib.sha1()
    for f in sorted((REMOTION / "src").glob("*.ts*")):
        if f.name in ("Sunum.tsx", "SunumVeri.tsx") or (f.name in NEW_FILES and kind not in NEW_TYPES):
            continue                                # (a new template file does not redraw the older scenes)
        h.update((REMOTION / "root_anahtar.txt").read_bytes() if f.name == "Root.tsx" else f.read_bytes())
    return h.hexdigest()[:10]


def render(spec, seconds, bg, work, log=print, bas=0.0):
    """The scene as an mp4 of `seconds` (a little longer is fine: the montage cuts it). bg: Path or None.
    -> Path, or None when the spec is wrong or Remotion is not installed / failed (the paragraph then simply
    keeps its chosen clips)."""
    kind, props = parse(spec)
    if kind is None:
        log(f"  remotion: unknown scene '{spec[:40]}' - the paragraph keeps its pictures")
        return None
    if not available():
        log("  remotion: not installed (remotion/node_modules) - the paragraph keeps its pictures")
        return None
    props["seconds"] = round(float(seconds), 2)
    if bas > 0:
        props["bas"] = round(float(bas), 2)     # graphic starts this late (Root.tsx)
    if bg is not None and Path(bg).exists():
        bg = Path(bg)
        pub = REMOTION / "public" / "bg"
        pub.mkdir(parents=True, exist_ok=True)
        dst = pub / f"{short_hash(str(bg), bg.stat().st_size)}{bg.suffix.lower()}"
        if not dst.exists():
            try:
                os.link(bg, dst)                    # same disk: no copy
            except OSError:
                shutil.copy2(bg, dst)
        props["bg"] = f"bg/{dst.name}"
        if bg.suffix.lower() not in IMG_EXT:
            props["bgVideo"] = True
            props["bgSeconds"] = round(duration(bg) or 10.0, 2)
    out = Path(work) / "footage" / f"rm_{short_hash(kind, json.dumps(props, sort_keys=True), _code_key(kind))}.mp4"
    if out.exists() and out.stat().st_size > 10000:
        return out
    pf = REMOTION / f"props_{out.stem}.json"
    pf.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")
    tmp = out.with_name(out.stem + ".part.mp4")
    log(f"  remotion: rendering '{kind}' ({seconds:.0f} s) on the processor ...")
    r = subprocess.run([shutil.which("npx"), "remotion", "render", "src/index.ts", kind, str(tmp), f"--props={pf.name}",
                        "--jpeg-quality=95", "--crf=14", "--x264-preset=slow", "--concurrency=4", "--log=error"],
                       cwd=REMOTION, capture_output=True, text=True, encoding="utf-8", errors="replace")
    pf.unlink(missing_ok=True)
    if r.returncode != 0 or not tmp.exists():
        log(f"  remotion: FAILED for '{kind}': {(r.stderr or r.stdout)[-400:]}")
        tmp.unlink(missing_ok=True)
        return None
    tmp.replace(out)
    return out


def scene_seconds(starts, p, length, min_para=8.0):
    """How long paragraph p is on screen: until the next paragraph that is long enough to get its own
    pictures (shorter ones are joined to the one before them by the montage, so the scene covers them too)."""
    order = sorted(starts)
    t0 = starts[p]
    nxt = [k for k in order if starts[k] > t0]
    end = length
    for k, i in enumerate(nxt):
        t1 = starts[nxt[k + 1]] if k + 1 < len(nxt) else length
        if t1 - starts[i] >= min_para:
            end = starts[i]
            break
    return max(1.0, end - t0)
