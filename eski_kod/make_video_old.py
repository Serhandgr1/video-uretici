#!/usr/bin/env python3
"""
Sleep-video pipeline with section-matched footage.

For every [SECTION ...] in the script it
  1. generates the voice-over for that section (edge-tts),
  2. measures how long that section is,
  3. searches stock footage using the section's own search terms,
  4. fills exactly that much time with footage about that topic,
and finally joins everything into one MP4.

Script format (put the search terms after a "|" in each header):
  [SECTION 12: THE JETS | queries: protostar jet, herbig-haro, stellar jet]

Examples:
  python make_video.py --script stars-birth-script-long.txt --plan-only
  python make_video.py --script stars-birth-script-long.txt --source both --dim --out stars.mp4
  python make_video.py --script stars-birth-script-long.txt --clips-dir ./my_clips --out stars.mp4
"""
import argparse
import asyncio
import hashlib
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

FPS = 30
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm"}
IMG_EXT = {".jpg", ".jpeg", ".png"}
HEADER_PREFIX = re.compile(r"^(SECTION|PART)\s*\d+\s*[:.\-]\s*", re.I)


def run(cmd):
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as e:
        sys.exit(f"Command failed: {' '.join(map(str, cmd))}\n{e.stderr.decode(errors='ignore')[-1500:]}")


def duration(path):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def snap_up(t):
    """Round a duration up to a whole number of video frames."""
    return math.ceil(t * FPS - 1e-6) / FPS


# ---------- 1. script parsing ----------
def parse_script(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    stripped = [l.strip() for l in lines]
    if "---" in stripped:                       # drop title/tips above the first ---
        lines = lines[stripped.index("---") + 1:]
    sections, cur = [], None
    for l in lines:
        s = l.strip()
        if s.startswith("---") or s.startswith("END OF"):
            continue
        if s.startswith("[") and s.endswith("]"):
            title, _, q = s[1:-1].partition("|")
            title = HEADER_PREFIX.sub("", title.strip()).strip()
            queries = []
            if q:
                q = re.sub(r"^\s*queries?\s*:\s*", "", q, flags=re.I)
                queries = [x.strip() for x in q.split(",") if x.strip()]
            cur = {"title": title, "queries": queries, "lines": []}
            sections.append(cur)
            continue
        if cur is None:
            cur = {"title": "Intro", "queries": [], "lines": []}
            sections.append(cur)
        cur["lines"].append(s)
    result = []
    for sec in sections:
        text = re.sub(r"\n{3,}", "\n\n", "\n".join(sec["lines"])).strip()
        if text:
            result.append({"title": sec["title"],
                           "queries": sec["queries"] or [sec["title"].lower()],
                           "text": text})
    return result


def chunk_text(text, limit=2500):
    chunks, cur = [], ""
    for para in text.split("\n\n"):
        if cur and len(cur) + len(para) + 2 > limit:
            chunks.append(cur.strip())
            cur = ""
        cur += para + "\n\n"
    if cur.strip():
        chunks.append(cur.strip())
    return chunks


# ---------- 2. voice ----------
async def _tts(text, out, voice, rate, pitch="+0Hz"):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(out))


