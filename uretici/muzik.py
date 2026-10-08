"""Background music and ambient sound."""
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
from .ortak import (AUDIO_EXT, DISABLED, FILLER, META, PROBES, blocked, cached_json, duration, fetch, run, short_hash)
from .metin import (PROFILES, relevant)
from .kaynaklar import (freesound_iter, take_turns)


# Sounds made with FFmpeg when no ambience file is found: (source, filters)
SYNTH_AMBIENT = {
    "ocean": ("anoisesrc=color=brown:amplitude=0.8:sample_rate=44100",
              "volume='0.25+0.75*pow(sin(PI*t/9),4)':eval=frame,lowpass=f=1100"),
    "wind": ("anoisesrc=color=pink:amplitude=0.6:sample_rate=44100",
             "bandpass=f=500:width_type=o:width=2,"
             "volume='0.55+0.3*sin(2*PI*t/23)+0.15*sin(2*PI*t/7.3)':eval=frame,lowpass=f=1800"),
    "rain": ("anoisesrc=color=pink:amplitude=0.5:sample_rate=44100", "highpass=f=400,lowpass=f=7000"),
}
DRONES = {
    "brown": ("anoisesrc=color=brown:amplitude=0.7:sample_rate=44100", "lowpass=f=700"),
    "pink": ("anoisesrc=color=pink:amplitude=0.5:sample_rate=44100", "lowpass=f=3000"),
    "cosmic": ("aevalsrc='0.25*sin(2*PI*55*t)*(0.6+0.4*sin(2*PI*0.05*t))"
               "+0.18*sin(2*PI*82.41*t)*(0.6+0.4*sin(2*PI*0.031*t+1))"
               "+0.12*sin(2*PI*110.3*t)*(0.5+0.5*sin(2*PI*0.023*t+2))"
               "+0.07*sin(2*PI*164.8*t)*(0.5+0.5*sin(2*PI*0.017*t+3))':s=44100",
               "aecho=0.8:0.6:900|1700:0.35|0.25,lowpass=f=600"),
}


def pick_ambient(queries, work, key, amb_dir, used):
    """A sound file for the section (your folder -> Freesound), or the name of a synthetic sound."""
    if amb_dir:
        words = {w for x in queries for w in re.findall(r"[a-z0-9]+", x.lower()) if w not in FILLER}
        for p in sorted(Path(amb_dir).iterdir()):
            if p.suffix.lower() in AUDIO_EXT and p not in used and not blocked(p) and words & set(re.findall(r"[a-z0-9]+", p.stem.lower())):
                META.setdefault(p, {"source": "your own sound", "title": p.name, "credit": ""})
                return p
    if key and "freesound" not in DISABLED:
        for x in queries:
            print(f"    sound: {x}")
        for p in take_turns(("freesound", x, freesound_iter(x, work, key)) for x in queries):
            if p is not None and p not in used and not blocked(p) and duration(p) >= 20:
                return p
    t = " ".join(queries).lower()
    kind = "ocean" if re.search(r"ocean|wave|sea|shore|tide|surf|water", t) else "rain" if "rain" in t else "wind"
    print(f"    sound: synthetic {kind}")
    return kind


# ---------- 5. audio ----------
# Music that would not fit under a calm narration (Freesound names/tags).
MUSIC_BLOCK = re.compile(
    r"\b(voice|vocal|vocals|singing|sing|song|lyrics|speech|talk|crowd|applause|audience|concert|live|party|"
    r"dance|dancing|darbuka|drum|drums|percussion|bendir|beat|beats|edm|dubstep|rock|metal|trap|hip ?hop|"
    r"techno|house|horror|scary|tension|chase|action|epic|glitch|noise|soundcheck|group|band|orchestra|"
    r"cappella|chant|chanting|game|menu|loading|field[- ]recording|street|city)\b", re.I)
MUSIC_STYLES = {        # scale steps (semitones), root note, lead sound
    "hicaz": {"root": 146.83, "scale": [0, 1, 4, 5, 7, 8, 10], "lead": "ney"},
    "lydian": {"root": 110.0, "scale": [0, 2, 4, 6, 7, 9, 11], "lead": "bell"},
    "pentatonic": {"root": 130.81, "scale": [0, 2, 4, 7, 9], "lead": "piano"},
    "dorian": {"root": 146.83, "scale": [0, 2, 3, 5, 7, 9, 10], "lead": "harp"},
}


