"""'kurgu: remotion' in [SETTINGS] (or --kurgu remotion): the editing layer on top of the normal montage.
  - stills move in 2.5D: every pixel is shifted by its own depth (Depth Anything V2 Small on the processor,
    modeller/derinlik/da2_small), so near things slide past far things while the camera drifts
  - a seamless Remotion loop of drifting dust + soft vignette lies over the whole video (atmosfer)
  - a soft warm light leak (Remotion) lies over the cut where a new fact / paragraph begins (isik)
Graphic scenes stay where the script asks for them ([remotion: ...], uretici/remotion_sahne.py).
Everything runs on the processor."""
import json
import os
import subprocess
from pathlib import Path

from .ortak import HERE, short_hash

REMOTION = HERE / "remotion"
COMFY_PY = HERE / "ai_gorsel" / "ComfyUI_windows_portable" / "python_embeded" / "python.exe"
DEPTH_MODEL = HERE / "modeller" / "derinlik" / "da2_small"
ATMOS_SECS = 20.0
LEAK_SECS = 2.6
NEW_FILES = {"Sablonlar.tsx", "Sunum.tsx", "SunumVeri.tsx"}
PARALLAX_KEY = "1"            # change when the 2.5D motion changes (old still shots are then redrawn)


def on(a):
    return str(getattr(a, "kurgu", "") or "").lower() in ("remotion", "evet", "yes", "1", "true", "on")


def _code_key():
    """Hash of the scene code: a cached render is redrawn when it changes. Root.tsx only registers the scenes (and
    the 'bas' delay, which changes nothing when bas is 0): its 9 Nov version (root_anahtar.txt) stands in for it,
    so adding the delay did not redraw every finished scene."""
    import hashlib
    h = hashlib.sha1()
    for f in sorted((REMOTION / "src").glob("*.ts*")):
        if f.name in NEW_FILES:
            continue                                # (new scene files do not change the editing pieces)
        h.update((REMOTION / "root_anahtar.txt").read_bytes() if f.name == "Root.tsx" else f.read_bytes())
    return h.hexdigest()[:10]


def render_jobs(jobs, log=print):
    """[{'id', 'props', 'out', 'alpha'}] -> rendered with one bundle (remotion/toplu.mjs). Missing outputs = failed."""
    todo = [j for j in jobs if not Path(j["out"]).exists()]
    if not todo:
        return
    jf = REMOTION / f"jobs_{short_hash(*[j['out'] for j in todo])}.json"
    jf.write_text(json.dumps([{**j, "out": str(j["out"])} for j in todo], ensure_ascii=False), encoding="utf-8")
    log(f"  kurgu: Remotion draws {len(todo)} piece(s) on the processor ...")
    r = subprocess.run(["node", "toplu.mjs", str(jf)], cwd=REMOTION, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    jf.unlink(missing_ok=True)
    for line in (r.stdout or "").splitlines():
        if line.startswith("FAIL"):
            log("  kurgu: " + line)
    if r.returncode:
        log(f"  kurgu: Remotion stopped: {(r.stderr or '')[-300:]}")


def overlays(work, log=print):
    """-> (atmosphere loop .mov, light leak .mov); either may be None when Remotion failed."""
    d = Path(work) / "kurgu"
    d.mkdir(parents=True, exist_ok=True)
    k = _code_key()
    atm, leak = d / f"atmosfer_{k}.mov", d / f"isik_{k}.mov"
    render_jobs([{"id": "atmosfer", "props": {"seconds": ATMOS_SECS}, "out": atm, "alpha": True},
                 {"id": "isik", "props": {"seconds": LEAK_SECS}, "out": leak, "alpha": True}], log)
    return (atm if atm.exists() else None), (leak if leak.exists() else None)


def depth_maps(pictures, work, log=print):
    """{picture: depth png} for the pictures (made once, kept in work/kurgu/derinlik/)."""
    if not (DEPTH_MODEL / "config.json").exists() or not COMFY_PY.exists():
        return {}
    d = Path(work) / "kurgu" / "derinlik"
    d.mkdir(parents=True, exist_ok=True)
    want = {p: d / f"d_{short_hash(str(p), Path(p).stat().st_size)}.png" for p in pictures if Path(p).exists()}
    todo = [(p, q) for p, q in want.items() if not q.exists()]
    if todo:
        lst = d / f"liste_{short_hash(*[str(q) for _, q in todo])}.txt"
        lst.write_text("\n".join(f"{p}\t{q}" for p, q in todo), encoding="utf-8")
        log(f"  kurgu: depth of {len(todo)} picture(s) (processor) ...")
        env = {**os.environ, "CUDA_VISIBLE_DEVICES": "", "HIP_VISIBLE_DEVICES": ""}
        subprocess.run([str(COMFY_PY), str(HERE / "uretici" / "derinlik_cli.py"), str(lst)], env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
        lst.unlink(missing_ok=True)
    return {p: q for p, q in want.items() if q.exists()}


def leak_times(cut_times, marks, length):
    """Where a light leak goes: on the cut nearest to each fact/paragraph start (marks), or - without marks - on
    every fourth cut. -> [seconds of the leak's middle]"""
    if marks:
        out = []
        for t0, _ in marks[::2]:                    # every second fact: on every one it became a habit
            near = min(cut_times, key=lambda c: abs(c - t0), default=None)
            t = near if near is not None and abs(near - t0) < 4.0 else t0
            if 2.0 < t < length - 2.0 and all(abs(t - o) > 6.0 for o in out):
                out.append(t)
        return out
    return [t for i, t in enumerate(cut_times) if i % 4 == 3 and 2.0 < t < length - 2.0]
