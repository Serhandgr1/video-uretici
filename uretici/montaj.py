"""Editing: shots, sections, final check of the finished video, clean-up."""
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
from .ortak import (STILL_SECS, APPROVED, BLOCKED, CLIP_START, FPS, IMG_EXT, LOCKS, META, PROBES, SHARED_N, TRUSTED, WORKERS, chosen_clip_ids, clip_id, probe_dims, frames, run, short_hash, venc, write_list)
from .analiz import (STYLE, brightness, clip_frames, forbidden_concept, forbidden_objects, ocr_engine, picture_vec)
from .muzik import (measure_lufs)


def cleanup(work, keep, cap_gb=15.0, keep_free_gb=25.0, everything=False, all_temp=True):
    """Delete what is only needed while a video is made, and keep the download cache small: at most cap_gb,
    and smaller when the disk has less than keep_free_gb free. Clips chosen for any video (secim.json) and
    'keep' are never deleted. everything=True: no cache at all, only the chosen clips stay.
    all_temp=False: keep segs/ and sections/ (the next montaj can reuse them). -> bytes freed"""
    freed = 0

    def size_of(p):
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.is_dir() else \
            p.stat().st_size if p.exists() else 0

    temp = ["frames", "qc", "review", "previews", "thumbs", "shorts_tmp"] + (["segs", "sections"] if all_temp else [])
    for d in temp:
        freed += size_of(work / d)
        shutil.rmtree(work / d, ignore_errors=True)
    for f in ("visuals.mp4", "audio_mix.wav", "voice_all.wav", "voice_final.wav"):
        freed += size_of(work / f)
        (work / f).unlink(missing_ok=True)
    for f in list(work.glob("*.tmp.*")) + list(work.glob("*/*.tmp.*")):   # left by a run that was stopped
        freed += size_of(f)
        f.unlink(missing_ok=True)
    chosen = chosen_clip_ids() | {clip_id(k) for k in keep}
    foot = work / "footage"
    for f in list(foot.glob("*_preview.mp4")) + list(foot.glob("*.part")):
        if clip_id(f) not in chosen:                # small copies for the approval page / broken downloads
            freed += f.stat().st_size
            f.unlink(missing_ok=True)
    files = sorted((f for f in foot.iterdir() if f.is_file() and clip_id(f) not in chosen),
                   key=lambda f: f.stat().st_mtime)
    size = sum(f.stat().st_size for f in files)
    free = shutil.disk_usage(foot).free
    cap = 0 if everything else min(cap_gb * 2 ** 30, max(2 * 2 ** 30, size + free - keep_free_gb * 2 ** 30))
    for f in files:                                 # oldest first
        if size <= cap:
            break
        n = f.stat().st_size
        f.unlink(missing_ok=True)
        size -= n
        freed += n
    return freed


# ---------- 4. video ----------
ANCHORS = [(0.5, 0.5), (0.25, 0.35), (0.75, 0.65), (0.5, 0.25), (0.3, 0.7), (0.7, 0.3)]
DIM = ",eq=brightness=-0.06:saturation=0.9"


def dim_filter(src):
    """Darken every clip towards the same calm level: bright footage gets more, dark footage less."""
    avg = (PROBES.get(f"Y2|{src}") or [70, 0])[0]
    b = -0.06 - max(0.0, avg - 80) / 450                 # e.g. average 140 -> -0.19
    gamma = 1.0 if avg <= 100 else 0.85
    return f",eq=brightness={b:.3f}:saturation=0.9:gamma={gamma}"


def render_video_seg(src, dst, start, length, dim):
    vf = "scale=1920:1080:force_original_aspect_ratio=increase:flags=lanczos,crop=1920:1080,setsar=1"
    vf += (dim_filter(src) if dim else "") + f",fps={FPS},tpad=stop_mode=clone:stop_duration=10,scale=out_range=tv,format=yuv420p"
    run(["ffmpeg", "-y", "-ss", f"{start:.3f}", "-i", str(src), "-frames:v", str(frames(length)), "-an",
         "-vf", vf, *venc(16), str(dst)])


PARALLAX = [(1, 0), (-1, 0), (0, -1), (0.7, -0.7), (-0.7, -0.7), (0, 1)]
PARALLAX_PX = 34        # how far the nearest part of a picture slides against the far part (pixels of 1920)


