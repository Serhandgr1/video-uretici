"""Shared settings, caches, paths, downloads, small helpers."""
import argparse
import asyncio
import hashlib
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path



class Rx:
    """A regular expression that the settings of a video can replace later (all modules see the new one)."""
    def __init__(self, rx):
        self.rx = rx

    def __getattr__(self, name):
        return getattr(self.rx, name)



FPS = 30
ASPECT = 16 / 9
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm"}
IMG_EXT = {".jpg", ".jpeg", ".png"}
AUDIO_EXT = {".mp3", ".wav", ".ogg", ".m4a", ".flac"}
HEADER_PREFIX = re.compile(r"^(SECTION|PART|SCENE|B[ÖO]L[ÜU]M|KISIM|SAHNE)[\s_]*(\d+\s*[:.\-]?|[:.\-])\s*", re.I)
FALLBACK_QUERIES = "milky way night sky, starry night sky, night sky stars, nebula, star field, galaxy"
FALLBACK_AMBIENT = ["soft night wind", "night ambience"]
ELLIPSIS = re.compile(r"\s*(?:\.\s*){3,}|\s*…")

# Words that say nothing about the content; ignored when checking if a result matches a search term.
FILLER = {"the", "and", "of", "a", "an", "in", "on", "with", "for", "from", "at", "over", "through", "into",
          "4k", "8k", "hd", "uhd", "1080p", "cinematic", "seamless", "loop", "background", "footage", "video",
          "concept", "ambient", "ambience", "serene", "peaceful", "calm", "gentle", "relaxing", "relaxation",
          "sleep", "beautiful", "slow", "soft", "quiet", "dark", "deep", "subtle", "atmospheric", "3d"}

PROBES, META, DISABLED, BLOCKED = {}, {}, set(), []
HERE = Path(__file__).resolve().parent.parent      # the project folder (this file is in uretici/)
CLIP_START = {}          # seconds skipped at the start of a video (intro, logo, title card)
# Wikimedia asks for a User-Agent with a way to reach the author; generic ones get "429 Too many requests" sooner
UA = {"User-Agent": "sleep-video-maker/1.1 (https://github.com/Serhandgr1/video-uretici; personal video project)"}
# Commons licences that allow commercial use without share-alike: public domain, CC0, CC BY.
COMMONS_OK = re.compile(r"^(public domain|pd|cc0|cc[ -]?zero|cc[ -]by(?![ -]?(sa|nc|nd))([ -][\d.]+)?)$", re.I)


def norm(s):
    """Lower-case that treats Turkish I/İ/ı and English i alike, so both languages match."""
    return s.replace("İ", "i").replace("I", "i").lower().replace("ı", "i")


MEDIA_OUT = {".mp4", ".wav", ".m4a", ".mp3", ".mkv", ".mov", ".webm", ".jpg", ".png", ".aac"}


def run(cmd):
    gpu = "h264_amf" in cmd
    # FFmpeg writes to a temporary name first, renamed only when it has finished: a crash or a power cut
    # never leaves a half-written file that a later run would take for a finished one
    out = Path(str(cmd[-1])) if cmd and cmd[0] == "ffmpeg" else None
    tmp = None
    if out and out.suffix.lower() in MEDIA_OUT and "%" not in out.name:
        tmp = out.with_name(out.stem + ".tmp" + out.suffix)
        cmd = list(cmd[:-1]) + [str(tmp)]
    try:
        # a stuck graphics driver must not hang the whole run (normal encodes take seconds to minutes)
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                       timeout=1800 if gpu else None)
        if tmp:
            os.replace(tmp, out)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        if tmp:
            tmp.unlink(missing_ok=True)
            cmd = list(cmd[:-1]) + [str(out)]
        if gpu:
            # the AMD encoder failed (driver crash / reset): go on with the processor encoder for the rest
            print("  NOTE: the graphics card encoder failed - going on with the processor (slower, same picture)")
            _AMF[:] = [False]
            return run(to_x264(cmd))
        err = e.stderr.decode(errors="ignore")[-1500:] if e.stderr else ""
        sys.exit(f"Command failed: {' '.join(map(str, cmd))}\n{err}")