def music_iter(query, work, key):
    """Freesound music, CC0 or CC BY (credit goes into the credits file)."""
    data = cached_json(work, "https://freesound.org/apiv2/search/text/",
                       {"query": query, "page_size": 40, "token": key,
                        "filter": '(license:"Creative Commons 0" OR license:"Attribution") duration:[60 TO 1200]',
                        "fields": "id,name,tags,previews,username,duration,license"})
    for s_ in data.get("results", []):
        text = s_.get("name", "") + " " + " ".join(s_.get("tags", []))
        if not relevant(query, text, strict=False) or MUSIC_BLOCK.search(text.replace("-", " ").replace("_", " ")):
            continue
        url = (s_.get("previews") or {}).get("preview-hq-mp3")
        if not url:
            continue
        lic = "CC0" if "zero" in s_.get("license", "") else "CC BY - credit required"
        dest = work / "music" / f"fsmusic_{s_['id']}.mp3"
        META[dest] = {"source": f"Freesound ({lic})", "credit": s_.get("username", ""),
                      "title": f"{s_.get('name', '')} (https://freesound.org/s/{s_['id']}/)"}
        yield fetch(url, dest)


def music_calm(p):
    """Even enough for sleep: small loudness range, no sudden swells, no long silences.
    -> (ok, short description)"""
    key = f"MQ|{p}"
    if key not in PROBES:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-t", "240", "-i", str(p), "-af", "ebur128", "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="ignore")
        m = [float(x) for x in re.findall(r"M:\s*(-?[\d.]+)", r.stderr)]
        integ = re.findall(r"I:\s*(-?[\d.]+) LUFS", r.stderr)
        lra = re.findall(r"LRA:\s*([\d.]+) LU", r.stderr)
        if not m or not integ:
            PROBES[key] = [False, "could not measure"]
        else:
            i_, body = float(integ[-1]), m[50:-50] or m
            swell = max(body) - i_
            quiet = sum(1 for x in body if x < i_ - 20) / len(body)
            lr = float(lra[-1]) if lra else 99
            ok = lr <= 7 and swell <= 7 and quiet <= 0.05
            PROBES[key] = [ok, f"range {lr:.1f} LU, swells +{swell:.1f} LU, silent {quiet:.0%}"]
    return tuple(PROBES[key])