def render_still_seg(src, dst, length, dim, variant, work, depth=None):
    """Slow 10% zoom (in or out) over a still, drawn with sub-pixel accuracy (OpenCV, bicubic).
    FFmpeg's zoompan rounds the crop to whole pixels every frame, which makes slow zooms jitter.
    depth (kurgu: remotion): a depth map of the picture - near pixels also slide sideways against far ones (2.5D)."""
    import cv2
    import numpy as np
    W, H, Z = 1920, 1080, 0.10
    base = work / "footage" / f"prep_{src.stem}.jpg"
    if not base.exists():
        w, h = probe_dims(src)
        if w / max(h, 1) < 1.25:
            # upright photo (a bust, a statue): shown whole in the middle, on a dark blurred copy of itself -
            # cropping it to 16:9 would cut the face in half
            run(["ffmpeg", "-y", "-i", str(src), "-filter_complex",
                 "[0]scale=3840:2160:force_original_aspect_ratio=increase,crop=3840:2160,boxblur=60:2,"
                 "eq=brightness=-0.22:saturation=0.8[bg];[0]scale=-2:2160:flags=lanczos[fg];"
                 "[bg][fg]overlay=(W-w)/2:0", "-q:v", "2", str(base)])
        else:
            run(["ffmpeg", "-y", "-i", str(src), "-vf",
                 "scale=3840:2160:force_original_aspect_ratio=increase:flags=lanczos,crop=3840:2160",
                 "-q:v", "2", str(base)])
    img = cv2.imdecode(np.fromfile(str(base), np.uint8), cv2.IMREAD_COLOR)
    sw, sh = round(W * (1 + Z)), round(H * (1 + Z))     # at the closest zoom 1 picture pixel = 1 video pixel
    img = cv2.resize(img, (sw, sh), interpolation=cv2.INTER_AREA)
    n = max(1, frames(length))
    ax, ay = ANCHORS[variant % len(ANCHORS)]
    dmap = None
    if depth is not None and Path(depth).exists():
        d = cv2.imdecode(np.fromfile(str(depth), np.uint8), cv2.IMREAD_UNCHANGED).astype(np.float32)
        d = cv2.resize(d, (sw, sh), interpolation=cv2.INTER_CUBIC)
        lo, hi = np.percentile(d, 8), np.percentile(d, 97)
        if hi - lo > 1e-3:
            d = np.clip((d - lo) / (hi - lo), 0, 1)
            dmap = cv2.GaussianBlur(d, (0, 0), 3)          # soft edges: no hard cut-out look
            pdx, pdy = PARALLAX[variant % len(PARALLAX)]
            gu, gv = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    vf = "setsar=1" + (dim_filter(src) if dim else "") + ",scale=out_range=tv,format=yuv420p"
    proc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                             "-r", str(FPS), "-i", "-", "-frames:v", str(n), "-an", "-vf", vf, *venc(16), str(dst)],
                            stdin=subprocess.PIPE)
    try:
        for i in range(n):
            t = i / max(n - 1, 1)
            zoom = 1 + Z * t if variant % 2 == 0 else 1 + Z * (1 - t)
            cw, ch = sw / (1 + Z) * (1 + Z) / zoom, sh / (1 + Z) * (1 + Z) / zoom   # crop size in picture pixels
            x0, y0 = (sw - cw) * ax, (sh - ch) * ay
            k = W / cw
            m = np.float32([[k, 0, -x0 * k], [0, k, -y0 * k]])
            if dmap is None:
                frame = cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
            else:
                # depth seen at each output pixel, then near pixels are fetched from further along the drift
                dd = cv2.warpAffine(dmap, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
                s = PARALLAX_PX * (t - 0.5) * 2 * dd
                mx = gu / k + x0 - s * pdx / k
                my = gv / k + y0 - s * pdy / k
                frame = cv2.remap(img, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
            proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()
        proc.wait()
    if proc.returncode or not dst.exists():
        raise RuntimeError(f"could not render the still {src.name}")
    return dst


PER_CLIP = {}           # clip id -> seconds you want it on screen (approval page), instead of max_clip


def best_offset(c, d, win, style, work):
    """Where in the usable part of a clip a window of `win` seconds matches the wanted look best
    (its frames are scored with CLIP). -> seconds after the start of the usable part."""
    if c.suffix.lower() in IMG_EXT or not STYLE or not style or d == math.inf or d <= win + 1:
        return 0.0
    key = f"BEST|{short_hash(*style[0], '|', *style[1])}|{c}|{d:.1f}|{win:.1f}"
    if key not in PROBES:
        frames_ = clip_frames(c, CLIP_START.get(c, 0.0), d, SHARED_N[0], work)
        n, best = len(frames_), (-1.0, 0.0)
        times = [d * (i + 0.5) / max(n, 1) for i in range(n)]
        scores = [STYLE[0].score(f, *style)[0] for f in frames_]
        for t in times:
            s0 = min(max(0.0, t - win / 2), d - win)
            inside = [x for x, tt in zip(scores, times) if s0 <= tt <= s0 + win]
            if inside and sum(inside) / len(inside) > best[0]:
                best = (sum(inside) / len(inside), s0)
        PROBES[key] = best[1]
    return PROBES[key]


STRETCH_STILL = 2.0     # a photo may stay up to 2x its normal time (slow zoom) when a section is short of footage


def stretch(length, clips, durs, max_clip, offs, lens):
    """Seconds per clip. When the chosen clips are a little shorter than the section, each one is shown a bit
    longer (as far as its usable part allows; a photo up to 1.5x) instead of repeating a clip at the end.
    offs (where each clip starts) is moved earlier when a longer piece no longer fits after it."""
    photo = {c: c.suffix.lower() in IMG_EXT for c in clips}
    base = {c: min(STILL_SECS[0], max_clip) if photo[c] else min(lens.get(c, max_clip), durs[c]) for c in clips}
    room = {c: base[c] * STRETCH_STILL if photo[c] else max(durs[c], base[c]) for c in clips}
    want = dict(base)
    for _ in range(4):                              # spread the missing seconds over the clips that can take more
        missing = length - sum(want.values())
        free = [c for c in clips if want[c] < room[c] - 1e-6]
        if missing <= 1e-6 or not free:
            break
        weight = sum(base[c] for c in free)
        for c in free:
            want[c] = min(room[c], want[c] + missing * base[c] / weight)
    out = dict(lens)
    for c in clips:
        if want[c] > base[c] + 1e-6:
            out[c] = want[c]
            if not photo[c]:
                offs[c] = max(0.0, min(offs.get(c, 0.0), durs[c] - want[c]))
        elif photo[c]:
            out.setdefault(c, base[c])
    return out


OPEN_SHOT = 9.0        # seconds per shot in the first minute of a video (the sleep pace comes later)


def opening_order(clips):
    """The video must not open on still photos or dark pictures (viewers decide in seconds): moving clips
    that are bright enough come first, in your order; photos and dark clips after them."""
    lively = [c for c in clips if c.suffix.lower() not in IMG_EXT and brightness(c)[0] >= 30]
    return lively + [c for c in clips if c not in lively]


def plan_section(length, clips, durs, max_clip, xfade, firsts=None, lens=None, opening=0.0):
    """Cut the section time into pieces (clip, start, seconds). No piece is shorter than min_seg.
    firsts: where each clip starts (its best part), lens: seconds wanted per clip (else max_clip).
    opening: the first seconds of the whole video are in this section - short shots there (OPEN_SHOT)."""
    min_seg = max(2 * xfade, 3.0)
    offs = dict(firsts or {})
    if opening:
        clips = opening_order(clips)
    lens = stretch(length, clips, durs, max_clip, offs, lens or {})
    plan, t, k = [], 0.0, 0
    while length - t > 1e-6:
        c = clips[k % len(clips)]
        k += 1
        ss = offs.get(c, 0.0)
        if durs[c] - ss < min_seg:
            ss = 0.0
        avail = durs[c] - ss
        if c.suffix.lower() in IMG_EXT:
            avail = min(avail, lens.get(c, STILL_SECS[0]))   # a photo: 8 s (12 s in long videos), a bit more if stretched
        rem = length - t
        d = min(lens.get(c, max_clip), avail, rem)
        if t < opening and not c.name.startswith("rm_"):
            d = min(d, OPEN_SHOT)
        if 0 < rem - d < min_seg:               # do not leave a tiny piece at the end
            short = min_seg - (rem - d)
            d = rem if (rem <= avail + 0.5 or d - short < min_seg) else d - short   # (0.5 s: frame rounding)
        d = min(rem, math.floor(d * FPS + 1e-6) / FPS)
        if d <= 0:                              # less than one frame left: give it to the shot before
            if plan:
                plan[-1] = (plan[-1][0], plan[-1][1], plan[-1][2] + rem)
            break
        plan.append((c, CLIP_START.get(c, 0.0) + ss, d))
        offs[c] = ss + d
        t += d
    return plan


MIN_PARA = 8.0         # a paragraph shorter than this shares the pictures of the one before it


def para_span(starts, length, p):
    """(start, end) of the stretch the montage gives paragraph p: the same joining as match_paragraphs (a paragraph
    under MIN_PARA, or one after a span still under it, is joined to the span before)."""
    idx, spans, owner = sorted(starts), [], {}
    for k, i in enumerate(idx):
        t0 = 0.0 if k == 0 else min(starts[i], length)
        t1 = length if k + 1 == len(idx) else min(starts[idx[k + 1]], length)
        if spans and (t1 - t0 < MIN_PARA or spans[-1][1] - spans[-1][0] < MIN_PARA):
            spans[-1][1] = t1
        else:
            spans.append([t0, t1])
        owner[i] = len(spans) - 1
    return tuple(spans[owner[p]]) if p in owner else (starts.get(p, 0.0), length)


def match_paragraphs(clips, cues, starts, length, durs, lens, max_clip, work, forced=None):
    """Which chosen clips go under which paragraph. cues: {paragraph index: English picture note} from the
    script's [gorsel: ...] lines, starts: {paragraph index: seconds from the section start}. CLIP compares
    every clip with every note; a clip goes to the paragraph it matches best (compared with the other
    paragraphs, so a clip that matches everything a little does not take them all), until that paragraph's
    time is full. forced: {clip: paragraph index} - clips you chose on the approval page under a paragraph
    go there, before anything is matched. -> [(start, end, [clips, best first])] in time order, or None."""
    if not cues or not starts or not STYLE or not clips:
        return None
    import numpy as np
    idx = sorted(starts)
    first, cur, spans, span_of = cues[min(cues)], None, [], {}
    for k, i in enumerate(idx):
        t0 = 0.0 if k == 0 else min(starts[i], length)
        t1 = length if k + 1 == len(idx) else min(starts[idx[k + 1]], length)
        cur = cues.get(i, cur) or first             # a paragraph without a note continues the one before
        if spans and (t1 - t0 < MIN_PARA or spans[-1][1] - spans[-1][0] < MIN_PARA):
            spans[-1][1] = t1                       # too short for its own pictures: joined with the one before
            span_of[i] = len(spans) - 1
            continue
        spans.append([t0, t1, cur])
        span_of[i] = len(spans) - 1
    if len(spans) < 2:
        return None
    vecs = {c: picture_vec(c, work) for c in clips}
    ok = [c for c in clips if vecs[c] is not None]
    if not ok:
        return None
    sim = np.stack([vecs[c] for c in ok]) @ STYLE[0].texts([n for _, _, n in spans]).T
    sim = sim - sim.mean(axis=1, keepdims=True)

    def room(c):                                    # the longest a clip can stay on screen without starting over
        return STILL_SECS[0] * STRETCH_STILL if c.suffix.lower() in IMG_EXT else min(durs[c], 3 * max_clip)
    secs = room       # a paragraph counts as full by what its clips CAN show: otherwise clips are borrowed from
    need = [t1 - t0 for t0, t1, _ in spans]     # other paragraphs and the same few come back again and again
    have, groups, placed = [0.0] * len(spans), [[] for _ in spans], set()

    def put(ci, pi):
        placed.add(ci)
        have[pi] += secs(ok[ci])
        groups[pi].append((sim[ci, pi], ok[ci]))
    rank = {c: k for k, c in enumerate(forced or {})}   # the order you clicked them in, inside each paragraph
    for ci, c in enumerate(ok):                     # your choice per paragraph comes first, kept in front
        p = (forced or {}).get(c)
        if p is not None and p in span_of:
            put(ci, span_of[p])
            groups[span_of[p]][-1] = (10.0 + 1.0 / (1 + rank[c]), c)   # (3 Nov: was the CLIP order)
    for ci, pi in sorted(np.ndindex(sim.shape), key=lambda x: -sim[x]):
        if ci not in placed and not groups[pi]:     # then every paragraph gets its own best clip
            put(ci, pi)
    for ci in sorted(set(range(len(ok))) - placed, key=lambda c: -sim[c].max()):
        # then the rest, each to the best-matching paragraph that still has time to fill (none: the best one)
        open_ = [pi for pi in range(len(spans)) if have[pi] < need[pi]]
        put(ci, max(open_ or range(len(spans)), key=lambda pi: sim[ci, pi]))
    for c in clips:                                 # no fingerprint (rare): to the emptiest paragraph
        if vecs[c] is None:
            pi = min(range(len(spans)), key=lambda k: have[k] - need[k])
            have[pi] += secs(c)
            groups[pi].append((-9.0, c))
    uses = {c: sum(1 for g in groups for _, x in g if x is c) for c in clips}
    for pi, g in enumerate(groups):
        # a paragraph whose clips still cannot fill its time would show the same clip again and again: it also
        # gets clips of other paragraphs - the least used first, then the best matching (never those of the
        # paragraphs next to it, so nothing comes twice in a row)
        near = {c for k in (pi - 1, pi + 1) if 0 <= k < len(groups) for _, c in groups[k]}
        for ci in sorted(range(len(ok)), key=lambda k: (uses[ok[k]], -sim[k, pi])):
            if sum(room(c) for _, c in g) >= need[pi]:
                break
            c = ok[ci]
            if c.name.startswith("rm_"):            # a Remotion scene belongs to its own paragraph only (Bilim v2:
                continue                            # borrowed scenes filled facts 14, 15, 36 with other graphics)
            if all(c is not x for _, x in g) and c not in near:
                g.append((sim[ci, pi] - 1.0, c))    # after the paragraph's own clips
                uses[c] += 1
    return [(t0, t1, [c for _, c in sorted(g, key=lambda x: -x[0])]) for (t0, t1, _), g in zip(spans, groups)]


def plan_matched(groups, durs, max_clip, xfade, firsts, lens, opening=0.0):
    """plan_section for each paragraph with its own clips, one after another. When a paragraph has more
    clips than time, each one is shown shorter (not under 4 s), so every chosen clip is still seen."""
    plan, done = [], 0.0
    for t0, t1, cl in groups:
        # whole video frames: a paragraph boundary between two frames left a piece shorter than one frame,
        # which plan_section rounded down to 0 s forever (MemoryError, Firavun 21 Oct)
        end = round(t1 * FPS) / FPS
        span, own = end - done, dict(lens)
        done = end
        if span <= 0:
            continue
        scene = cl[0] if cl and cl[0].name.startswith("rm_") else None      # only the paragraph's own scene
        if scene is not None:                       # a Remotion scene: the whole paragraph, one piece, from its start
            own[scene] = span
            plan += plan_section(span, [scene], durs, span, xfade, {}, own)
            continue
        base = {c: min(STILL_SECS[0], max_clip) if c.suffix.lower() in IMG_EXT else min(lens.get(c, max_clip), durs[c])
                for c in cl}
        total = sum(base.values())
        if total > span:
            for c in cl:
                own[c] = max(4.0, base[c] * span / total)
        plan += plan_section(span, cl, durs, max_clip, xfade, firsts, own, opening=max(0.0, opening - t0))
    return plan


SITE_CREDIT = {"esa_": "ESA/Hubble", "webb_": "ESA/Webb", "eso_": "ESO"}


def burn_credit(c):
    """Credit that must be visible on screen while clip c is shown (ESA/Hubble, ESA/Webb, ESO), or ''."""
    prefix = next((k for k in SITE_CREDIT if c.name.startswith(k)), None)
    if not prefix:
        return ""
    return (META.get(c) or {}).get("burn_credit") or SITE_CREDIT[prefix]


MARK_SECS = 4.0        # an on-screen mark ('28 / 100') stays this long, fading in and out


def build_section(num, length, plan, work, a, fade_in=0.0, fade_out=0.0, marks=()):
    """marks: [(seconds from the section start, text)] - small labels shown bottom right, e.g. the number of
    a fact in a '100 facts' video (the narration does not say the number)."""
    sdir = work / "segs"
    sdir.mkdir(exist_ok=True)
    xfade = a.xfade
    from . import kurgu
    edit = kurgu.on(a)
    depths = kurgu.depth_maps(sorted({c for c, _, _ in plan if c.suffix.lower() in IMG_EXT}), work) if edit else {}
    segs = []
    for n, (c, ss, d) in enumerate(plan):
        ext = d + (xfade if n < len(plan) - 1 else 0)   # extra time that the crossfade overlaps
        smooth = "smooth1" if c.suffix.lower() in IMG_EXT else ""      # (new still motion: old parts not reused)
        if depths.get(c):
            smooth += f"_d{kurgu.PARALLAX_KEY}"
        seg = sdir / f"seg_{short_hash(c, ss, ext, a.dim and dim_filter(c), n + num, smooth)}.mp4"
        if not seg.exists():
            if c.suffix.lower() in IMG_EXT:
                render_still_seg(c, seg, ext, a.dim, n + num, work, depth=depths.get(c))
            else:
                render_video_seg(c, seg, ss, ext, a.dim)
        credit = burn_credit(c)
        if credit:                                  # ESA/ESO: their licence wants the credit visible in the video
            cseg = seg.with_name(seg.stem + f"_cr{short_hash(credit)}.mp4")
            if not cseg.exists():
                txt = (f"Görüntü: {credit}"[:70].replace("\\", "/").replace(":", "\\:").replace("'", "’")
                       .replace(",", "\\,"))
                run(["ffmpeg", "-y", "-i", str(seg), "-vf",
                     f"drawtext=fontfile='C\\:/Windows/Fonts/arial.ttf':expansion=none:text='{txt}':fontsize=h/45:"
                     "fontcolor=white@0.55:shadowcolor=black@0.6:shadowx=2:shadowy=2:x=w-tw-h/40:y=h-th-h/40",
                     *venc(16), "-an", str(cseg)])
            seg = cseg
        segs.append(seg)

    cuts, acc = [], 0.0
    for i in range(1, len(plan)):
        acc += plan[i - 1][2]
        cuts.append(acc + xfade / 2)                # middle of the crossfade
    atm = leak = None
    leaks = []
    if edit:
        atm, leak = kurgu.overlays(work)
        leaks = kurgu.leak_times(cuts, marks, length) if leak else []
    out = work / "sections" / f"section_{num:02d}_{short_hash(*segs, length, xfade, a.crf, a.preset, fade_in, fade_out, a.bitrate, *marks, atm or '', leak or '', *leaks)}.mp4"
    out.parent.mkdir(exist_ok=True)
    if out.exists():
        return out
    graph = [f"[{i}:v]settb=AVTB,fps={FPS},setsar=1,scale=out_range=tv,format=yuv420p[s{i}]" for i in range(len(segs))]
    if xfade > 0 and len(segs) > 1:
        prev, offset = "s0", 0.0
        for i in range(1, len(segs)):
            offset += plan[i - 1][2]
            graph.append(f"[{prev}][s{i}]xfade=transition=fade:duration={xfade}:offset={offset:.4f}[x{i}]")
            prev = f"x{i}"
    else:
        graph.append("".join(f"[s{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=1:a=0[x0]")
        prev = "x0"
    extra_in = []
    if atm:                                         # dust + vignette over everything (a seamless loop)
        extra_in += ["-threads", "2", "-stream_loop", "-1", "-i", str(atm)]    # (few decoder threads: memory)
        graph.append(f"[{len(segs)}:v]setpts=PTS-STARTPTS,fps={FPS}[atm];[{prev}][atm]overlay=shortest=1:format=auto[xa]")
        prev = "xa"
    for j, tl in enumerate(leaks):                  # warm light over the cut where a new fact begins
        k = len(segs) + (1 if atm else 0) + j
        st = max(0.0, tl - kurgu.LEAK_SECS / 2)
        extra_in += ["-threads", "1", "-itsoffset", f"{st:.3f}", "-i", str(leak)]
        graph.append(f"[{k}:v]fps={FPS}[lk{j}];[{prev}][lk{j}]overlay=eof_action=pass:format=auto:"
                     f"enable='between(t,{st:.3f},{st + kurgu.LEAK_SECS:.3f})'[xl{j}]")
        prev = f"xl{j}"
    fades = ""
    if fade_in:
        fades += f",fade=t=in:st=0:d={fade_in}"
    if fade_out:
        fades += f",fade=t=out:st={max(0.0, length - fade_out):.3f}:d={fade_out}"
    labels = ""
    for t0, text in marks:
        txt = str(text).replace("\\", "/").replace(":", "\\:").replace("'", "’").replace(",", "\\,")
        t1 = t0 + MARK_SECS
        alpha = (f"if(lt(t\\,{t0 + 0.6:.2f})\\,(t-{t0:.2f})/0.6\\,"
                 f"if(gt(t\\,{t1 - 0.8:.2f})\\,({t1:.2f}-t)/0.8\\,1))")
        labels += (f",drawtext=fontfile='C\\:/Windows/Fonts/ariblk.ttf':expansion=none:text='{txt}':"
                   f"fontsize=h/16:fontcolor=white:alpha='{alpha}':borderw=3:bordercolor=black@0.6:"
                   f"x=w-tw-h/18:y=h-th-h/9:enable='between(t\\,{t0:.2f}\\,{t1:.2f})'")
    graph.append(f"[{prev}]tpad=stop_mode=clone:stop_duration=2{fades}{labels},format=yuv420p[v]")
    cmd = ["ffmpeg", "-y"]
    for s in segs:
        cmd += ["-i", str(s)]
    cmd += extra_in
    run(cmd + ["-filter_complex", ";".join(graph), "-map", "[v]", "-frames:v", str(frames(length)),
               *venc(a.crf, a.preset, a.bitrate), "-r", str(FPS),
               "-pix_fmt", "yuv420p", "-color_range", "tv", str(out)])
    return out


def extend_video(main_out, visuals, ambient, drone, total, hours, work):
    """Long version: after the narration the visuals and the ambience keep looping (video is copied, not re-encoded)."""
    target = hours * 3600
    tail = target - total
    if tail <= 0:
        print(f"  --extend {hours}h is shorter than the video itself, skipped")
        return None
    n = math.ceil(tail / total)
    write_list([visuals] * n, work / "loop_list.txt")
    inputs, labels, graph = [], [], []
    if ambient:
        inputs += ["-stream_loop", "-1", "-i", str(ambient)]
        labels.append("[0:a]")
    if drone:
        inp, chain = drone
        graph.append(f"[{len(labels)}:a]{chain},afade=t=in:d=4,afade=t=out:st={tail - 10:.3f}:d=10[dr]")
        inputs += inp
        labels.append("[dr]")
    if not labels:
        inputs += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
        labels.append("[0:a]")
    graph.append("".join(labels) + (f"amix=inputs={len(labels)}:normalize=0," if len(labels) > 1 else "")
                 + f"alimiter=limit=0.89:level=disabled,afade=t=out:st={tail - 10:.3f}:d=10[a]")
    tail_audio = work / "tail_audio.m4a"
    print(f"  making {tail / 3600:.1f} h of ambience")
    run(["ffmpeg", "-y"] + inputs + ["-filter_complex", ";".join(graph), "-map", "[a]", "-t", f"{tail:.3f}",
                                     "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(tail_audio)])
    tail_video = work / "tail.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "loop_list.txt"), "-i", str(tail_audio),
         "-map", "0:v", "-map", "1:a", "-c", "copy", "-t", f"{tail:.3f}", str(tail_video)])
    out = main_out.with_name(f"{main_out.stem}_{hours:g}h{main_out.suffix}")
    write_list([main_out, tail_video], work / "extended_list.txt")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "extended_list.txt"),
         "-c", "copy", "-movflags", "+faststart", str(out)])
    return out