def to_x264(cmd):
    """The same FFmpeg command with the AMD encoder options (see venc) replaced by x264 ones."""
    cmd = list(cmd)
    i = cmd.index("h264_amf") - 1                  # '-c:v'
    opts = dict(zip(cmd[i + 2:i + 12:2], cmd[i + 3:i + 12:2]))
    if opts.get("-rc") == "vbr_peak":
        new = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-maxrate", opts["-maxrate"], "-bufsize", opts["-bufsize"]]
    else:
        new = ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(int(opts.get("-qp_i", "19")) + 1)]
    return cmd[:i] + new + cmd[i + 12:]


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def snap_up(t):
    """Round a duration up to a whole number of video frames."""
    return math.ceil(t * FPS - 1e-6) / FPS


def frames(t):
    return int(round(t * FPS))


def short_hash(*parts):
    return hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()[:10]


def write_list(paths, list_file):
    """ffmpeg concat list (forward slashes, quotes escaped)."""
    list_file.write_text("".join("file '{}'\n".format(Path(p).resolve().as_posix().replace("'", "'\\''"))
                                 for p in paths), encoding="utf-8")


# ---------- 3. footage + ambience sources ----------
def http_get(url, params=None, headers=None, timeout=30):
    import requests
    for attempt in range(4):
        try:
            r = requests.get(url, params=params, headers={**UA, **(headers or {})}, timeout=timeout)
            if r.status_code in (400, 401, 403, 404):
                r.raise_for_status()            # not worth retrying
            if r.status_code == 429:
                raise RuntimeError("rate limit reached (429)")
            r.raise_for_status()
            return r
        except Exception as e:
            if attempt == 3 or any(c in str(e) for c in ("400", "401", "403", "404")):
                raise
            time.sleep(4 * (attempt + 1))


def cached_json(work, url, params=None, headers=None):
    """API answers are kept on disk so a re-run does not spend the request quota again."""
    key = short_hash(url, json.dumps({k: v for k, v in (params or {}).items() if k not in ("key", "token")},
                                     sort_keys=True))
    f = work / "api_cache" / f"{key}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    data = http_get(url, params, headers).json()
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps(data), encoding="utf-8")
    return data


LAST_WIKI = [0.0]
PREVIEW_OF = {}         # small preview copy -> {"url": 4K url, "dest": 4K file, "w", "h"} (approval mode)
MAX_DOWNLOAD = 300e6           # bytes; longer files are skipped (we only use a few seconds of each clip)


_DEST_LOCKS, _DL_LOCK, _WIKI_LOCK = {}, threading.Lock(), threading.Lock()


CUT_SECS = 34.0         # a full-size clip is fetched only for this long (longest shot 25 s + crossfade + room)


def fetch_part(url, dest, length):
    """Only the part of a long full-size video that the montaj can use: CUT_SECS seconds after its intro
    (the first 15 %), read straight from the server with ffmpeg (HTTP range requests, no re-encoding).
    length: the video's duration (known from its small preview copy). Short videos, or a server that
    refuses, -> the whole file as before. The part is saved as <name>_cut.mp4 and used like a short clip."""
    if dest.exists() and dest.stat().st_size > 0:  # the whole file is here already (an earlier run)
        return dest
    make_room(dest.parent)
    if not length or length <= CUT_SECS + 10:
        return fetch(url, dest)
    part = dest.with_name(dest.stem + "_cut.mp4")
    if dest in META:                                # source and credit go with the part
        META[part] = dict(META[dest])
    if part.exists() and part.stat().st_size > 0:
        return part
    start = round(length * 0.15, 2)
    take = min(CUT_SECS, length * 0.85 - 0.5)
    tmp = part.with_name(part.stem + ".tmp.mp4")
    print(f"      download {part.name}  ({take:.0f} of {length:.0f} s)")
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start}", "-i", url, "-t", f"{take}",
                        "-map", "0:v:0", "-c", "copy", "-an", "-movflags", "+faststart", str(tmp)],
                       capture_output=True, timeout=300, check=True)
        if duration(tmp) >= take * 0.8:
            tmp.replace(part)
            return part
    except (subprocess.SubprocessError, OSError):
        pass
    tmp.unlink(missing_ok=True)
    print(f"      (part download failed, fetching the whole file): {dest.name}")
    return fetch(url, dest)


