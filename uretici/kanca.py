"""Question hooks for Shorts: the first seconds ask a question over a matching picture ('Ahududu sever misiniz?
Galaksimizin merkezi ahududu kokuyor desem inanır mısınız?'), then the Short's own narration gives the answer.

The question is voiced with the channel's Azure voice (a bit livelier than the sleep narration), shown in big
letters, and put in front of the finished Short. The picture is a file (clips folder of the video, or a path),
or 'pixabay:<english words>' for a photo searched on Pixabay (free licence, no credit needed)."""
import json
import os
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw, ImageFilter

from .ortak import HERE, cached_json, duration, http_get, run, short_hash, venc

W, H = 1080, 1920
HOOK_VOICE = SimpleNamespace(voice="it-IT-GiuseppeMultilingualNeural", voice_lang="tr-TR", rate="+10%",
                             pitch="+0Hz", ellipsis_pause=0.5, tts="azure")


def hook_picture(spec, vdir, work):
    """The picture for the question: an existing file, a file in the video's clips folder,
    or 'pixabay:<words>' (best vertical photo, else any photo)."""
    spec = (spec or "").strip()
    if not spec:
        return None
    if spec.lower().startswith("pixabay:"):
        key = os.environ.get("PIXABAY_API_KEY", "").strip()
        q = spec.split(":", 1)[1].strip()
        dest = work / "hooks" / f"pix_{short_hash(q)}.jpg"
        if dest.exists():
            return dest
        for orient in ("vertical", "all"):
            data = cached_json(work, "https://pixabay.com/api/", {"key": key, "q": q, "image_type": "photo",
                                                                   "orientation": orient, "safesearch": "true",
                                                                   "order": "popular", "per_page": 20})
            hits = [h for h in data.get("hits", []) if h.get("largeImageURL")]
            if hits:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(http_get(hits[0]["largeImageURL"]).content)
                return dest
        return None
    for p in (Path(spec), vdir / "klipler" / spec, HERE / "work" / "footage" / spec):
        if p.exists():
            return p
    return None


def frame_of(p, work):
    """A still picture of p (a photo itself, or a frame from 30 % into a video)."""
    if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
        return Image.open(p).convert("RGB")
    out = work / "hooks" / f"f_{short_hash(str(p))}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-ss", f"{duration(p) * 0.3:.2f}", "-i", str(p), "-frames:v", "1", str(out)])
    return Image.open(out).convert("RGB")


def question_layer(text, fonts):
    """Big question text in the upper middle, white with a dark halo; the last line in yellow."""
    from .shorts import font, wrap, shadow_text, SANS_BLACK
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = font(SANS_BLACK, 84)
    lines = wrap(text, f, W - 140, d)
    while len(lines) > 6 and f.size > 56:
        f = font(SANS_BLACK, f.size - 6)
        lines = wrap(text, f, W - 140, d)
    step = int(f.size * 1.18)
    y = int(H * 0.36) - step * len(lines) // 2
    for i, ln in enumerate(lines):
        shadow_text(img, (W / 2, y), ln, f, (255, 224, 70) if i == len(lines) - 1 else (255, 255, 255), stroke=4)
        y += step
    return img


def make_intro(question, picture, out, work, target_lufs):
    """Intro clip: the picture filling the vertical frame (slow zoom), the question in big letters, the question
    voiced. -> length in seconds."""
    from .ses import azure_body, azure_tts
    hdir = work / "hooks"
    hdir.mkdir(parents=True, exist_ok=True)
    wav = hdir / f"q_{short_hash(question, HOOK_VOICE.rate, HOOK_VOICE.pitch)}.wav"
    if not wav.exists():
        azure_tts(azure_body(question, HOOK_VOICE, []), wav, HOOK_VOICE)
    voice = hdir / f"qn_{wav.stem}_{target_lufs:.0f}.wav"
    trim = "silenceremove=start_periods=1:start_threshold=-50dB"
    run(["ffmpeg", "-y", "-i", str(wav), "-af",
         f"{trim},areverse,{trim},areverse,highpass=f=70,loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=7,"
         "aresample=48000", "-ac", "2", str(voice)])
    length = duration(voice) + 0.45

    pic = frame_of(picture, work)
    s = max(W / pic.width, H / pic.height) * 1.12
    pic = pic.resize((int(pic.width * s), int(pic.height * s)), Image.LANCZOS)
    left, top = (pic.width - W) // 2, (pic.height - H) // 2
    pic = pic.crop((left, top, left + W, top + H))
    base = hdir / f"pic_{out.stem}.png"
    pic.save(base)
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for y in range(H):                                   # darker behind the text, picture clear below
        a = int(150 * max(0.0, 1 - abs(y - H * 0.36) / (H * 0.32)))
        sd.line([(0, y), (W, y)], fill=(0, 0, 0, a))
    lay = Image.alpha_composite(shade, question_layer(question, None))
    ov = hdir / f"q_{out.stem}.png"
    lay.save(ov)
    frames = int(length * 30) + 1
    run(["ffmpeg", "-y", "-loop", "1", "-i", str(base), "-loop", "1", "-i", str(ov), "-i", str(voice),
         "-filter_complex",
         f"[0:v]zoompan=z='1+0.06*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps=30,"
         f"format=rgba[bg];[bg][1:v]overlay=0:0,fade=t=in:d=0.15,format=yuv420p[v];"
         f"[2:a]apad=pad_dur=0.45,atrim=duration={length:.3f}[a]",
         "-map", "[v]", "-map", "[a]", "-t", f"{length:.3f}", "-r", "30", *venc(18), "-c:a", "aac", "-b:a", "192k",
         "-ar", "48000", "-ac", "2", str(out)])
    return length


def loudness(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "loudnorm=print_format=json", "-f", "null",
                        "-"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr)
    try:
        return float(json.loads(m.group(0))["input_i"])
    except (AttributeError, ValueError, KeyError):
        return -16.0


def add_hook(short, question, picture, work):
    """Put the question intro in front of a finished Short (both re-encoded into one file)."""
    intro = short.with_name(short.stem + "_kanca.mp4")
    target = max(-22.0, min(-10.0, loudness(short) - 1.5))      # (speech alone sounds louder than the mixed answer)
    make_intro(question, picture, intro, work, target)
    tmp = short.with_name(short.stem + ".hook.tmp.mp4")
    run(["ffmpeg", "-y", "-i", str(intro), "-i", str(short), "-filter_complex",
         "[0:v]fps=30,setsar=1,format=yuv420p[v0];[1:v]fps=30,setsar=1,format=yuv420p[v1];"
         "[0:a]aresample=48000,aformat=channel_layouts=stereo[a0];[1:a]aresample=48000,aformat=channel_layouts=stereo[a1];"
         "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]",
         "-map", "[v]", "-map", "[a]", "-r", "30", *venc(18), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
         str(tmp)])
    tmp.replace(short)
    intro.unlink(missing_ok=True)
    return duration(short)
