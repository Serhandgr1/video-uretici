"""Search the pictures while the voice is still being made (no graphics card, low priority).

    python -m uretici.on_arama --script metin.txt

The voice step of onayli_paket_yap.bat keeps the graphics card busy for an hour or more. This runs the same
section and paragraph searches in the meantime, on the processor and the internet only, and saves what it finds
(downloaded previews, checks, bolumler.json). When the picture step starts, it finds everything ready and only
the AI pictures and the approval page are left. Nothing is chosen, no voice is made, no video is built.

It stops by itself when the picture step of the package starts (both would write the same files), and waits
while free memory is low."""
import ctypes
import json
import os
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import make_video as mv          # noqa: E402
import onayli_video as ov        # noqa: E402

MIN_FREE_GB = 2.0
WORDS_PER_S = 2.95               # own voice (Firavun: 4797 words in 27 min)
_STOP = []


def free_gb():
    class MS(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                    ("avail", ctypes.c_ulonglong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                    ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ax", ctypes.c_ulonglong)]
    m = MS()
    m.len = ctypes.sizeof(MS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.avail / 2 ** 30


def picture_step_started(log, since):
    """The package log says the picture step began after we started."""
    try:
        lines = log.read_text(encoding="utf-8", errors="ignore").splitlines()[-40:]
    except OSError:
        return False
    return any("Görüntü seçimi: başlıyor" in l and l[1:9] >= since for l in lines)


def save(work):
    for _ in range(3):
        try:
            mv.write_safely(work / "probe_cache.json", json.dumps(mv.PROBES))
            mv.save_json(work / "rejected.json", sorted(mv.REJECTED))
            return
        except RuntimeError:                         # a dict changed while it was written: try again
            time.sleep(1)


def main():
    script = Path(sys.argv[sys.argv.index("--script") + 1]).resolve()
    log = ROOT / "videolar" / script.stem / "paket_log.txt"
    since = time.strftime("%H:%M:%S")
    work = ROOT / "work"

    def fake_voice(num, text, *_a, **_k):           # length from the word count: no voice is made here
        return None, len(text.split()) / WORDS_PER_S + 2.0, []

    mv.synth_section = fake_voice
    real_gather = mv.gather_clips

    def gather(*args, **kw):
        while free_gb() < MIN_FREE_GB and not _STOP:
            print(f"(on arama: only {free_gb():.1f} GB memory free - waiting)")
            time.sleep(30)
        if _STOP:
            return []
        return real_gather(*args, **kw)

    mv.gather_clips = gather

    def review(secs, ctx):
        page = ov.Page(secs, ctx)
        for i in range(len(secs)):
            if _STOP:
                break
            page.search_paras(i)
        save(Path(ctx["work"]))
        print("on arama: all paragraph searches done")
        os._exit(0)

    mv.REVIEW = review

    def watch():
        while True:
            time.sleep(20)
            if picture_step_started(log, since):
                print("on arama: the picture step of the package started - stopping here")
                _STOP.append(1)
                time.sleep(5)
                save(work)
                os._exit(0)

    threading.Thread(target=watch, daemon=True).start()
    sys.argv = [sys.argv[0], "--script", str(script), "--stage", "footage", "--library", "--preview-first"]
    mv.main()


if __name__ == "__main__":
    main()