def remote_length(url):
    """Duration of an online video in seconds, read from its header only (0 if unknown)."""
    key = f"L|{url}"
    if key not in PROBES:
        try:
            r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", url],
                               capture_output=True, text=True, timeout=60)
            PROBES[key] = float(r.stdout.strip().split()[0])
        except (subprocess.SubprocessError, ValueError, IndexError, OSError):
            PROBES[key] = 0.0
    return PROBES[key]


MIN_FREE_GB = 4.0       # below this, unused downloads are deleted before the next one (a full disk crashed
                        # a montaj on 15 Oct)
KEEP_FILES = set()      # files the running video needs (its chosen clips): never deleted by make_room
_ROOM_LOCK = threading.Lock()


def make_room(folder):
    """Free disk space when it runs low: delete the oldest downloads in `folder` that no finished video links to
    (hard links), that are not in KEEP_FILES and that were not touched in the last 10 minutes."""
    if disk_free_gb(folder) >= MIN_FREE_GB:
        return
    with _ROOM_LOCK:
        if disk_free_gb(folder) >= MIN_FREE_GB:
            return
        now, freed, n = time.time(), 0, 0
        files = sorted((f for f in Path(folder).iterdir() if f.is_file()), key=lambda f: f.stat().st_mtime)
        for f in files:
            st = f.stat()
            if st.st_nlink > 1 or now - st.st_mtime < 600 or f in KEEP_FILES or clip_id(f) in KEEP_FILES:
                continue
            freed += st.st_size
            n += 1
            f.unlink(missing_ok=True)
            if disk_free_gb(folder) >= MIN_FREE_GB + 2:
                break
        print(f"      (disk almost full: {n} unused downloads deleted, {freed / 1e9:.1f} GB freed)")


def fetch(url, dest):
    """Download to dest (one thread per file; Wikimedia one at a time, 2 s apart)."""
    make_room(Path(dest).parent)
    with _DL_LOCK:
        lock = _DEST_LOCKS.setdefault(str(dest), threading.Lock())
    with lock:
        return _fetch(url, dest)


def _fetch(url, dest):
    """Download to dest; returns None for files bigger than MAX_DOWNLOAD (remembered, not tried again)."""
    import requests
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    if PROBES.get(f"BIG|{url}"):
        return None
    if "wikimedia.org" in url:                      # be gentle with Wikimedia's servers
        with _WIKI_LOCK:
            wait = 2.0 - (time.time() - LAST_WIKI[0])
            if wait > 0:
                time.sleep(wait)
            LAST_WIKI[0] = time.time()
    print(f"      download {dest.name}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    for attempt in range(3):
        try:
            with requests.get(url, stream=True, timeout=120, headers=UA) as r:
                if r.status_code == 429 and attempt < 2:     # too many requests: wait as asked, then again
                    wait = min(int(r.headers.get("Retry-After", "20") or 20), 60)
                    print(f"      (server busy, waiting {wait} s): {dest.name}")
                    time.sleep(wait)
                    continue
                r.raise_for_status()
                if int(r.headers.get("Content-Length") or 0) > MAX_DOWNLOAD:
                    PROBES[f"BIG|{url}"] = True
                    print(f"      skip (file too big): {dest.name}")
                    return None
                size = 0
                with open(tmp, "wb") as fh:
                    for block in r.iter_content(1 << 20):
                        size += len(block)
                        if size > MAX_DOWNLOAD:
                            break
                        fh.write(block)
            if size > MAX_DOWNLOAD:
                tmp.unlink(missing_ok=True)
                PROBES[f"BIG|{url}"] = True
                print(f"      skip (file too big): {dest.name}")
                return None
            tmp.replace(dest)
            return dest
        except Exception as e:
            if attempt == 2:
                raise
            time.sleep(45 * (attempt + 1) if "429" in str(e) else 5)


def probe_dims(src):
    """(width, height) of a local file or a URL, read from the file header only."""
    key = str(src)
    if key not in PROBES:
        try:
            r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                "stream=width,height", "-of", "csv=p=0", key],
                               capture_output=True, text=True, timeout=90)
            w, h = r.stdout.strip().splitlines()[0].split(",")[:2]
            PROBES[key] = [int(w), int(h)]
        except Exception:
            PROBES[key] = [0, 0]
    return tuple(PROBES[key])


