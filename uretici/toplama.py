"""Gathering the footage of a section (parallel downloads and checks, best ones kept)."""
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
from .ortak import (STILL_SECS, CLIP_START, FILLER, IMG_EXT, META, POOL_LOG, REJECTED, USED_BEFORE, VIDEO_EXT, WORKERS, blocked, clip_id, probe_dims, save_probes)
from .analiz import (dedupe, clip_length, permanent_reject, style_check)
from .kaynaklar import (footage_iter)


def gather_clips(queries, need, work, sources, keys, q, max_clip, used, durs, max_stills=None, style=None,
                 choose=1.0):
    """Collect candidates over the section's search terms (taking turns), then keep the ones that match the
    wanted look best. choose=2.5 means: look at about 2.5x the footage needed and use the best part."""
    pool, total, seen = [], 0.0, set()
    for x in queries:
        print(f"    search: {x}")
    iters = [footage_iter(sources, x, work, keys, q) for x in queries]
    target = need * max(1.0, choose)

    def judge(p):
        try:
            if p not in durs:
                durs[p] = clip_length(p, q)
            if not durs[p]:
                if permanent_reject(p, q):
                    REJECTED.add(clip_id(p))
                save_probes()
                return None
            if p.suffix.lower() not in IMG_EXT and not p.name.startswith("commonsimg_") \
                    and probe_dims(p)[0] < q.min_w:
                return None                         # below the resolution wanted in this pass
            score = 1.0
            if style and q.style_min:
                score, why = style_check(p, CLIP_START.get(p, 0.0), 0 if p.suffix.lower() in IMG_EXT else durs[p],
                                         3, q.work, q.style_min, *style)
                if score < q.style_min:
                    print(f"      skip (does not match the wanted look, looks like '{why}', {score:.2f}): {p.name}")
                    return None
            save_probes()
            return score
        except Exception as e:                      # one broken file must not stop the video
            print(f"      skip (could not be checked: {e}): {p.name}")
            return None

    def advance(it):
        try:
            return next(it)                         # searches and downloads the next candidate of this term
        except StopIteration:
            return StopIteration
        except Exception as e:
            print(f"      (search stopped: {e})")
            return StopIteration

    running, loading = {}, {}                       # check jobs, download jobs (one per search term)
    with ThreadPoolExecutor(WORKERS) as ex, ThreadPoolExecutor(WORKERS) as dl:
        while (iters or running or loading) and total < target:
            for it in iters:                        # keep up to WORKERS downloads going
                if len(loading) >= WORKERS or len(running) >= WORKERS * 2:
                    break
                if it not in loading.values():
                    loading[dl.submit(advance, it)] = it
            if not running and not loading:
                break
            done, _ = wait(list(running) + list(loading), return_when=FIRST_COMPLETED)
            on_screen = (lambda c: min(STILL_SECS[0], max_clip) if durs[c] == math.inf else min(durs[c], max_clip))
            for fut in done:
                if fut in loading:
                    it = loading.pop(fut)
                    p = fut.result()
                    if p is StopIteration:
                        iters.remove(it)
                    elif p is not None and p not in used and p not in seen and not blocked(p) \
                            and clip_id(p) not in USED_BEFORE:
                        seen.add(p)
                        running[ex.submit(judge, p)] = p
                    continue
                p = running.pop(fut)
                score = fut.result()
                if score is not None:
                    pool.append((score, p))
                    total += on_screen(p)
        for fut in list(running) + list(loading):
            fut.cancel()
    clips, have, scenes = [], 0.0, {}
    on_screen = (lambda c: min(STILL_SECS[0], max_clip) if durs[c] == math.inf else min(durs[c], max_clip))
    near_dup = set(pool_paths := [p for _, p in sorted(pool, key=lambda x: -x[0])]) - \
        set(dedupe(pool_paths, work, also=[c for c in used if c.exists()]))
    for score, p in sorted(pool, key=lambda x: -x[0]):     # best match with the wanted look first
        if p in near_dup:
            continue                                # looks nearly the same as a better one (photo series)
        if max_stills is not None and p.suffix.lower() in IMG_EXT and \
                sum(1 for c in clips if c.suffix.lower() in IMG_EXT) >= max_stills:
            continue                                # enough paintings/photos in this section
        scene = META.get(p, {}).get("scene")
        if scene and scenes.get(scene, 0) >= 2:
            continue                                # variety: not a third clip of the same series
        if scene:
            scenes[scene] = scenes.get(scene, 0) + 1
        clips.append(p)
        have += on_screen(p)
        if have >= need:
            break
    if len(pool) > len(clips):
        print(f"    chose the best {len(clips)} of {len(pool)} suitable clips")
    POOL_LOG.extend(pool)
    return clips


def local_clips(folder, queries, q, durs):
    files = sorted(p for p in Path(folder).iterdir() if p.suffix.lower() in VIDEO_EXT | IMG_EXT)
    files = [p for p in files if not blocked(p) and durs.setdefault(p, clip_length(p, q))]
    words = {w for x in queries for w in re.findall(r"[a-z0-9]+", x.lower()) if w not in FILLER}
    matched = [p for p in files if words & set(re.findall(r"[a-z0-9]+", p.stem.lower()))]
    for p in files:
        META.setdefault(p, {"source": "your own clip", "title": p.name, "credit": ""})
    return matched or files
