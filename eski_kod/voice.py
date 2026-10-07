#!/usr/bin/env python3
"""
STAGE 1 - VOICE
Turns the narration script into one voice-over file plus a timing file.
It does nothing else (no footage, no video), so you can tune the voice on its own.

Step A - listen to samples and pick a voice (needs no full script):
  python voice.py --samples --script stars-birth-script-long.txt

Step B - build the real voice-over with the settings you chose:
  python voice.py --script stars-birth-script-long.txt --voice en-GB-RyanNeural --rate=-10% --style warm

Output (in project/01_voice):
  voice_final.wav   the finished voice-over for the whole script
  timing.json       start time and length of every section (the visuals stage reads this)

Voice styles:  raw  = untouched voice (only volume-matched)
               warm = more bass, softer highs, quiet
               deep = warm + slightly lower pitch
"""
import argparse
import asyncio
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

FPS = 30
HEADER_PREFIX = re.compile(r"^(SECTION|PART)\s*\d+\s*[:.\-]\s*", re.I)
PREFERRED_VOICES = [
    "en-GB-RyanNeural", "en-GB-ThomasNeural", "en-US-AndrewNeural", "en-US-AndrewMultilingualNeural",
    "en-US-BrianNeural", "en-US-BrianMultilingualNeural", "en-US-ChristopherNeural",
    "en-US-EricNeural", "en-US-RogerNeural", "en-US-SteffanNeural", "en-IE-ConnorNeural",
    "en-AU-WilliamNeural", "en-US-GuyNeural",
]
DEFAULT_TEXT = ("Welcome. Make yourself comfortable. Let your body grow heavy, and let your breathing "
                "become slow and steady. Tonight, we will take a long, quiet journey, to the places "
                "where stars are born. There is no need to remember anything. Just let the words "
                "drift by, like clouds in a night sky.")


def run(cmd):
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as e:
        sys.exit(f"Command failed: {' '.join(map(str, cmd))}\n{e.stderr.decode(errors='ignore')[-1500:]}")


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def snap_up(t):
    return math.ceil(t * FPS - 1e-6) / FPS


# ---------- script ----------
def parse_script(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    stripped = [l.strip() for l in lines]
    if "---" in stripped:
        lines = lines[stripped.index("---") + 1:]
    sections, cur = [], None
    for l in lines:
        s = l.strip()
        if s.startswith("---") or s.startswith("END OF"):
            continue
        if s.startswith("[") and s.endswith("]"):
            title, _, q = s[1:-1].partition("|")
            title = HEADER_PREFIX.sub("", title.strip()).strip()
            q = re.sub(r"^\s*queries?\s*:\s*", "", q, flags=re.I)
            cur = {"title": title, "queries": [x.strip() for x in q.split(",") if x.strip()], "lines": []}
            sections.append(cur)
            continue
        if cur is None:
            cur = {"title": "Intro", "queries": [], "lines": []}
            sections.append(cur)
        cur["lines"].append(s)
    out = []
    for sec in sections:
        text = re.sub(r"\n{3,}", "\n\n", "\n".join(sec["lines"])).strip()
        if text:
            out.append({"title": sec["title"], "queries": sec["queries"], "text": text})
    return out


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


# ---------- speech ----------
async def _tts(text, out, voice, rate, pitch):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(out))


def speak(text, out, voice, rate, pitch):
    if not out.exists() or out.stat().st_size == 0:
        asyncio.run(_tts(text, out, voice, rate, pitch))
    return out


def style_chain(style, loudness):
    """ffmpeg audio filters for each voice style."""
    chain = ["aresample=44100"]
    if style == "deep":
        f = 0.95                                  # about 5 % lower pitch, speed restored afterwards
        chain += [f"asetrate={int(44100 * f)}", "aresample=44100", f"atempo={1 / f:.5f}"]
    if style in ("warm", "deep"):
        chain += ["highpass=f=70",
                  "equalizer=f=130:t=q:w=1:g=3",
                  "equalizer=f=3000:t=q:w=1.5:g=-2",
                  "equalizer=f=6500:t=q:w=2:g=-5",
                  "lowpass=f=7500",
                  "acompressor=threshold=-26dB:ratio=3:attack=15:release=300"]
    chain.append(f"loudnorm=I={loudness}:TP=-3:LRA=7")
    return ",".join(chain)


def process(src, dst, style, loudness):
    codec = ["-c:a", "libmp3lame", "-q:a", "2"] if str(dst).endswith(".mp3") else ["-c:a", "pcm_s16le"]
    run(["ffmpeg", "-y", "-i", str(src), "-af", style_chain(style, loudness), "-ar", "44100", "-ac", "2"]
        + codec + [str(dst)])


# ---------- A: samples ----------
def available_english_voices():
    try:
        import edge_tts
        voices = asyncio.run(edge_tts.list_voices())
        return {v["ShortName"] for v in voices if v["Locale"].startswith("en-")}
    except Exception as e:
        print(f"(could not fetch the voice list: {e})")
        return None