def remote_size(url):
    """File size in bytes from the server, without downloading."""
    key = f"S|{url}"
    if key not in PROBES:
        import requests
        try:
            PROBES[key] = int(requests.head(url, headers=UA, timeout=30, allow_redirects=True)
                              .headers.get("Content-Length", 0))
        except Exception:
            PROBES[key] = 0
    return PROBES[key]
_GPU_LOCK = threading.RLock()  # DirectML crashes when two models use the graphics card at the same moment
LOCKS = {"ocr": _GPU_LOCK, "clip": threading.RLock(), "obj": _GPU_LOCK}
WORKERS = 4             # candidates checked at the same time
SHARED_N = [8]          # frames taken from every candidate (shared by all checks)
GPU = [True]            # use the graphics card (DirectML for the models, AMF for video encoding)
_AMF = []


def ort_providers():
    import onnxruntime as ort
    dml = GPU[0] and "DmlExecutionProvider" in ort.get_available_providers()
    return (["DmlExecutionProvider"] if dml else []) + ["CPUExecutionProvider"]


def amf_ok():
    """Can FFmpeg encode H.264 on the AMD graphics card? (tested once, and only when the card is in use:
    the test encode itself made the driver stop responding while the card was switched off, 12 Oct 2026)"""
    if not GPU[0]:
        return False
    if not _AMF:
        try:                                        # a crashed driver can make this hang: give it 30 s
            r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=1920x1080:d=0.2",
                                "-c:v", "h264_amf", "-f", "null", "-"], capture_output=True, timeout=30)
            _AMF.append(r.returncode == 0)
        except subprocess.TimeoutExpired:
            _AMF.append(False)
    return GPU[0] and _AMF[0]


def venc(crf, preset="veryfast", rate=None):
    """Video encoder options: AMD hardware encoder when available (much faster), otherwise x264.
    rate (e.g. '8M'): the finished video - about that many bits per second, never much more."""
    if rate:
        mbit = float(str(rate).rstrip("Mm"))
        peak, buf = f"{mbit * 1.5:g}M", f"{mbit * 2:g}M"
        if amf_ok():
            return ["-c:v", "h264_amf", "-quality", "quality", "-rc", "vbr_peak",
                    "-b:v", rate, "-maxrate", peak, "-bufsize", buf]
        return ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-maxrate", peak, "-bufsize", buf]
    if amf_ok():
        qp = max(12, int(crf) - 1)
        return ["-c:v", "h264_amf", "-quality", "quality", "-rc", "cqp",
                "-qp_i", str(qp), "-qp_p", str(qp + 2), "-qp_b", str(qp + 4)]
    return ["-c:v", "libx264", "-preset", preset, "-crf", str(crf)]


def ort_session(path, gpu=True):
    """onnxruntime session that gives memory back after each picture (no growing memory arena)."""
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.enable_cpu_mem_arena = False
    so.intra_op_num_threads = 4
    prov = ort_providers() if gpu else ["CPUExecutionProvider"]
    if prov[0] == "DmlExecutionProvider":           # DirectML wants these two settings
        so.enable_mem_pattern = False
        so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    return ort.InferenceSession(str(path), sess_options=so, providers=prov)