# ---------- main ----------
def final_check(out, res, a, work):
    """Look at the finished video like a viewer would: a frame every 3 s is checked for text/logos (OCR),
    too much brightness and empty/black pictures; the sound for loudness, peaks and length.
    -> ({clip: reason} for clips that must be replaced, [notes for the report])"""
    total, timeline = res["total"], res["timeline"]
    step = 3.0
    qdir = work / "qc"
    shutil.rmtree(qdir, ignore_errors=True)
    qdir.mkdir()
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(out), "-filter_complex",
                        f"[0:v]fps=1/{step},scale=1280:-2,split[a][b];"
                        "[a]format=yuv420p,signalstats,metadata=print,nullsink;[b]null[o]",
                        "-map", "[o]", "-q:v", "3", str(qdir / "f_%05d.jpg")],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    stats = list(zip(*(map(float, re.findall(k + r"=([\d.]+)", r.stderr)) for k in ("YAVG", "YHIGH", "YMAX"))))
    frames_ = sorted(qdir.glob("f_*.jpg"))
    problems, notes = {}, []

    def clip_at(t):
        return next((c for t0, t1, c, _ in timeline if t0 <= t < t1), None)

    def section_at(t):
        return next((n for t0, t1, _, n in timeline if t0 <= t < t1), None)

    def flag(t, reason):
        c = clip_at(t)
        mm = f"{int(t // 60)}:{int(t % 60):02d}"
        if c in TRUSTED:
            notes.append(f"{mm}  {reason}  ({c.name}, your own clip - kept)")
            return
        # you saw it and chose it: noted, never thrown out - the object finder called a galaxy 'a person' and
        # the page opened again for it (3 Nov); the frame scan after the video catches real faults
        if c in APPROVED:
            notes.append(f"{mm}  {reason}  ({c.name}, you chose it - kept)")
            return
        notes.append(f"{mm}  {reason}  ({c.name if c else '?'})")
        if c and c not in problems:
            problems[c] = reason

    use_ocr = a.ocr_frames > 0

    def frame_issue(i, f):
        t = i * step
        if t < 2.5 or t > total - 3.5:          # fade in / fade out
            return None
        if i < len(stats):
            avg, high, ymax = stats[i]
            if a.max_brightness and avg > a.max_brightness * 1.25 or a.max_highlights and high > a.max_highlights * 1.15:
                return f"too bright (average {avg:.0f}, highlights {high:.0f})"
            if ymax < 45:
                return "empty / black picture"
            near = sorted(x[0] for x in stats[max(0, i - 5):i] + stats[i + 1:i + 6])
            if near and avg >= 80 and avg > 3 * max(near[len(near) // 2], 1):   # a sudden flash in a calm video
                return f"sudden bright picture (average {avg:.0f}, around it {near[len(near) // 2]:.0f})"
        why_obj = forbidden_objects(f)
        if why_obj:
            return f"not allowed in this video: {why_obj}"
        why_k = forbidden_concept(f, a.category, bool(c := clip_at(t)) and c.name.startswith("ai_"))
        if why_k and not any(t0 > 0 and abs(t - t0) <= a.xfade for t0, _, _, _ in res.get("timeline", [])):
            return why_k
        style = res.get("styles", {}).get(section_at(t))
        in_fade = any(t0 > 0 and abs(t - t0) <= a.xfade for t0, _, _, _ in res.get("timeline", []))
        if STYLE and a.style_min and style and not in_fade:     # crossfade: two pictures blended, not the clip's fault
            sc, why = STYLE[0].score(f, *style)
            if sc < a.style_min * 0.8:
                return f"does not match the wanted look (looks like '{why}')"
        # our own number marks and ESA/ESO credit lines are text on purpose (frame times are only exact to a step;
        # around a crossfade the credited clip may be the one before or after)
        ours = (any(t0 - step <= t <= t1 + step for t0, t1 in res.get("mark_times", []))
                or any(burn_credit(c) for c in (clip_at(t), clip_at(t - a.xfade - 1), clip_at(t + a.xfade + 1)) if c))
        if use_ocr and not ours:
            eng = ocr_engine()
            with LOCKS["ocr"]:
                found, _ = eng(str(f))
            words = [x[1] for x in (found or []) if float(x[2]) >= 0.5 and len(x[1].strip()) >= 2]
            if words:
                return f"text/logo on screen: '{' '.join(words)[:40]}'"
        return None

    with ThreadPoolExecutor(WORKERS) as ex:
        issues = list(ex.map(lambda x: frame_issue(*x), enumerate(frames_)))
    for i, why in enumerate(issues):
        if why:
            flag(i * step, why)

    m = measure_lufs(["-i", str(out)], [])
    if m:
        li, tp = float(m["input_i"]), float(m["input_tp"])
        notes.append(f"sound: loudness {li:.1f} LUFS (target about {a.loudness}), peak {tp:.1f} dBTP"
                     + ("  <- check" if abs(li - a.loudness) > 2 or tp > -1 else "  OK"))
    if res.get("music_note"):
        notes.append(res["music_note"])
    vd_txt = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration",
                             "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout
    vd = float((re.findall(r"[\d.]+", vd_txt) or ["0"])[0])     # ffprobe may add a trailing comma
    notes.append(f"length: video {vd:.1f}s, voice {total:.1f}s" + ("  OK" if abs(vd - total) < 0.5 else "  <- check"))
    if not problems:
        notes.insert(0, f"pictures: {len(frames_)} frames checked, no text, logos, black or too bright pictures")
    return problems, notes


def ban_clips(problems, blocklist):
    """Never use these clips again: add them to the block list (memory and blocklist.txt)."""
    lines = []
    for c, reason in problems.items():
        name = c.stem.lower()
        if name not in BLOCKED:
            BLOCKED.append(name)
            lines.append(f"{c.stem}    # auto: {reason[:60]}")
    if lines:
        with open(blocklist, "a", encoding="utf-8") as fh:
            fh.write("\n" + "\n".join(lines) + "\n")


def contact_page(video, step=3.0):
    """kontrol_sayfasi.html next to the video: a frame every few seconds with its time, to look over the whole
    video in a minute (small things the checks cannot see: a few lit houses, a tiny person in a corner)."""
    import base64
    tmp = video.parent / "kontrol_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf",
                    f"fps=1/{step},scale=320:-2,drawtext=fontfile='C\\:/Windows/Fonts/arialbd.ttf':"
                    "text='%{pts\\:hms}':x=4:y=4:fontsize=16:fontcolor=yellow:box=1:boxcolor=black@0.6,tile=6x5",
                    "-q:v", "4", str(tmp / "s_%03d.jpg")], capture_output=True)
    sheets = sorted(tmp.glob("s_*.jpg"))
    imgs = "\n".join(f'<img src="data:image/jpeg;base64,{base64.b64encode(f.read_bytes()).decode()}">' for f in sheets)
    page = video.with_name("kontrol_sayfasi.html")
    page.write_text(f"""<!doctype html><html lang="tr"><head><meta charset="utf-8"><title>Kontrol: {video.stem}</title>
<style>body{{background:#111;color:#ddd;font-family:Segoe UI,sans-serif;margin:16px}}img{{width:100%;display:block;margin:0 0 6px}}</style>
</head><body><h2>{video.name} &mdash; her {step:.0f} saniyede bir kare</h2>
<p>Yüklemeden önce bir dakika göz at: insan, ev, ışıklı köy, yazı, kolaj, ani parlama var mı? Varsa saatini not et.</p>
{imgs}</body></html>""", encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    return page