def make_samples(a):
    out = Path(a.out_dir) / "samples"
    out.mkdir(parents=True, exist_ok=True)
    text = a.text
    if not text and a.script:
        words = parse_script(a.script)[0]["text"].split()
        text = " ".join(words[:70])
    text = text or DEFAULT_TEXT
    avail = available_english_voices()
    names = [v.strip() for v in a.voices.split(",")] if a.voices else PREFERRED_VOICES
    if avail is not None:
        missing = [v for v in names if v not in avail]
        if missing:
            print("Not available (skipped):", ", ".join(missing))
        names = [v for v in names if v in avail]
    styles = [s.strip() for s in a.styles.split(",")]
    tmp = out / "_tmp"
    tmp.mkdir(exist_ok=True)
    for v in names:
        try:
            raw = speak(text, tmp / f"{v}.mp3", v, a.rate, a.pitch)
        except Exception as e:
            print(f"  {v}: failed ({e})")
            continue
        for st in styles:
            process(raw, out / f"{v}__{st}.mp3", st, a.loudness)
        print(f"  {v}: done")
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"\nListen to the files in: {out}\nFile names look like  VOICE__STYLE.mp3 . "
          f"Settings used: rate {a.rate}, pitch {a.pitch}.")


# ---------- B: full voice-over ----------
def build_voice(a):
    out_dir = Path(a.out_dir)
    cache = out_dir / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    sections = parse_script(a.script)
    if a.sections:
        pick = set()
        for part in a.sections.split(","):
            lo, _, hi = part.strip().partition("-")
            pick |= set(range(int(lo), int(hi or lo) + 1))
        sections = [s for n, s in enumerate(sections, 1) if n in pick]

    wavs, info, t0 = [], [], 0.0
    for i, s in enumerate(sections, 1):
        print(f"[{i}/{len(sections)}] {s['title']}")
        parts = []
        for j, c in enumerate(chunk_text(s["text"]), 1):
            tag = hashlib.md5(f"{a.voice}|{a.rate}|{a.pitch}|{c}".encode()).hexdigest()[:10]
            parts.append(speak(c, cache / f"s{i:02d}_{j:02d}_{tag}.mp3", a.voice, a.rate, a.pitch).resolve())
        lst = cache / f"s{i:02d}.txt"
        lst.write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
        raw = cache / f"s{i:02d}_raw.wav"
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-af", f"apad=pad_dur={a.pause}",
             "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(raw)])
        length = snap_up(duration(raw))               # whole number of video frames
        wav = cache / f"s{i:02d}.wav"
        run(["ffmpeg", "-y", "-i", str(raw), "-af", "apad", "-t", f"{length:.4f}",
             "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(wav)])
        wavs.append(wav.resolve())
        info.append({"index": i, "title": s["title"], "queries": s["queries"], "words": len(s["text"].split()),
                     "start": round(t0, 4), "seconds": round(length, 4)})
        t0 += length
        print(f"  {length:.0f}s")

    lst = cache / "all.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in wavs), encoding="utf-8")
    joined = cache / "all.wav"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])
    final = out_dir / "voice_final.wav"
    process(joined, final, a.style, a.loudness)
    (out_dir / "timing.json").write_text(json.dumps(
        {"fps": FPS, "voice": a.voice, "rate": a.rate, "pitch": a.pitch, "style": a.style,
         "total_seconds": round(t0, 4), "sections": info}, indent=2), encoding="utf-8")
    print(f"\nDone. {t0 / 60:.1f} min of narration.\n  {final}\n  {out_dir / 'timing.json'}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--script", help="narration .txt file")
    ap.add_argument("--out-dir", default="project/01_voice")
    ap.add_argument("--samples", action="store_true", help="make short samples of several voices instead")
    ap.add_argument("--voices", help="samples: comma list of voices (default: a built-in set)")
    ap.add_argument("--styles", default="raw,warm", help="samples: comma list of raw,warm,deep")
    ap.add_argument("--text", help="samples: text to read (default: start of your script)")
    ap.add_argument("--voice", default="en-GB-RyanNeural")
    ap.add_argument("--rate", default="-10%", help='speed; write it with "=" e.g. --rate=-10%%')
    ap.add_argument("--pitch", default="+0Hz", help='pitch, e.g. --pitch=-3Hz')
    ap.add_argument("--style", choices=["raw", "warm", "deep"], default="warm")
    ap.add_argument("--loudness", type=float, default=-26.0, help="LUFS, more negative = quieter")
    ap.add_argument("--pause", type=float, default=1.5, help="seconds of silence after each section")
    ap.add_argument("--sections", help="only these sections, e.g. 1 or 1-3 (for testing)")
    a = ap.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"{tool} not found. Install FFmpeg first.")
    if a.samples:
        make_samples(a)
    else:
        if not a.script:
            sys.exit("Give --script, or use --samples")
        build_voice(a)


if __name__ == "__main__":
    main()