def load_blocklist(path):
    """Lines of blocklist.txt: a file name or part of it (e.g. PIA20695, pexels_123, freesound_474457). # = comment."""
    p = Path(path)
    if p.exists():
        BLOCKED.extend(l.split("#")[0].strip().lower() for l in p.read_text(encoding="utf-8-sig").splitlines()
                       if l.split("#")[0].strip())


def blocked(p):
    """Matches the file name and the source title/link (Commons files are saved under a short code)."""
    m = META.get(p, {})
    text = f"{Path(p).name} {m.get('title', '')}".lower()
    return any(b in text for b in BLOCKED)


TIMES = {}              # stage -> seconds (zaman raporu)
PRE_LEN = {}            # section number -> length of the first take (known before the pronunciation check)


def tick(stage, t0):
    TIMES[stage] = TIMES.get(stage, 0.0) + time.time() - t0
    return time.time()


def time_report():
    total = sum(v for k, v in TIMES.items() if "paralel" not in k)
    lines = ["Zaman raporu (dakika):"] + [f"  {k:<30} {v / 60:6.1f}" for k, v in TIMES.items()]
    return chr(10).join(lines + [f"  {'TOPLAM':<30} {total / 60:6.1f}"])


LIBRARY = HERE / "kutuphane"
VIDEOS = HERE / "videolar"
ARCHIVE = {}            # clip id -> {"file", "videos", "text", "category"}   (work/arsiv.json)
REJECTED = set()        # clip ids that failed a check that never changes (text, blur, size): not downloaded again
USED_BEFORE = set()     # clip ids used in an EARLIER video: not chosen automatically (fresh footage first)
PROBE_FILE = [None]
_SAVE_LOCK = threading.Lock()


def clip_id(p):
    """Same id for the preview copy and the 4K file of one Pixabay video."""
    name = Path(p).name
    m = re.match(r"(pixabay_\d+)_", name)
    return m.group(1) if m else Path(name).stem


def keep_awake():
    """Tell Windows not to sleep while this program runs (until it ends). A montaj left alone was stopped
    by Modern Standby, and the computer froze in standby (12 Oct 2026). The screen may still turn off."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    except Exception:
        pass


def chosen_clip_ids():
    """Clip ids chosen for any video (videolar/*/secim.json): never deleted by a clean-up, so another
    video that is still being made keeps its choice."""
    ids = set()
    for f in (HERE / "videolar").glob("*/secim.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for k, v in data.items():
            if not k.startswith("_") and isinstance(v, list):
                ids |= set(map(str, v))
    return ids


def write_safely(path, text):
    """Write through a temporary file: a full disk or a crash leaves the old file, never an empty one
    (an empty probe_cache.json stopped every later run on 15 Oct)."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
    except OSError as e:
        tmp.unlink(missing_ok=True)
        print(f"      (could not save {path.name}: {e})")


def disk_free_gb(path="."):
    return shutil.disk_usage(Path(path).resolve().anchor).free / 1e9


def save_probes():
    if PROBE_FILE[0]:
        with _SAVE_LOCK:
            write_safely(PROBE_FILE[0], json.dumps(PROBES.copy()))


def save_json(path, data):
    with _SAVE_LOCK:
        write_safely(path, json.dumps(data, ensure_ascii=False, indent=1))
POOL_LOG = []           # (score, clip) of every suitable candidate of the section being filled
STILL_SECS = [8.0]      # longest time a photo is on screen (12 s in long videos)
TRUSTED = set()         # clips you added yourself: the final check reports them but never replaces them
APPROVED = set()        # clips you chose on the approval page: a guess about their look does not replace them


def memory_check(min_gb=3.0):
    """Stop early (instead of crashing after an hour) when Windows has too little free memory."""
    try:
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MS()
        m.dwLength = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        free_commit = m.ullAvailPageFile / 2 ** 30
    except Exception:
        return
    if free_commit < min_gb:
        sys.exit(f"Not enough free memory on this computer ({free_commit:.1f} GB left, about {min_gb:.0f} GB needed). "
                 "Close programs that use a lot of memory (often a web browser with many tabs) and run again.")
    return free_commit