def generate_music(style, seconds, seed, dst):
    """An original, even background piece (no copyright at all): a soft pad on the root and fifth and a slow
    melody in the category's scale (Hicaz with a ney-like tone for history, bells for space, piano for nature)."""
    import numpy as np
    import wave
    sr, st = 44100, MUSIC_STYLES[style]
    rng = np.random.default_rng(seed)
    n = int(seconds * sr)
    out = np.zeros(n, np.float32)
    root, sc = st["root"], st["scale"]

    def freq(deg):
        o, k = divmod(deg, len(sc))
        return root * 2 * 2 ** ((sc[k] + 12 * o) / 12)        # melody one octave above the root

    for i0 in range(0, n, sr * 30):                             # pad, in 30 s blocks to save memory
        tt = np.arange(i0, min(n, i0 + sr * 30)) / sr
        pad = (0.16 * np.sin(2 * np.pi * root / 2 * tt) + 0.11 * np.sin(2 * np.pi * root * 0.75 * tt + 1)
               + 0.07 * np.sin(2 * np.pi * root * tt + 2)) * (0.7 + 0.3 * np.sin(2 * np.pi * tt / 23))
        out[i0:i0 + len(tt)] += pad.astype(np.float32)
    t, deg = 3.0, 0
    while t < seconds - 8:
        if rng.random() < 0.3:                                  # rests make it calm
            t += rng.uniform(2, 5)
            continue
        dur = float(rng.choice([2.5, 3.0, 3.5, 4.5, 6.0]))
        deg = int(np.clip(deg + rng.choice([-2, -1, -1, 0, 1, 1, 2]), -2, len(sc) + 3))
        f, i0 = freq(deg), int(t * sr)
        m = int(min(dur + 3, seconds - t) * sr)
        tt = np.arange(m) / sr
        if st["lead"] == "ney":
            vib = 1 + 0.004 * np.sin(2 * np.pi * 5 * tt) * np.clip(tt, 0, 1)
            ph = 2 * np.pi * np.cumsum(f * vib) / sr
            breath = np.convolve(rng.standard_normal(m), np.ones(60) / 60, mode="same")
            tone = np.sin(ph) + 0.22 * np.sin(2 * ph) + 0.07 * np.sin(3 * ph) + 0.25 * breath
            env = np.minimum(1, tt / 0.9) * np.clip((dur + 3 - tt) / 3, 0, 1)
        else:
            decay = {"bell": 4.0, "harp": 3.0}.get(st["lead"], 2.2)
            tone = (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt) * np.exp(-tt * 1.5)
                    + 0.1 * np.sin(6 * np.pi * f * tt) * np.exp(-tt * 3))
            env = (1 - np.exp(-tt / 0.02)) * np.exp(-tt / decay)
        out[i0:i0 + m] += (0.12 * tone * env).astype(np.float32)
        t += dur * rng.uniform(0.85, 1.1)
    out *= 0.8 / max(1e-6, float(np.abs(out).max()))
    raw = dst.with_name(dst.stem + "_dry.wav")
    with wave.open(str(raw), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((out * 32767).astype(np.int16).tobytes())
    run(["ffmpeg", "-y", "-i", str(raw), "-af", "aecho=0.8:0.75:90|180|360|720:0.35|0.28|0.2|0.12,"
         "highpass=f=45,lowpass=f=5000", "-ac", "2", "-c:a", "pcm_s16le", str(dst)])


def build_music_bed(total, a, work, fs_key, seed):
    """Background music for the whole video: your files (--music-dir), else calm Freesound pieces,
    else an original generated piece. Joined with crossfades, gently compressed and kept at an even level.
    -> (wav, files used, note for the report)"""
    if a.music == "none":
        return None, [], "music: off"
    mdir = work / "music"
    mdir.mkdir(exist_ok=True)
    prof = PROFILES[a.category]
    tracks, note = [], ""
    if a.music_dir:
        for f in sorted(Path(a.music_dir).iterdir()):
            if f.suffix.lower() in AUDIO_EXT and not blocked(f):
                META.setdefault(f, {"source": "your own music", "title": f.name, "credit": ""})
                tracks.append(f)
    if not tracks and a.music in ("auto", "freesound") and fs_key and "freesound" not in DISABLED:
        for x in prof["music_queries"]:
            print(f"    music: {x}")
        have = 0.0
        for f in take_turns(("freesound", x, music_iter(x, work, fs_key)) for x in prof["music_queries"]):
            if f is None or f in tracks or blocked(f):
                continue
            ok, why = music_calm(f)
            if not ok:
                print(f"      skip (not calm enough: {why}): {f.name}")
                continue
            tracks.append(f)
            have += duration(f)
            if have >= min(total, 900) or len(tracks) >= 6:
                break
    if not tracks:
        unit = min(total + 10, 360)
        g = mdir / f"generated_{prof['music_style']}_{seed}_{int(unit)}.wav"
        if not g.exists():
            print(f"    music: composing an original {prof['music_style']} piece ({unit:.0f} s)")
            generate_music(prof["music_style"], unit, seed, g)
        META[g] = {"source": "original music generated by this program (no licence needed)", "title": g.name,
                   "credit": ""}
        tracks = [g]
    seq, length = [], 0.0
    while length < total + 10:                                  # repeat the pieces until the video is covered
        for f in tracks:
            seq.append(f)
            length += duration(f) - 4
            if length >= total + 10:
                break
    joined = mdir / "music_joined.wav"
    cmd, graph, prev = ["ffmpeg", "-y"], [], "0:a"
    for f in seq:
        cmd += ["-i", str(f)]
    for i in range(len(seq)):
        graph.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo[m{i}]")
    prev = "m0"
    for i in range(1, len(seq)):
        graph.append(f"[{prev}][m{i}]acrossfade=d=4:c1=qsin:c2=qsin[j{i}]")
        prev = f"j{i}"
    run(cmd + ["-filter_complex", ";".join(graph), "-map", f"[{prev}]", "-t", f"{total:.3f}",
               "-c:a", "pcm_s16le", str(joined)])
    bed = mdir / "music_bed.wav"
    chain = ["highpass=f=40", "acompressor=threshold=-30dB:ratio=2.5:attack=300:release=1500",
             "afade=t=in:d=5", f"afade=t=out:st={max(0.0, total - 8):.3f}:d=8"]
    loudnorm_2pass(joined, bed, chain, a.loudness + a.music_db)
    ok, why = music_calm(bed) if total > 30 else (True, "")
    note = f"music: {len(tracks)} piece(s), {why}" + ("  OK" if ok else "  <- check")
    return bed, tracks, note


def combine_beds(ambient, music, total, work):
    if not (ambient and music):
        return ambient or music
    out = work / "bed_mix.wav"
    run(["ffmpeg", "-y", "-i", str(ambient), "-i", str(music), "-filter_complex",
         "[0:a][1:a]amix=inputs=2:duration=first:normalize=0[a]", "-map", "[a]", "-t", f"{total:.3f}",
         "-c:a", "pcm_s16le", str(out)])
    return out


def measure_lufs(inputs, chain, seconds=None):
    """Integrated loudness, measured with loudnorm (first pass)."""
    cmd = ["ffmpeg", "-hide_banner"] + inputs + (["-t", str(seconds)] if seconds else [])
    r = subprocess.run(cmd + ["-af", ",".join(c for c in chain + ["loudnorm=print_format=json"] if c),
                              "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    found = re.findall(r"\{[^{}]*\}", r.stderr)
    return json.loads(found[-1]) if found else None


def loudnorm_2pass(src, dst, chain, target):
    """Measure first, then normalise: an even volume over the whole video, peaks limited to -3 dBTP."""
    base = f"loudnorm=I={target}:TP=-3:LRA=7"
    m = measure_lufs(["-i", str(src)], chain)
    if m:
        base += (f":measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
                 f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    run(["ffmpeg", "-y", "-i", str(src), "-af", ",".join(chain + [base, "aresample=44100"]), "-ar", "44100",
         "-ac", "2", "-c:a", "pcm_s16le", str(dst)])


def render_ambient(src, length, target, dst):
    """One section of ambience, looped to length and normalised to the target loudness."""
    if isinstance(src, Path):
        inp, chain = ["-stream_loop", "-1", "-i", str(src)], "highpass=f=40"
    else:
        lavfi, chain = SYNTH_AMBIENT[src]
        inp = ["-f", "lavfi", "-i", lavfi]
    chain = f"aresample=44100,{chain},aformat=channel_layouts=stereo,loudnorm=I={target}:TP=-8:LRA=11,aresample=44100"
    run(["ffmpeg", "-y"] + inp + ["-af", chain, "-t", f"{length:.4f}", "-ar", "44100", "-ac", "2",
                                  "-c:a", "pcm_s16le", str(dst)])


def build_ambient_track(parts, work, target, cross=3.0):
    """Join the section ambiences with soft crossfades; total length = sum of section lengths."""
    files = []
    for n, (src, length) in enumerate(parts):
        ext = length + (cross if n < len(parts) - 1 else 0)
        f = work / "ambient" / f"amb_{short_hash(src, ext, target)}.wav"
        f.parent.mkdir(exist_ok=True)
        if not f.exists():
            render_ambient(src, ext, target, f)
        files.append(f)
    total = sum(l for _, l in parts)
    out = work / "ambient_track.wav"
    graph, prev = [], "0:a"
    for i in range(1, len(files)):
        graph.append(f"[{prev}][{i}:a]acrossfade=d={cross}:c1=qsin:c2=qsin[c{i}]")
        prev = f"c{i}"
    graph.append(f"[{prev}]afade=t=in:d=4,afade=t=out:st={max(0.0, total - 6):.3f}:d=6[a]")
    cmd = ["ffmpeg", "-y"]
    for f in files:
        cmd += ["-i", str(f)]
    run(cmd + ["-filter_complex", ";".join(graph), "-map", "[a]", "-t", f"{total:.4f}",
               "-c:a", "pcm_s16le", str(out)])
    return out


def drone_source(kind, target):
    """FFmpeg input + filters for a drone at the target loudness (gain measured on 60 s once)."""
    lavfi, chain = DRONES[kind]
    inp = ["-f", "lavfi", "-i", lavfi]
    m = measure_lufs(inp, [chain], 60)
    gain = target - float(m["input_i"]) if m and m["input_i"] not in ("-inf", "inf") else 0
    return inp, f"aresample=44100,{chain},aformat=channel_layouts=stereo,volume={gain:.2f}dB"


def mix_layers(voice, ambient, drone, total, dst):
    """Voice in front, ambience and drone under it, a limiter catches any peak."""
    inputs, labels, graph = ["-i", str(voice)], ["[0:a]"], []
    if ambient:
        inputs += ["-i", str(ambient)]
        labels.append(f"[{len(labels)}:a]")
    if drone:
        inp, chain = drone
        inputs += inp
        graph.append(f"[{len(labels)}:a]{chain},afade=t=in:d=4,afade=t=out:st={max(0.0, total - 6):.3f}:d=6[dr]")
        labels.append("[dr]")
    graph.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:normalize=0,"
                 "alimiter=limit=0.89:level=disabled[a]")
    run(["ffmpeg", "-y"] + inputs + ["-filter_complex", ";".join(graph), "-map", "[a]", "-t", f"{total:.4f}",
                                     "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", str(dst)])