def synth_section(i, text, work, voice, rate, pause, pitch="+0Hz"):
    """Voice for one section -> wav whose length is a whole number of video frames."""
    parts = []
    for j, c in enumerate(chunk_text(text), 1):
        p = work / f"voice_{i:02d}_{j:02d}_{hashlib.md5(f'{voice}|{rate}|{pitch}|{c}'.encode()).hexdigest()[:8]}.mp3"
        if not p.exists() or p.stat().st_size == 0:
            asyncio.run(_tts(c, p, voice, rate, pitch))
        parts.append(p.resolve())
    lst = work / f"voice_{i:02d}.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
    raw = work / f"voice_{i:02d}_raw.wav"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-af", f"apad=pad_dur={pause}", "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(raw)])
    length = snap_up(duration(raw))
    out = work / f"voice_{i:02d}.wav"
    run(["ffmpeg", "-y", "-i", str(raw), "-af", "apad", "-t", f"{length:.4f}",
         "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(out)])
    return out, length


# ---------- 3. footage sources ----------
def _download(url, dest):
    import requests
    tmp = dest.with_suffix(".part")
    with requests.get(url, stream=True, timeout=120) as resp:
        resp.raise_for_status()
        with open(tmp, "wb") as fh:
            for block in resp.iter_content(1 << 20):
                fh.write(block)
    tmp.rename(dest)


def pexels_iter(query, work, key):
    import requests
    for page in (1, 2, 3):
        r = requests.get("https://api.pexels.com/videos/search", headers={"Authorization": key},
                         timeout=30, params={"query": query, "per_page": 15, "page": page,
                                             "orientation": "landscape"})
        r.raise_for_status()
        vids = r.json().get("videos", [])
        if not vids:
            return
        for v in vids:
            files = [f for f in v["video_files"] if f.get("file_type") == "video/mp4" and f.get("width")]
            if not files:
                continue
            f = min(files, key=lambda x: abs(x["width"] - 1920))
            dest = work / f"pexels_{v['id']}.mp4"
            if not dest.exists():
                print(f"      download {dest.name}")
                _download(f["link"], dest)
            yield dest


def _stem(w):
    return w[:-1] if w.endswith("s") and len(w) > 3 else w


def _relevant(query, item):
    """Keep a NASA result only if every word of the search term appears in its title/description/keywords."""
    d = item["data"][0]
    text = " ".join([d.get("title", ""), d.get("description", ""), " ".join(d.get("keywords", []))]).lower()
    text_words = {_stem(w) for w in re.findall(r"[a-z0-9\-]+", text)}
    words = [_stem(w) for w in re.findall(r"[a-z0-9\-]+", query.lower()) if len(w) > 2]
    return all(w in text_words or w in text for w in words)


def nasa_iter(query, work):
    """NASA Image and Video Library - no API key. Check each item's credit/usage rules before monetizing."""
    import requests
    r = requests.get("https://images-api.nasa.gov/search", timeout=30,
                     params={"q": query, "media_type": "video"})
    r.raise_for_status()
    for item in r.json()["collection"]["items"][:60]:
        if not _relevant(query, item):
            continue
        nasa_id = item["data"][0]["nasa_id"]
        dest = work / f"nasa_{re.sub(r'[^A-Za-z0-9_-]', '_', nasa_id)}.mp4"
        if not dest.exists():
            files = requests.get(item["href"], timeout=30).json()
            mp4s = [u for u in files if u.lower().endswith(".mp4")]
            pick = None
            for tag in ("~large", "~medium", "~orig", "~small"):
                pick = next((u for u in mp4s if tag in u), None)
                if pick:
                    break
            if not pick:
                continue
            print(f"      download {dest.name}")
            _download(pick, dest)
        yield dest


def nasa_image_iter(query, work):
    """High-resolution Hubble/Webb/NASA stills from the NASA library (slow zoom is added later)."""
    import requests
    r = requests.get("https://images-api.nasa.gov/search", timeout=30,
                     params={"q": query, "media_type": "image"})
    r.raise_for_status()
    for item in r.json()["collection"]["items"][:60]:
        if not _relevant(query, item):
            continue
        nasa_id = item["data"][0]["nasa_id"]
        dest = work / f"nasaimg_{re.sub(r'[^A-Za-z0-9_-]', '_', nasa_id)}.jpg"
        if not dest.exists():
            files = requests.get(item["href"], timeout=30).json()
            jpgs = [u for u in files if u.lower().endswith((".jpg", ".jpeg"))]
            pick = None
            for tag in ("~orig", "~large"):
                pick = next((u for u in jpgs if tag in u), None)
                if pick:
                    break
            if not pick:
                continue
            print(f"      download {dest.name}")
            _download(pick, dest)
        yield dest


def footage_iter(source, query, work, key):
    srcs = set(source.replace("both", "nasa,pexels").split(","))
    if "images" in srcs:
        try:
            yield from nasa_image_iter(query, work)
        except Exception as e:
            print(f"      (NASA image search failed: {e})")
    if "pexels" in srcs and key:
        try:
            yield from pexels_iter(query, work, key)
        except Exception as e:
            print(f"      (Pexels search failed: {e})")
    if "nasa" in srcs:
        try:
            yield from nasa_iter(query, work)
        except Exception as e:
            print(f"      (NASA search failed: {e})")


_DIMS = {}


def video_dims(path):
    if path not in _DIMS:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True)
        try:
            w, h = r.stdout.strip().split(",")[:2]
            _DIMS[path] = (int(w), int(h))
        except ValueError:
            _DIMS[path] = (0, 0)
    return _DIMS[path]


def local_clips(folder, queries):
    files = sorted(p for p in Path(folder).iterdir() if p.suffix.lower() in VIDEO_EXT)
    words = {w for q in queries for w in re.findall(r"[a-z0-9]+", q.lower()) if len(w) > 2}
    matched = [p for p in files if words & set(re.findall(r"[a-z0-9]+", p.stem.lower()))]
    return matched or files


def gather_clips(queries, need, work, source, key, max_clip, used, durs, min_width=1920, min_img_width=2400):
    """Round-robin over the section's queries until enough footage is found."""
    clips, total = [], 0.0
    iters = [footage_iter(source, q, work, key) for q in queries]
    for q in queries:
        print(f"    search: {q}")
    while iters and total < need:
        for it in list(iters):
            try:
                p = next(it)
            except StopIteration:
                iters.remove(it)
                continue
            if p in used or p in clips:
                continue
            w, h = video_dims(p)
            if p.suffix.lower() in IMG_EXT:
                if w < min_img_width or w / max(h, 1) < 1.3:
                    continue                # low-resolution or portrait still
                d = durs.setdefault(p, max_clip)
            else:
                d = durs.setdefault(p, duration(p))
                if d < 2 or w < min_width:
                    continue                # too short or below 1080p
            clips.append(p)
            total += min(d, max_clip)
            if total >= need:
                break
    return clips


# ---------- 4. video building ----------
def make_segment(src, dst, start, length, dim):
    vf = "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080"
    if dim:
        vf += ",eq=brightness=-0.06:saturation=0.9"      # slightly darker, calmer look
    vf += f",fps={FPS},tpad=stop_mode=clone:stop_duration=2,format=yuv420p"
    run(["ffmpeg", "-y", "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{length:.4f}", "-an",
         "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", str(dst)])


ANCHORS = [(0.5, 0.5), (0.25, 0.35), (0.75, 0.65), (0.5, 0.25), (0.3, 0.7), (0.7, 0.3)]


def prepare_still(src, work):
    """Scale/crop a still to 4K 16:9 once, so the zoom step does not redo it for every frame."""
    prep = work / f"prep_{src.stem}.jpg"
    if not prep.exists():
        run(["ffmpeg", "-y", "-i", str(src), "-vf",
             "scale=3840:2160:force_original_aspect_ratio=increase:flags=lanczos,crop=3840:2160",
             "-q:v", "2", str(prep)])
    return prep


def make_still_segment(src, dst, length, dim, variant, work):
    """Slow zoom (in or out, 10%) over a high-resolution still image."""
    prep = prepare_still(src, work)
    n = max(1, int(round(length * FPS)))
    rate = 0.10 / n
    z = f"1+{rate:.8f}*on" if variant % 2 == 0 else f"1.10-{rate:.8f}*on"
    ax, ay = ANCHORS[variant % len(ANCHORS)]
    vf = f"zoompan=z='{z}':x='(iw-iw/zoom)*{ax}':y='(ih-ih/zoom)*{ay}':d=1:s=1920x1080:fps={FPS}"
    if dim:
        vf += ",eq=brightness=-0.06:saturation=0.9"
    vf += ",format=yuv420p"
    run(["ffmpeg", "-y", "-loop", "1", "-framerate", str(FPS), "-i", str(prep), "-t", f"{length:.4f}",
         "-an", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(dst)])


def build_section_video(i, length, clips, work, dim, max_clip, durs):
    segs, t, k, n, offs = [], 0.0, 0, 0, {}
    while length - t > 1e-6:
        c = clips[k % len(clips)]
        k += 1
        cd = durs[c]
        ss = offs.get(c, 0.0)
        if cd - ss < 1.0:
            ss = 0.0
        d = min(max_clip, cd - ss, length - t)
        d = math.floor(d * FPS + 1e-6) / FPS
        if d < 1 / FPS:
            continue
        n += 1
        seg = work / f"seg_{i:02d}_{n:03d}.mp4"
        if c.suffix.lower() in IMG_EXT:
            make_still_segment(c, seg, d, dim, n + k, work)
        else:
            make_segment(c, seg, ss, d, dim)
        offs[c] = ss + d
        segs.append(seg.resolve())
        t += d
    return segs


def warm_voice(src, dst, deeper, loudness):
    """Softer, warmer, quieter voice: slightly deeper, more bass, less treble and harshness."""
    chain = ["aresample=44100"]
    if deeper > 0:
        f = 1 - deeper / 100
        chain += [f"asetrate={int(44100 * f)}", "aresample=44100", f"atempo={1 / f:.5f}"]
    chain += ["highpass=f=70",
              "equalizer=f=130:t=q:w=1:g=4",
              "equalizer=f=3000:t=q:w=1.5:g=-3",
              "equalizer=f=6500:t=q:w=2:g=-6",
              "lowpass=f=7000",
              "acompressor=threshold=-26dB:ratio=3:attack=15:release=300",
              f"loudnorm=I={loudness}:TP=-3:LRA=7"]
    run(["ffmpeg", "-y", "-i", str(src), "-af", ",".join(chain), "-ar", "44100", "-ac", "2",
         "-c:a", "pcm_s16le", str(dst)])


def concat_copy(paths, list_file, out):
    list_file.write_text("".join(f"file '{p}'\n" for p in paths), encoding="utf-8")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", str(out)])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--script", required=True, help="narration .txt with [SECTION ...] headers")
    ap.add_argument("--out", default="output.mp4")
    ap.add_argument("--voice", default="en-GB-RyanNeural",
                    help="edge-tts voice (try en-US-ChristopherNeural, en-US-AndrewMultilingualNeural)")
    ap.add_argument("--rate", default="-22%", help="speech speed, e.g. -22%% (more negative = slower)")
    ap.add_argument("--pitch", default="+0Hz", help="voice pitch, e.g. -4Hz for a deeper, calmer voice")
    ap.add_argument("--pause", type=float, default=1.5, help="seconds of silence after each section")
    ap.add_argument("--source", default="images,pexels,nasa",
                    help="comma list of: images (NASA/Hubble/Webb stills with slow zoom), pexels (needs PEXELS_API_KEY), nasa (NASA videos)")
    ap.add_argument("--query", default="space, nebula",
                    help="fallback search terms, used when a section's own terms find too little")
    ap.add_argument("--min-width", type=int, default=1920, help="skip videos narrower than this (pixels); 1920 = Full HD")
    ap.add_argument("--min-img-width", type=int, default=2400, help="skip still images narrower than this (pixels)")
    ap.add_argument("--deeper", type=float, default=4.0, help="make the voice this %% deeper (0 = off)")
    ap.add_argument("--loudness", type=float, default=-26.0, help="voice loudness in LUFS (more negative = quieter)")
    ap.add_argument("--raw-voice", action="store_true", help="skip the warm/bass voice processing")
    ap.add_argument("--max-clip", type=float, default=20.0, help="max seconds taken from one clip at a time")
    ap.add_argument("--clips-dir", help="use your own clips (matched by words in the file names)")
    ap.add_argument("--dim", action="store_true", help="make the footage slightly darker")
    ap.add_argument("--sections", help="only build these sections, e.g. 1 or 1-3 or 2,5 (for testing)")
    ap.add_argument("--plan-only", action="store_true", help="only show the sections and search terms")
    ap.add_argument("--work", default="work", help="temp folder (reused between runs)")
    a = ap.parse_args()

    sections = parse_script(a.script)
    if a.sections:
        pick = set()
        for part in a.sections.split(","):
            lo, _, hi = part.strip().partition("-")
            pick |= set(range(int(lo), int(hi or lo) + 1))
        sections = [s for n, s in enumerate(sections, 1) if n in pick]
    fallback = [q.strip() for q in a.query.split(",") if q.strip()]

    if a.plan_only:
        for i, s in enumerate(sections, 1):
            print(f"{i:2d}. {s['title']}  ({len(s['text'].split())} words)\n      -> {', '.join(s['queries'])}")
        return

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"{tool} not found. Install FFmpeg first.")
    key = os.environ.get("PEXELS_API_KEY")
    if not a.clips_dir and "pexels" in a.source and not key:
        if a.source.strip() == "pexels":
            sys.exit("Set PEXELS_API_KEY (free at pexels.com/api), or use --source images,nasa / --clips-dir")
        print("Note: PEXELS_API_KEY not set, skipping Pexels.")

    work = Path(a.work)
    work.mkdir(exist_ok=True)
    durs, used = {}, set()
    audio_parts, video_parts, plan = [], [], []

    for i, s in enumerate(sections, 1):
        print(f"[{i}/{len(sections)}] {s['title']}")
        wav, length = synth_section(i, s["text"], work, a.voice, a.rate, a.pause, a.pitch)
        print(f"  length: {length:.0f}s")

        if a.clips_dir:
            clips = local_clips(a.clips_dir, s["queries"])
            for c in clips:
                durs.setdefault(c, duration(c))
        else:
            clips = gather_clips(s["queries"], length, work, a.source, key, a.max_clip, used, durs, a.min_width, a.min_img_width)
            if sum(min(durs[c], a.max_clip) for c in clips) < length:
                print("  not enough footage for this topic, adding fallback terms")
                clips += gather_clips(fallback, length - sum(min(durs[c], a.max_clip) for c in clips),
                                      work, a.source, key, a.max_clip, used | set(clips), durs, a.min_width, a.min_img_width)
            if not clips:                       # last resort: reuse earlier footage
                clips = [c for c in durs if c in used]
        if not clips:
            sys.exit(f"No footage found for section '{s['title']}'. Try other search terms.")

        used |= set(clips)
        audio_parts.append(wav.resolve())
        video_parts += build_section_video(i, length, clips, work, a.dim, a.max_clip, durs)
        plan.append(f"{i:2d}. {s['title']} ({length:.0f}s): " + ", ".join(c.name for c in clips))

    (work / "plan.txt").write_text("\n".join(plan), encoding="utf-8")
    print("joining everything")
    concat_copy(audio_parts, work / "audio_list.txt", work / "voice_all.wav")
    concat_copy(video_parts, work / "video_list.txt", work / "visuals.mp4")
    voice_file = work / "voice_all.wav"
    if not a.raw_voice:
        warm_voice(voice_file, work / "voice_final.wav", a.deeper, a.loudness)
        voice_file = work / "voice_final.wav"
    total = duration(voice_file)
    run(["ffmpeg", "-y", "-i", str(work / "visuals.mp4"), "-i", str(voice_file),
         "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
         "-t", f"{total:.3f}", str(a.out)])
    print(f"Done: {a.out}  ({total / 60:.1f} min). Footage used per section: {work / 'plan.txt'}")


if __name__ == "__main__":
    main()
