"""
Text in -> finished, shareable sleep video out.

  1. Splits your script into sections and reads the tags in each section header.
  2. Voice-over for every section (edge-tts, free) with real silences:
       "..." -> --ellipsis-pause seconds, end of paragraph -> --para-pause seconds.
  3. Footage from free sources. Resolution is checked BEFORE downloading:
       videos : at least 1920x1080 and 16:9 only
       stills : 16:9 crop at least --min-img-width wide, slow zoom
     Footage brighter than --max-brightness is skipped (dark, calm look).
  4. Sound: voice in front + calm background music (checked for even loudness; original music is
     generated when no suitable free piece is found). Optional nature sounds (--ambient-db) and noise (--drone).
  5. One MP4 with soft crossfades, plus a credits file. --extend 3 also writes a 3-hour version
     (the visuals and ambience keep looping quietly after the narration).

Script format (one header per section, ** and markdown escapes are fine):
  [SECTION 1: WELCOME | video_queries: starry night sky, calm ocean night | ambient_audio: ocean waves, night wind]
  Text above the first header is ignored. Lines fully in (parentheses) are not read aloud.
  Without video_queries the search terms are worked out from the text (space/nature words, EN+TR).

Free sources (all optional except NASA, which needs no key):
  commons   Wikimedia Commons videos (PD / CC0 / CC BY only)     no key
  images    NASA stills, only when videos are not enough         no key
  pexels    Pexels videos       PEXELS_API_KEY     https://www.pexels.com/api/
  pixabay   Pixabay videos      PIXABAY_API_KEY    https://pixabay.com/api/docs/
  nasa      NASA videos (off by default: often text on screen)  no key
  ambience  Freesound CC0 sounds  FREESOUND_API_KEY  https://freesound.org/apiv2/apply/
            (no key -> synthetic ocean / wind / rain, or your own files with --ambient-dir)

Examples:
  python make_video.py --script metin.txt --plan-only
  python make_video.py --script metin.txt --sections 1 --out test.mp4
  python make_video.py --script metin.txt --out final.mp4 --extend 3
"""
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

from uretici.ortak import *  # noqa: F401,F403  (make_video.X keeps working)
from uretici.metin import *  # noqa: F401,F403  (make_video.X keeps working)
from uretici.ses import *  # noqa: F401,F403  (make_video.X keeps working)
from uretici.analiz import *  # noqa: F401,F403  (make_video.X keeps working)
from uretici.kaynaklar import *  # noqa: F401,F403  (make_video.X keeps working)
from uretici.toplama import *  # noqa: F401,F403  (make_video.X keeps working)
from uretici.muzik import *  # noqa: F401,F403  (make_video.X keeps working)
from uretici.montaj import *  # noqa: F401,F403  (make_video.X keeps working)
from uretici.ortak import (KEEP_FILES, disk_free_gb, write_safely, keep_awake, STILL_SECS, APPROVED, ARCHIVE, FALLBACK_QUERIES, GPU, HERE, IMG_EXT, LIBRARY, META, POOL_LOG, PRE_LEN, PROBES, PROBE_FILE, REJECTED, TIMES, USED_BEFORE, VIDEOS, VIDEO_EXT, blocked, clip_id, duration, load_blocklist, memory_check, run, save_json, save_probes, short_hash, tick, time_report, write_list)
from uretici.metin import (AVOID, AVOID_ALWAYS, BLOCK, COLLAGE, LOOK, PROFILES, RULES, SETTINGS, SOUND_BLOCK, auto_ambient, compile_block, detect_category, parse_script, section_style)
from uretici.ses import (LEXICON_HEADER, PARA_START, _WHISPER, check_voice, estimate_minutes, load_lexicon, synth_section, voice_chain)
from uretici.analiz import (MODERN_OBJECTS, OBJECTS, Objects, Quality, STYLE, Style, VEHICLES, clip_length, object_names)
from uretici.kaynaklar import (meta_from_cache, previously_used, record_video, save_to_library)
from uretici.toplama import (gather_clips, local_clips)
from uretici.muzik import (build_ambient_track, build_music_bed, combine_beds, drone_source, loudnorm_2pass, mix_layers, pick_ambient)
from uretici.montaj import (MARK_SECS, PER_CLIP, ban_clips, best_offset, build_section, cleanup, extend_video, final_check, match_paragraphs, plan_matched, plan_section)

REVIEW = None           # onayli_video.py puts its approval page here; None = fully automatic
PARA_CHOICE = {}        # section id -> {clip id: paragraph index} chosen under a paragraph on the approval page


LEGACY = {}             # old saved files keyed by section number: number -> content key of that section


def choice_for(saved, d):
    """The saved clip ids of a section (secim.json): by the section's id. An old file keyed by numbers is
    moved over only when that number had the same content - a removed or inserted section never gets the
    clips of another one. -> list, or None when there is no choice for this section."""
    sid = d["s"]["id"]
    if sid in saved:
        return saved[sid]
    for n, key in LEGACY.items():
        if key == d.get("rkey") and n in saved:
            saved[sid] = saved.pop(n)
            saved.setdefault("_keys", {})[sid] = key
            return saved[sid]
    return None


def remember_choice(saved, secs):
    """secim.json: this run's sections by id, with their content key (to notice a change later)."""
    for d in secs:
        choice_for(saved, d)                        # (moves an old numbered entry first)
        saved[d["s"]["id"]] = [clip_id(c) for c in d["clips"]]
        saved.setdefault("_keys", {})[d["s"]["id"]] = d.get("rkey", "")


def pid_alive(pid):
    """Is this process still running? (tasklist: os.kill would END the process on Windows)"""
    r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"], capture_output=True, text=True)
    return f'"{pid}"' in r.stdout


def other_runs(work):
    """Other runs of this program that use the same work folder right now (their 'running' marks)."""
    found = []
    for f in work.glob("calisiyor_*.txt"):
        pid = f.stem.split("_")[-1]
        if pid.isdigit() and int(pid) != os.getpid() and pid_alive(int(pid)):
            found.append(f.read_text(encoding="utf-8", errors="ignore").strip() or pid)
        elif pid.isdigit() and int(pid) != os.getpid():
            f.unlink(missing_ok=True)               # left behind by a run that was closed
    return found


def pick_sections(sections, spec):
    if not spec:
        return sections
    pick = set()
    for part in spec.split(","):
        lo, _, hi = part.strip().partition("-")
        pick |= set(range(int(lo), int(hi or lo) + 1))
    return [s for s in sections if s["num"] in pick]


def self_test():
    """The filters must catch known examples; stop before a long run if one of them is broken."""
    checks = [(BLOCK, "NASA interview"), (SOUND_BLOCK, "city traffic"), (COLLAGE, "in the image at left"),
              (AVOID, "halloween zombie")]
    broken = [rx.pattern[:40] for rx, sample in checks if not rx.search(sample)]
    if broken or any(chr(8) in rx.pattern for rx, _ in checks):
        sys.exit(f"Internal check failed, a filter does not work: {broken}. Please report this.")


def apply_settings(a, sections):
    """Fill the settings in this order: command line > [SETTINGS] line in the script > category preset."""
    explicit = {x.split("=")[0].lstrip("-").replace("-", "_") for x in sys.argv[1:] if x.startswith("--")}
    if "no_dim" in explicit:
        explicit.add("dim")
    if not a.category:
        a.category = SETTINGS.get("category") if SETTINGS.get("category") in PROFILES else None
    how = "chosen" if a.category else "detected"
    if not a.category:
        a.category, scores = detect_category(sections)
    prof = PROFILES[a.category]
    BLOCK.rx = compile_block(prof["allow"])
    # what must not be seen: preset, then [SETTINGS | forbid: ... | allow: ... | people: none/crowd/allow]
    base = {"vehicles": VEHICLES, "modern": MODERN_OBJECTS, "none": []}[prof.get("objects", "vehicles")]
    RULES["forbid"] = (set(base) | set(object_names(SETTINGS.get("forbid")))) - set(object_names(SETTINGS.get("allow")))
    people = str(SETTINGS.get("people", prof.get("people", "none"))).lower()
    allow_words = [x.strip().lower() for x in str(SETTINGS.get("allow", "")).split(",")]
    if any(w in ("person", "people", "insan", "kalabalık", "crowd") for w in allow_words):
        people = "allow"
    RULES["people"] = {"yok": "none", "hayır": "none", "izin": "allow", "evet": "allow"}.get(people, people)
    if RULES["people"] not in ("none", "crowd", "allow"):
        RULES["people"] = "none"
    people_words = set(AVOID_ALWAYS[:20])           # face, woman, man, people ... (the rest is horror)
    tag_avoid = [w for w in AVOID_ALWAYS if RULES["people"] != "allow" or w not in people_words] + prof["avoid"]
    AVOID.rx = re.compile(r"\b(" + "|".join(tag_avoid) + r")\b", re.I)
    # how pictures should / should not look: preset + [SETTINGS | look: ... | not_look: ...]
    split = lambda v: [x.strip() for x in str(v or "").split(",") if x.strip()]
    LOOK["good"] = split(SETTINGS.get("look")) or list(prof["clip_good"])
    LOOK["bad"] = list(prof["clip_bad"]) + split(SETTINGS.get("not_look"))
    values = {k: v for k, v in prof.items()
              if k not in ("ambient", "allow", "avoid", "music_queries", "music_style", "clip_good", "clip_bad",
                           "objects", "people")}
    values.update({k: v for k, v in SETTINGS.items()
                   if k not in ("category", "look", "not_look", "forbid", "allow", "people")})
    for key, val in values.items():
        if key in explicit or not hasattr(a, key):
            continue
        cur = getattr(a, key)
        if isinstance(cur, bool) or isinstance(val, bool):
            val = val if isinstance(val, bool) else str(val).lower() in ("1", "true", "yes", "evet", "on")
        elif isinstance(cur, (int, float)) and not isinstance(val, (int, float)):
            val = type(cur)(float(val))
        elif cur is None:
            try:
                val = float(val)
            except (TypeError, ValueError):
                pass
        setattr(a, key, val)
    if a.tts == "auto":
        a.tts = "azure" if os.environ.get("AZURE_SPEECH_KEY") and os.environ.get("AZURE_SPEECH_REGION") else "edge"
    a.edge_lead_in = a.lead_in                      # used again if Azure stops working (ses.switch_to_edge)
    if a.tts in ("azure", "yerel"):
        a.lead_in = ""                              # Azure is told the language (SSML), the local model too
    if a.tts == "yerel" and "music_db" not in explicit:
        a.music_db -= 8                             # your voice: music 24 dB under it (27 dB was lowered on 25 Oct
        #   for Firavun; on 5 Nov the user could hardly hear it -> 21 dB; on 13 Nov 'a bit quieter' -> 24 dB)
    if not a.work:
        a.work = str(Path(a.script).resolve().parent / "work")
    print(f"Category: {a.category} ({how})   voice engine: {a.tts}   voice: {a.voice}")
    print(f"  not allowed on screen: {', '.join(sorted(RULES['forbid'])) or 'nothing'}; people: {RULES['people']}")
    if SETTINGS.get("look") or SETTINGS.get("not_look"):
        print(f"  wanted look: {', '.join(LOOK['good'][:4])} ...  |  not: {', '.join(LOOK['bad'][-3:])}")
    if a.tts == "edge":
        print("Note: edge-tts is free but not cleared for commercial use. For YouTube monetisation set "
              "AZURE_SPEECH_KEY and AZURE_SPEECH_REGION (free F0 tier) to use Azure with the same voice.")


def write_description(out, sections, credit_lines):
    """<video>_youtube_aciklama.txt: chapter times from the voice of each section (the video is exactly as
    long as the voice), chapter names from 'chapter:' in the section line, and the sources."""
    wavs = [out.parent / "ses" / f"bolum_{s['num']:02d}.wav" for s in sections]
    if not all(w.exists() for w in wavs):
        return
    rows, t = [], 0.0
    for s, w in zip(sections, wavs):
        sec = int(t)
        stamp = f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if t >= 3600 else f"{sec // 60}:{sec % 60:02d}"
        rows.append(f"{stamp} {s.get('chapter') or s['title']}")
        t += duration(w)
    # YouTube allows 5000 characters: only CC BY needs a credit line; Pixabay, CC0 and public domain
    # need none and are left out (the full list stays in <video>_credits.txt)
    must = []
    for ln in credit_lines:
        m = re.match(r"- (.+?) \((CC BY[^)]*?)(?: - credit required)?\): (.+?) \((https?://\S+?)\)(?:\s+- by/credit: (.+))?$", ln)
        if m:
            site, lic, title, url, who = m.groups()
            title = re.sub(r"^File:|\.(jpe?g|png|tiff?|webm|ogv|mp4)$", "", title, flags=re.I).strip()
            must.append(f"• {title} - {re.sub(r' \(https?://\S+\)', '', who or site)}, {lic} "
                        f"({url.replace('https://', '')})")
    lines = ["Kaynaklar:", *must] if must else []      # only what a licence requires, nothing extra
    path = out.with_name(out.stem + "_youtube_aciklama.txt")
    path.write_text("\n".join([
        "BÖLÜMLER - YouTube açıklamasına olduğu gibi yapıştır (montaj her seferinde günceller)",
        "", *rows, "", "", "KAYNAKLAR - açıklamanın sonuna yapıştır (lisans gereği)", "", *lines, ""]),
        encoding="utf-8")
    size = len("\n".join(rows + lines))
    print(f"  YouTube description (chapters + sources, {size} characters): {path}"
          + ("  <- long: YouTube allows 5000 in all" if size > 3500 else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--script", required=True, help="narration .txt (UTF-8)")
    ap.add_argument("--category", choices=sorted(PROFILES),
                    help="preset for search terms, brightness, sources (default: [SETTINGS] line or detected from the text)")
    ap.add_argument("--out", help="output video (default: <script name>.mp4)")
    g = ap.add_argument_group("voice")
    g.add_argument("--tts", default="auto", choices=["auto", "edge", "azure", "yerel"],
                   help="voice engine: azure (free F0 tier, commercial use OK) when AZURE_SPEECH_KEY is set, else edge")
    g.add_argument("--voice-lang", default="tr-TR", help="language the voice must speak (Azure SSML)")
    g.add_argument("--voice", default="it-IT-GiuseppeMultilingualNeural",
                   help="edge-tts voice; multilingual voices read Turkish too (other: tr-TR-AhmetNeural)")
    g.add_argument("--rate", default="-4%", help='speed; write it with "=", e.g. --rate=-4%% (= 0.96x)')
    g.add_argument("--pitch", default="-2Hz", help='pitch; lower = deeper, e.g. --pitch=-5Hz')
    g.add_argument("--ellipsis-pause", type=float, default=1.2, help='silence for every "..." (0 = let the voice decide)')
    g.add_argument("--para-pause", type=float, default=2.5, help="silence after every paragraph")
    g.add_argument("--pause", type=float, default=3.0, help="silence after every section")
    g.add_argument("--deeper", type=float, default=0.0, help="extra pitch shift down in %% (0 = off)")
    g.add_argument("--loudness", type=float, default=-18.0,
                   help="voice loudness in LUFS (more negative = quieter); -18: calm but heard at normal volume (YouTube does not raise quiet videos)")
    g.add_argument("--raw-voice", action="store_true", help="skip the warm/soft voice processing")
    g = ap.add_argument_group("sound layers")
    g.add_argument("--music", default="auto", choices=["auto", "freesound", "generated", "none"],
                   help="background music: auto = --music-dir, else calm Freesound music, else an original generated piece")
    g.add_argument("--music-dir", help="folder with your own music (e.g. from Pixabay Music); used first")
    g.add_argument("--music-db", type=float, default=-16.0, help="music level relative to the voice (-16 dB ~ 15%%)")
    g.add_argument("--ambient-db", type=float, default=0.0,
                   help="nature/ambience sounds per section, level relative to the voice, e.g. -14 (0 = off)")
    g.add_argument("--ambient-dir", help="folder with your own ambience files (matched by words in file names)")
    g.add_argument("--drone", default="none", choices=["brown", "pink", "cosmic", "none"], help="deep noise layer (off by default)")
    g.add_argument("--drone-db", type=float, default=-18.0, help="drone level relative to the voice (-18 dB ~ 12%%)")
    g = ap.add_argument_group("footage")
    g.add_argument("--source", default="pixabay,pexels,images",
                   help="comma list: commons,pixabay,pexels,nasa (videos) and images (stills, used last)")
    g.add_argument("--query", default=FALLBACK_QUERIES, help="fallback search terms when a section finds too little")
    g.add_argument("--min-width", type=int, default=1920, help="videos: minimum width (1920 = Full HD)")
    g.add_argument("--preview-first", action="store_true",
                   help="(approval mode) download small copies of the candidates; 4K only for the clips you choose")
    g.add_argument("--no-best-part", dest="best_part", action="store_false",
                   help="use every clip from the start of its usable part (not the part that fits the look best)")
    g.add_argument("--stage", default="all", choices=["all", "voice", "footage", "music", "assemble"],
                   help="run one part only: voice (ses/ folder), footage (clips chosen and saved), "
                        "music (muzik/ folder), assemble (video from the saved voice, clips and music)")
    g.add_argument("--keep-work", dest="cleanup", action="store_false",
                   help="do not delete the in-between files in the work folder after the video is finished")
    # the graphics card is off by default: this RX 7700 XT's driver stopped responding several times under
    # load (video encoding and the check models) - see the 12 Oct 2026 crash reports
    g.add_argument("--gpu", dest="gpu", action="store_true", default=False,
                   help="use the graphics card (AMD encoder, DirectML models): faster, only if the driver is stable")
    g.add_argument("--no-gpu", dest="gpu", action="store_false",
                   help="do not use the graphics card (the default)")
    g.add_argument("--choose", type=float, default=2.5,
                   help="look at this many times the footage a section needs and keep the best (1 = first found)")
    g.add_argument("--mix-stills", action="store_true",
                   help="use photos (e.g. NASA) together with videos instead of only when videos run out")
    g.add_argument("--prefer-width", type=int, default=1920,
                   help="videos of at least this width are used first (1920 = Full HD, what the video is made in)")
    g.add_argument("--min-img-width", type=int, default=3840, help="stills: minimum width of the 16:9 crop (3840 = 4K)")
    g.add_argument("--img-aspect", type=float, default=1.6,
                   help="stills: narrowest accepted width/height (1.6 = at most ~10%% cut away; 1.5 allows 3:2)")
    g.add_argument("--min-img-bytes", type=float, default=0.15,
                   help="stills: minimum file bytes per pixel (lower = heavily compressed, blurry)")
    g.add_argument("--strict-169", action="store_true", help="stills must already be 16:9 as well")
    g.add_argument("--max-brightness", type=float, default=60,
                   help="skip footage whose average brightness is above this (0-255, 0 = off)")
    g.add_argument("--no-object-check", dest="object_check", action="store_false",
                   help="do not look for cars, planes, phones, crowds ... in the pictures")
    g.add_argument("--min-highlights", type=float, default=0,
                   help="skip nearly black/empty footage whose brightest 10%% stays below this (0 = off)")
    g.add_argument("--max-stills", type=int, default=0,
                   help="at most this many paintings/photos per section (0 = no limit)")
    g.add_argument("--style-min", type=float, default=0.35,
                   help="picture-style check (CLIP): minimum share of 'fits the category' (0 = off)")
    g.add_argument("--painting-brightness", type=float, default=0,
                   help="brightness limit for Commons paintings (0 = same as --max-brightness)")
    g.add_argument("--min-painting-width", type=int, default=2400,
                   help="Commons paintings/photos: minimum width of the 16:9 crop")
    g.add_argument("--max-blur", type=float, default=5.6,
                   help="skip blurry/upscaled videos (FFmpeg blurdetect at 1080p; sharp is about 3.5-4.5; 0 = off)")
    g.add_argument("--max-highlights", type=float, default=105,
                   help="skip footage whose brightest 10%% is above this (bright sky/moon/foam; 0 = off)")
    g.add_argument("--ocr-frames", type=int, default=8,
                   help="frames per clip checked for text/logos with OCR; a clip with text is skipped (0 = off)")
    g.add_argument("--clips-dir", help="use your own clips/stills (matched by words in the file names)")
    g.add_argument("--library", action="store_true",
                   help="save the clips of the finished video to kutuphane/<category>/ (used first next time; "
                        "onayli_video.py does this with the clips you approved)")
    g = ap.add_argument_group("video")
    g.add_argument("--max-clip", type=float, default=0,
                   help="max seconds of one clip in a row (0 = automatic: 15 s, 25 s for videos over 15 minutes)")
    g.add_argument("--xfade", type=float, default=1.5, help="crossfade seconds between clips (0 = hard cuts)")
    g.add_argument("--ses-hazir", dest="ses_hazir", default=None, help="video folder whose finished voice-over (ses/bolum_NN.wav) is used as it is: nothing is read again (re-edit)")
    g.add_argument("--kurgu", default="", help="remotion = 2.5D depth motion on stills, dust/vignette layer, light leaks between facts (uretici/kurgu.py); also [SETTINGS | kurgu: remotion]")
    g.add_argument("--no-dim", dest="dim", action="store_false", help="do not darken the footage")
    g.add_argument("--crf", type=int, default=20, help="video quality (lower = better, bigger file)")
    g.add_argument("--bitrate", default="8M",
                   help="finished video: about this many bits per second (YouTube advises 8M for 1080p; "
                        "30 min = about 1.8 GB)")
    g.add_argument("--preset", default="medium", help="x264 preset (veryfast = quicker, slow = smaller)")
    g.add_argument("--extend", type=float, help="also write a long version of this many hours, e.g. 3 or 8")
    g.add_argument("--no-final-check", dest="final_check", action="store_false",
                   help="skip checking the finished video (text/logos, brightness, black frames, sound)")
    g.add_argument("--qc-rounds", type=int, default=2,
                   help="how many times clips found bad in the final check are replaced and the video rebuilt")
    g.add_argument("--lead-in", default="Ve şimdi,",
                   help="said before every paragraph and cut away: keeps a multilingual voice in Turkish ('' = off)")
    g.add_argument("--lexicon", default=str(HERE / "telaffuz.txt"), help="pronunciation dictionary: 'word = spelling for the voice'")
    g.add_argument("--check-voice", action="store_true",
                   help="only check the pronunciation: Whisper listens and reports words said badly")
    g.add_argument("--fix-voice", action="store_true",
                   help="like --check-voice, and also try other spellings and save working ones to the dictionary")
    g.add_argument("--whisper-model", default="small", help="Whisper model for the check (small, medium)")
    g.add_argument("--voice-retakes", type=int, default=2,
                   help="a paragraph with wrong words is recorded again up to this many times (best take is kept)")
    g.add_argument("--no-voice-check", dest="voice_check", action="store_false",
                   help="skip the automatic pronunciation check before building")
    ap.add_argument("--sections", help="only build these sections, e.g. 1 or 1-3 or 2,5 (for testing)")
    ap.add_argument("--plan-only", action="store_true", help="only show the sections, search terms and timing")
    ap.add_argument("--work", help="temp/cache folder (default: 'work' next to the script)")
    ap.add_argument("--blocklist", default=str(HERE / "blocklist.txt"),
                    help="file with names of footage/sounds never to use, one per line (e.g. PIA20695)")
    a = ap.parse_args()
    keep_awake()                                    # no sleep while a video is being made

    load_blocklist(a.blocklist)
    all_sections = parse_script(a.script)
    sections = pick_sections(all_sections, a.sections)
    if not sections:
        sys.exit("No text found in the script.")
    apply_settings(a, all_sections)
    GPU[0] = a.gpu
    long_video = sum(estimate_minutes(x, a) for x in all_sections) > 15
    if not a.max_clip:                              # long sleep videos: longer shots, half as many clips
        a.max_clip = 25.0 if long_video else 15.0
    STILL_SECS[0] = 12.0 if long_video else 8.0     # and photos stay longer
    self_test()
    if not a.plan_only:
        memory_check()
    for s in sections:
        if not s["ambient"]:
            s["ambient"] = auto_ambient(s["queries"] + [s["text"]], PROFILES[a.category]["ambient"])
    fallback = [x.strip() for x in a.query.split(",") if x.strip()]

    if a.plan_only:
        total = 0
        for s in sections:
            mins = estimate_minutes(s, a)
            total += mins
            start = " ".join(s["text"].split()[:10])
            print(f"{s['num']:2d}. {s['title']}  ({len(s['text'].split())} words, ~{mins:.1f} min)  \"{start} ...\"\n"
                  f"      video -> {', '.join(s['queries']) or '(fallback) ' + ', '.join(fallback)}"
                  f"{'   [auto]' if s['auto'] else ''}\n      sound -> {', '.join(s['ambient'])}"
                  + (f"\n      look  -> {', '.join(s['look'])}" if s.get("look") else ""))
        print(f"\nEstimated length: ~{total:.0f} min")
        return

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"{tool} not found. Install FFmpeg first.")
    if not Path(a.lexicon).exists():
        Path(a.lexicon).write_text(LEXICON_HEADER, encoding="utf-8")
    lex = load_lexicon(a.lexicon)
    (Path(a.work) / "voice").mkdir(parents=True, exist_ok=True)
    if a.check_voice or a.fix_voice:
        check_voice(sections, Path(a.work), a, lex, a.fix_voice)
        return
    proj_file = (Path(a.out).parent if a.out else VIDEOS / Path(a.script).stem) / "proje.json"
    proj = json.loads(proj_file.read_text(encoding="utf-8")) if proj_file.exists() else {}
    proj_file.parent.mkdir(parents=True, exist_ok=True)
    a.report_dir = str(proj_file.parent)            # telaffuz_raporu.txt goes into the video folder
    if a.stage != "voice" and proj.get("ses_motoru") == "edge" and a.tts == "azure":
        a.tts, a.lead_in = "edge", a.edge_lead_in   # this video was voiced with edge-tts (Azure was not available)
        print("Voice engine: edge-tts (this video's voice was made with it)")
    if a.stage in ("footage", "music") or (a.stage == "assemble" and "ses" in proj.get("asamalar", {})):
        a.voice_check = False
    voice_job = {}
    if a.voice_check:
        try:
            import faster_whisper  # noqa: F401
            _t = time.time()
            for s in sections:                          # first takes: every section's length is known now
                PRE_LEN[s["num"]] = synth_section(s["num"], s["text"], Path(a.work), a, lex)[1]
            tick("1 seslendirme", _t)
            print("Checking the pronunciation (Whisper) in the background - the footage search starts now ...")

            def _voice_check():
                t0 = time.time()
                try:
                    check_voice(sections, Path(a.work), a, lex, True)
                except Exception as e:
                    voice_job["error"] = e
                voice_job["secs"] = time.time() - t0
                _WHISPER.clear()                        # free its memory
                import gc
                gc.collect()

            voice_job["thread"] = threading.Thread(target=_voice_check, daemon=True)
            voice_job["thread"].start()
        except ImportError:
            print("Note: faster-whisper is not installed, pronunciation is not checked.")
    keys = {"pexels": os.environ.get("PEXELS_API_KEY", "").strip(),
            "pixabay": os.environ.get("PIXABAY_API_KEY", "").strip()}
    fs_key = os.environ.get("FREESOUND_API_KEY", "").strip()
    sources = [x.strip() for x in a.source.split(",") if x.strip()]
    for s in [s for s in sources if s in keys and not keys[s]]:
        if not a.clips_dir:
            print(f"Note: {s.upper()}_API_KEY is not set, skipping {s}.")
        sources.remove(s)
    if not a.clips_dir:
        if not sources:
            sys.exit("No footage source left. Set an API key, use --source images,nasa or --clips-dir.")
        print("Footage sources:", ", ".join(sources))
    use_ambient = a.ambient_db < 0
    if use_ambient and not fs_key and not a.ambient_dir:
        print("Note: FREESOUND_API_KEY is not set, using synthetic ambience (ocean / wind / rain).")

    if a.ocr_frames:
        try:
            import rapidocr_onnxruntime  # noqa: F401
        except ImportError:
            print("Note: rapidocr-onnxruntime is not installed, clips are not checked for text "
                  "(pip install rapidocr-onnxruntime).")
            a.ocr_frames = 0
    if a.object_check:
        try:
            OBJECTS.append(Objects())
        except Exception as e:
            print(f"Note: object check is off ({str(e)[:120]})")
    if a.style_min:
        try:
            STYLE.append(Style())
        except Exception as e:
            print(f"Note: picture-style check is off ({str(e)[:120]})")
            a.style_min = 0
    q = Quality(a)
    work = Path(a.work)
    (work / "footage").mkdir(parents=True, exist_ok=True)
    probe_file = work / "probe_cache.json"
    PROBE_FILE[0] = probe_file
    mark = work / f"calisiyor_{os.getpid()}.txt"     # "this run is using the work folder"
    mark.write_text(f"{Path(a.script).name} ({a.stage})", encoding="utf-8")
    import atexit
    atexit.register(lambda: mark.unlink(missing_ok=True))
    if probe_file.exists():
        try:
            PROBES.update(json.loads(probe_file.read_text(encoding="utf-8")))
        except ValueError:                          # a damaged cache only costs time: start a new one
            print("Note: work/probe_cache.json was damaged - starting a new one")
    if a.out:
        out = Path(a.out)
    else:                                           # every video gets its own folder
        stem = Path(a.script).stem
        out = VIDEOS / stem / f"{stem}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not a.out and Path(a.script).resolve() != (out.parent / "metin.txt").resolve():
        shutil.copy2(a.script, out.parent / "metin.txt")
    arch_file, rej_file, resume_file = work / "arsiv.json", work / "rejected.json", out.parent / "bolumler.json"
    if arch_file.exists():
        ARCHIVE.update(json.loads(arch_file.read_text(encoding="utf-8")))
    if rej_file.exists():
        REJECTED.update(json.loads(rej_file.read_text(encoding="utf-8")))
    USED_BEFORE.update(cid for cid, e in ARCHIVE.items() if any(v != out.stem for v in e.get("videos", [])))
    RESUME = json.loads(resume_file.read_text(encoding="utf-8")) if resume_file.exists() else {}
    LEGACY.update({k: v.get("key") for k, v in RESUME.items() if k.isdigit() and isinstance(v, dict)})

    durs, quality_log, section_notes, clip_text = {}, [], [], {}

    def project_note(stage, **info):
        """proje.json in the video folder: which parts are done (and when), section lengths, notes."""
        data = json.loads(proj_file.read_text(encoding="utf-8")) if proj_file.exists() else {}
        data.setdefault("asamalar", {})[stage] = time.strftime("%Y-%m-%d %H:%M")
        data["metin"] = Path(a.script).name
        if "klipler" in info:                       # chosen in groups (--sections): keep the others
            info["klipler"] = {**data.get("klipler", {}), **info["klipler"]}
        data.update(info)
        save_json(proj_file, data)

    def find_clip(cid):
        """The file of a saved clip id (the full-size one, not a preview copy)."""
        hits = [f for d in (work / "footage", LIBRARY / a.category) if d.exists()
                for pat in (cid + "_*", cid + ".*") for f in d.glob(pat) if not f.name.endswith(".part")]
        full = [f for f in hits if "_preview" not in f.name]
        prev = next((f for f in hits if "_preview" in f.name), None)
        if prev and not full and prev in PREVIEW_OF:  # a small copy whose full-size link is known (any site)
            info = PREVIEW_OF[prev]
            print(f"  {cid}: downloading the full-size part behind its small copy")
            got = fetch_part(info["url"], info["dest"], duration(prev))
            if got and got.exists():
                META.setdefault(got, dict(META.get(prev, {})))
                return got
        if hits and not full and cid.startswith("pixabay_"):
            # only the small copy of the approval page is here (its 4K link was lost, e.g. after a restart):
            # fetch the full-size file now - a preview in the video is about 1000 px wide
            if not cache_info:
                cache_info.update(meta_from_cache(work) or {"": {}})
            url, w = (cache_info.get(cid, {}).get("full") or ["", 0])
            if url and w:
                print(f"  {cid}: only the small preview was here - downloading the full-size file ({w} px)")
                prev = next((f for f in hits if "_preview" in f.name), None)
                got = fetch_part(url, work / "footage" / f"{cid}_{w}.mp4", duration(prev) if prev else 0)
                if got and got.exists():
                    return got
            print(f"  WARNING: {cid} is used in its small preview size (no full-size link found)")
        return max(full or hits, key=lambda f: f.stat().st_size) if hits else None

    cache_info = {}

    def pre_check(files):
        """Before anything is cut: the chosen clips' own tags/titles (stock sites say 'satellite', 'pier',
        'cabin' ...) and the objects seen in them. A clip that fails is taken out now, not after a 15-minute
        final check. -> {clip: reason}"""
        if not cache_info:
            cache_info.update(meta_from_cache(work) or {"": {}})
        bad = {}
        for c in files:
            if c in TRUSTED or blocked(c):
                continue
            info = dict(cache_info.get(clip_id(c), {}), **META.get(c, {}))
            stock = c.name.startswith(("pixabay_", "pexels_"))
            # stock videos: the uploader's tags; Commons / NASA: the title only (long descriptions mention
            # all kinds of things that are not in the picture)
            text = (info.get("tags", "") if stock else re.sub(r"\(https?://\S+\)", "", info.get("title", "")))
            text = text.replace("-", " ").replace("_", " ")
            m = AVOID.search(text) or (None if stock else BLOCK.search(text))
            if m:
                bad[c] = f"its tags/title say '{m.group(0)}'"
                continue
            if OBJECTS:
                key = f"O|{short_hash(*sorted(RULES['forbid']), RULES['people'])}|{c}"
                if key not in PROBES:
                    PROBES[key] = ""
                    still = c.suffix.lower() in IMG_EXT
                    span = 0 if still else min(duration(c), PER_CLIP.get(clip_id(c)) or a.max_clip)
                    frames_ = clip_frames(c, CLIP_START.get(c, 0.0), span, SHARED_N[0], work)
                    for f in frames_[::max(1, len(frames_) // 4)][:4]:
                        why = forbidden_objects(f, a.category)
                        if why:
                            PROBES[key] = why
                            break
                if PROBES[key]:
                    bad[c] = f"shows: {PROBES[key]}"
                    continue
            if STYLE:                               # buildings, city lights, collage, fantasy (CLIP)
                key = f"K2|{a.category}|{RULES['people']}|{CONCEPT_MIN}|{c}"
                if key not in PROBES:
                    PROBES[key] = ""
                    still = c.suffix.lower() in IMG_EXT
                    span = 0 if still else min(duration(c), PER_CLIP.get(clip_id(c)) or a.max_clip)
                    for f in clip_frames(c, CLIP_START.get(c, 0.0), span, SHARED_N[0], work)[::2][:4]:
                        why = forbidden_concept(f, a.category, c.name.startswith("ai_"))
                        if why:
                            PROBES[key] = why
                            break
                if PROBES[key]:
                    bad[c] = PROBES[key]
                    continue
            if c.suffix.lower() not in IMG_EXT:
                jump = turns_bright(c)
                if jump:
                    bad[c] = f"turns bright (usually {jump[0]:.0f}, then {jump[1]:.0f})"
        return bad

    def saved_choice(secs):
        """assemble: use the clips chosen earlier (secim.json) instead of choosing again."""
        f = out.parent / "secim.json"
        if not f.exists():
            return
        saved = json.loads(f.read_text(encoding="utf-8"))
        # (a card that showed '0 sn' on the approval page sent 0: that means 'not measured', not 'do not show')
        PER_CLIP.update({k: float(v) for k, v in saved.get("_lens", {}).items() if float(v or 0) > 0.5})
        PARA_CHOICE.update(saved.get("_para", {}))
        if saved.get("_music") is False and a.music != "none":
            a.music = "none"                        # you switched the music off on the approval page
            print("music: off (as chosen on the approval page)")
        earlier = set()                             # clip ids already used by an earlier section
        for v in saved.values():                    # the chosen clips are never deleted to make disk room
            if isinstance(v, list):
                KEEP_FILES.update(x for x in v if isinstance(x, str))
        for d in secs:
            ids = choice_for(saved, d)
            n, t = d["s"]["num"], d["s"]["title"]
            if ids is None:
                print(f"[{n}] WARNING: no saved choice for '{t}' - the automatic choice is used "
                      f"(goruntu_bul.bat ... --sections {n} to choose)")
                continue
            if saved.get("_keys", {}).get(d["s"]["id"], d["rkey"]) != d["rkey"]:
                print(f"[{n}] note: '{t}' was changed after you chose its clips - your choice is used "
                      f"(goruntu_bul.bat ... --sections {n} to check it)")
            files = [c for c in (find_clip(x) for x in ids) if c]
            missing = len(ids) - len(files)         # files deleted meanwhile (not the ones taken out below)
            # a clip you chose under a paragraph you looked at for exactly that sentence: the automatic checks
            # do not take it out (the object finder called the kohl tube a 'parking meter', Firavun 25 Oct)
            mine = {c for c in files if clip_id(c) in (PARA_CHOICE.get(d["s"]["id"]) or {})}
            TRUSTED.update(mine)
            bad = pre_check([c for c in files if c not in mine])
            if bad:
                ban_clips(bad, a.blocklist)
                for c, why in bad.items():
                    print(f"[{n}] pre-check took out {clip_id(c)}: {why}")
            gone = [c for c in files if c not in mine and blocked(c)]
            files = [c for c in files if c in mine or not blocked(c)]
            if gone:
                print(f"[{n}] {len(gone)} of your clips taken out by the checks (see blocklist.txt); "
                      f"the others are shown a bit longer - goruntu_bul.bat ... --sections {n} to pick others")
            def secs_of(c):
                return (min(STILL_SECS[0], a.max_clip) if c.suffix.lower() in IMG_EXT
                        else min(PER_CLIP.get(clip_id(c)) or a.max_clip, a.max_clip))
            twice = [c for c in files if clip_id(c) in earlier]
            # a clip of an earlier section is left out only when the section is full without it: one clip seen
            # once in two sections is far better than a section of 6 clips each shown three times (Firavun, 22 Oct)
            if twice and sum(secs_of(c) for c in files if c not in twice) >= d["length"]:
                files = [c for c in files if c not in twice]
                print(f"[{n}] {len(twice)} clip(s) already used in an earlier section left out")
            have = sum(secs_of(c) for c in files)
            added = []
            if files and have < d["length"] * 0.8:
                # clips were taken out: fill up from the backups of the earlier search (already checked once),
                # so the section does not just repeat its few remaining clips
                for c in d.get("pool", []):
                    if have >= d["length"] * 0.9:
                        break
                    cid = clip_id(c)
                    if cid in earlier or any(clip_id(x) == cid for x in files) or blocked(c):
                        continue
                    full = find_clip(cid) or c
                    if not full.exists() or blocked(full):
                        continue
                    bad2 = pre_check([full])
                    if bad2:
                        ban_clips(bad2, a.blocklist)
                        continue
                    files.append(full)
                    added.append(full)
                    have += secs_of(full)
                if added:
                    print(f"[{n}] {len(added)} backup clip(s) from the earlier search added "
                          f"(now about {have:.0f} s of different pictures)")
            if files and have < d["length"] * 0.8:
                print(f"[{n}] WARNING: only about {have:.0f} s of different pictures for {d['length']:.0f} s - "
                      f"some will be shown twice. goruntu_bul.bat ... --sections {n} to add clips")
            earlier.update(clip_id(c) for c in files)
            if files:
                d["clips"] = files
                APPROVED.update(c for c in files if c not in added)   # you chose them: a look guess does not replace them
            if missing:
                print(f"[{d['s']['num']}] note: {missing} chosen clip(s) not found any more")

    def voice_done():
        """Wait for the background pronunciation check (if any). True when it ran."""
        nonlocal lex
        th = voice_job.pop("thread", None)
        if not th:
            return False
        if th.is_alive():
            print("waiting for the pronunciation check to finish ...")
        t0 = time.time()
        th.join()
        TIMES["1b telaffuz kontrolu (paralel)"] = voice_job.get("secs", 0.0)
        tick("1c telaffuz icin bekleme", t0)
        if "error" in voice_job:
            print(f"Note: the pronunciation check stopped with an error: {voice_job['error']}")
        lex = load_lexicon(a.lexicon)
        return True

    if a.stage == "voice":                          # only the voice-over: ses/ folder of the video
        voice_done()
        vdir = out.parent / "ses"
        vdir.mkdir(exist_ok=True)
        engine = a.tts
        for s in all_sections:                      # (sections not in --sections come from the cache)
            synth_section(s["num"], s["text"], work, a, lex)
            if a.tts != engine:                     # Azure stopped midway: the whole video with edge-tts
                break
        parts, info = [], []
        for s in all_sections:
            wav, length, _ = synth_section(s["num"], s["text"], work, a, lex)
            dst = vdir / f"bolum_{s['num']:02d}.wav"
            shutil.copy2(wav, dst)
            parts.append(wav)
            info.append({"num": s["num"], "id": s["id"], "baslik": s["title"], "sure": round(length, 2),
                         "ses": f"ses/{dst.name}"})
        write_list(parts, work / "audio_list.txt")
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "audio_list.txt"),
             "-c", "copy", str(work / "voice_all.wav")])
        loudnorm_2pass(work / "voice_all.wav", vdir / "ses_tam.wav", voice_chain(a), a.loudness)
        project_note("ses", bolumler=info, ses_suresi=round(sum(x["sure"] for x in info), 1), ses_motoru=a.tts)
        print(f"Voice-over written: {vdir}  (ses_tam.wav = the whole narration, bolum_NN.wav = one per section)")
        print(time_report())
        return
    if a.stage == "music":                          # only the background music: muzik/ folder of the video
        total = sum(synth_section(s["num"], s["text"], work, a, lex)[1] for s in sections)
        seed = int(hashlib.md5("".join(s["text"] for s in sections).encode()).hexdigest()[:8], 16)
        music, _, note = build_music_bed(total, a, work, fs_key, seed)
        mdir = out.parent / "muzik"
        mdir.mkdir(exist_ok=True)
        if music:
            run(["ffmpeg", "-y", "-i", str(music), "-c:a", "aac", "-b:a", "192k", str(mdir / "muzik.m4a")])
        project_note("muzik", muzik_notu=note)
        print(f"Music written: {mdir / 'muzik.m4a'}" if music else "No music (music: none)")
        return
    if a.stage == "assemble":
        if not resume_file.exists() and not (out.parent / "secim.json").exists():
            sys.exit("No clips chosen for this video yet. Run goruntu_bul.bat first (or video_yap.bat for everything).")
        if not a.music_dir and (out.parent / "muzik").is_dir():
            a.music_dir = str(out.parent / "muzik")     # music made by muzik_yap.bat (or put there by you)

    def build_once():
        used, used_amb = set(), set()
        saved_f = out.parent / "secim.json"
        saved_all = json.loads(saved_f.read_text(encoding="utf-8")) if saved_f.exists() else {}
        here = {s["id"] for s in sections}
        taken = set()                               # clip ids chosen for sections not in this run
        for k, ids in saved_all.items():
            if not k.startswith("_") and not k.isdigit() and k not in here:
                taken |= set(ids)
                used |= {c for c in (find_clip(x) for x in ids) if c}
        USED_BEFORE.update(taken)                   # (preview copies and 4K files share the clip id)
        section_notes.clear()
        audio_parts, video_parts, amb_parts, plan_txt, timeline = [], [], [], [], []
        mark_times = []                             # (start, end) of on-screen marks: our own text, not a clip's
        secs = []
        for idx, s in enumerate(sections):
            print(f"[{s['num']}] {s['title']}")
            _t = time.time()
            if "thread" in voice_job and s["num"] in PRE_LEN:
                wav, length = None, PRE_LEN[s["num"]]  # final take comes after the pronunciation check
            else:
                wav, length, _ = synth_section(s["num"], s["text"], work, a, lex)
            _t = tick("1 seslendirme", _t)
            print(f"  voice: {length:.0f}s")

            queries = s["queries"] or fallback
            style = section_style(s)
            POOL_LOG.clear()
            q.style = style
            rkey = short_hash(s["text"], *queries, *s.get("look", []), a.category)
            rs = RESUME.get(s["id"], {})
            if rs.get("key") != rkey:                   # moved / renamed section: find it by its content
                rs = next((v for v in RESUME.values() if isinstance(v, dict) and v.get("key") == rkey), {})
            resumed = None
            if rs.get("key") == rkey and rs.get("clips") and all(Path(x).exists() and not blocked(Path(x)) for x in rs["clips"]):
                for x, m in rs.get("meta", {}).items():
                    META.setdefault(Path(x), m)
                    p, wh = Path(x), PROBES.get(x)
                    if p.name.endswith("_preview.mp4") and m.get("full_url") and wh and p not in PREVIEW_OF:
                        # the 4K link of a preview copy lived only in memory: after a restart the approval
                        # page would have put the small copy in the video
                        PREVIEW_OF[p] = {"url": m["full_url"], "dest": p.with_name(p.name.replace("_preview", f"_{wh[0]}")),
                                         "w": wh[0], "h": wh[1]}
                resumed = [Path(x) for x in rs["clips"]]
                POOL_LOG.extend((sc, Path(x)) for x, sc in rs.get("pool", []) if Path(x).exists())
                for c in [c for _, c in POOL_LOG] + resumed:
                    if c not in durs:
                        durs[c] = clip_length(c, q) or duration(c) or 8.0
                print(f"  footage of this section was already gathered in an earlier run ({len(resumed)} clips)")
            mine = None
            if a.stage == "assemble":                   # your saved choice: no new search for this section
                ids = choice_for(dict(saved_all), {"s": s, "rkey": rkey})
                mine = [c for c in (find_clip(x) for x in ids or []) if c and not blocked(c)]
                for c in mine:
                    if c not in durs:
                        durs[c] = clip_length(c, q) or (math.inf if c.suffix.lower() in IMG_EXT else duration(c))
            if mine:
                clips = mine
            elif resumed:
                clips = resumed
            elif a.clips_dir:
                clips = local_clips(a.clips_dir, queries, q, durs)
            else:
                q.min_w = max(a.min_width, a.prefer_width)           # first: 2K or better only
                clips = gather_clips(queries, length, work, sources, keys, q, a.max_clip, used, durs,
                                     a.max_stills or None, style, a.choose)
                have = sum(min(durs[c], a.max_clip) for c in clips)
                if have < length and q.min_w > a.min_width:
                    print(f"  not enough {q.min_w}px footage, also taking {a.min_width}px")
                    q.min_w = a.min_width
                    clips += gather_clips(queries, length - have, work, sources, keys, q, a.max_clip,
                                          used | set(clips), durs,
                                          max(0, a.max_stills - sum(1 for c in clips if c.suffix.lower() in IMG_EXT))
                                          if a.max_stills else None, style)
                    have = sum(min(durs[c], a.max_clip) for c in clips)
                q.min_w = a.min_width
                if have < length:
                    print("  not enough footage for this topic, adding fallback terms")
                    clips += gather_clips([x for x in fallback if x not in queries], length - have, work, sources,
                                          keys, q, a.max_clip, used | set(clips), durs,
                                          max(0, a.max_stills - sum(1 for c in clips if c.suffix.lower() in IMG_EXT))
                                          if a.max_stills else None, style)
                need_n = max(3, math.ceil(length / a.max_clip))     # enough different clips: none has to repeat
                if len(clips) < need_n:
                    print(f"  only {len(clips)} suitable clip(s), widening the search")
                    old_style = q.style_min
                    q.style_min = old_style * 0.7 if old_style else old_style
                    have = sum(min(STILL_SECS[0], a.max_clip) if durs[c] == math.inf else min(durs[c], a.max_clip)
                               for c in clips)
                    clips += gather_clips(list(dict.fromkeys(queries + fallback)), max(length - have, length / need_n),
                                          work, sources, keys, q, a.max_clip, used | set(clips), durs,
                                          max(0, a.max_stills - sum(1 for c in clips if c.suffix.lower() in IMG_EXT))
                                          if a.max_stills else None, style)
                    q.style_min = old_style
                    section_notes.append(f"section {s['num']}: few matching clips, search widened (look check relaxed)")
                if len(clips) < need_n:                     # then: clips of earlier videos (not fresh)
                    old = [c for c in previously_used(queries, " ".join(s.get("look", [])), a.category, clips)
                           if c not in used]
                    for c in old:
                        durs.setdefault(c, clip_length(c, q) or duration(c))
                    clips += old[:need_n - len(clips)]
                    if old:
                        section_notes.append(f"section {s['num']}: not enough fresh footage, used clip(s) of earlier videos")
                if len(clips) < need_n:                     # last resort: good footage of other sections
                    extra = [c for c in sorted(used, key=str) if c not in clips and not blocked(c)]
                    clips += extra[:need_n - len(clips)]
                    if extra:
                        section_notes.append(f"section {s['num']}: reused {min(len(extra), need_n)} clip(s) of other sections")
            if not clips:
                sys.exit(f"No footage found for section '{s['title']}'. Add terms: [TITLE | video_queries: ...]")

            tick("2 goruntu toplama", _t)
            used |= set(clips)
            pool = {}
            for score, c in POOL_LOG:
                pool[c] = max(score, pool.get(c, 0.0))
            for c in clips:
                pool.setdefault(c, 1.0)
            keep = set(dedupe(list(clips) + sorted((c for c in pool if c not in clips), key=lambda c: -pool[c]), work,
                              also=[c for c in used if c not in clips]))
            pool = {c: v for c, v in pool.items() if c in keep}     # no near-identical cards on the page
            pre, have = [], 0.0                     # pre-selection: no look-alikes, only as much as the section needs
            for c in clips:                         # (also for sections gathered by an older version)
                photo = c.suffix.lower() in IMG_EXT
                if clip_id(c) in taken:
                    continue                        # already chosen for another section
                if photo and a.max_stills and sum(x.suffix.lower() in IMG_EXT for x in pre) >= a.max_stills:
                    continue                        # photo limit of the section
                if c in keep and have < length:
                    pre.append(c)
                    have += min(STILL_SECS[0], a.max_clip) if durs.get(c) == math.inf else min(durs.get(c) or 8.0, a.max_clip)
            clips = pre or clips
            secs.append({"s": s, "idx": idx, "wav": wav, "length": length, "clips": list(clips), "queries": queries,
                         "pool": sorted(pool, key=lambda c: -pool[c]), "scores": pool, "rkey": rkey})
            RESUME[s["id"]] = {"key": rkey, "num": s["num"], "title": s["title"], "clips": [str(c) for c in clips],
                                     "pool": [[str(c), sc] for c, sc in pool.items()],
                                     "meta": {str(c): META[c] for c in pool if c in META}}
            save_json(resume_file, RESUME)              # a crash later does not lose this section
            save_json(rej_file, sorted(REJECTED))
            write_safely(probe_file, json.dumps(PROBES))

        if voice_done():                            # final takes (after the pronunciation check)
            for d in secs:
                d["wav"], d["length"] = synth_section(d["s"]["num"], d["s"]["text"], work, a, lex)[:2]
            if a.stage == "assemble" and len(secs) == len(sections):
                # sentences read again here (e.g. a pronunciation fix) change the voice: ses/ must follow, or the
                # Shorts refuse the video as 'older than the voice-over' (Güneş Sistemi, 5 Nov)
                vdir = out.parent / "ses"
                changed = False
                for d in secs:
                    dst = vdir / f"bolum_{d['s']['num']:02d}.wav"
                    if not dst.exists() or dst.stat().st_size != Path(d["wav"]).stat().st_size:
                        vdir.mkdir(exist_ok=True)
                        shutil.copy2(d["wav"], dst)
                        changed = True
                if changed:
                    write_list([d["wav"] for d in secs], work / "audio_list.txt")
                    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "audio_list.txt"),
                         "-c", "copy", str(work / "voice_all.wav")])
                    loudnorm_2pass(work / "voice_all.wav", vdir / "ses_tam.wav", voice_chain(a), a.loudness)
                    print("voice-over in ses/ brought up to date (sentences read again during the montage)")
        if a.stage == "assemble":
            saved_choice(secs)
            used = {c for d in secs for c in d["clips"]}
        if REVIEW and a.stage != "assemble":        # approval page (onayli_video.py)
            _t = time.time()
            REVIEW(secs, {"work": work, "a": a, "lex": lex, "durs": durs, "fs_key": fs_key, "sections": sections,
                          "out": out,
                          "max_clip": a.max_clip, "q": q, "sources": sources, "keys": keys, "fallback": fallback})
            used = {c for d in secs for c in d["clips"]}
            tick("3 onay sayfasi + 4K indirme", _t)
        if a.stage == "footage":                     # only choosing the clips: saved, no video yet
            f = out.parent / "secim.json"
            if not REVIEW:
                saved = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
                remember_choice(saved, secs)
                save_json(f, saved)                 # other sections' choice (earlier --sections runs) is kept
            project_note("goruntu", klipler={d["s"]["id"]: [c.name for c in d["clips"]] for d in secs})
            return None

        _t = time.time()
        t_section = 0.0
        for d in secs:
            s, idx, wav, length, clips, queries = d["s"], d["idx"], d["wav"], d["length"], d["clips"], d["queries"]
            for c in clips:
                clip_text[c] = " ".join([clip_text.get(c, ""), s["title"], *queries, *s.get("look", [])])
            for c in clips:                         # e.g. clips added on the approval page (library, your own)
                if not durs.get(c):
                    durs[c] = clip_length(c, q) or (math.inf if c.suffix.lower() in IMG_EXT else duration(c))
            lens = {c: PER_CLIP[clip_id(c)] for c in clips if (PER_CLIP.get(clip_id(c)) or 0) > 0.5}
            firsts = {c: best_offset(c, durs[c], lens.get(c, a.max_clip), section_style(s), work)
                      for c in clips} if a.best_part else {}
            opening = 60.0 if t_section == 0 else 0.0                      # first minute: short shots
            # [gorsel: ...] notes in the script: each paragraph shows the chosen clips that match it
            # clips you chose under a paragraph on the approval page (secim.json "_para") go to that paragraph
            pmap = (PARA_CHOICE.get(s["id"]) or {})
            forced = {c: pmap[clip_id(c)] for c in clips if clip_id(c) in pmap}
            if s.get("remotion") and PARA_START.get(s["num"]):
                # [remotion: ...] above a paragraph: a Remotion scene over the first picture you chose for it fills
                # the whole paragraph (uretici/remotion_sahne.py); without Remotion it keeps its clips
                from uretici import remotion_sahne
                starts_ = PARA_START[s["num"]]
                order = list(pmap)                  # your click order
                for p, spec in sorted(s["remotion"].items()):
                    if p not in starts_:
                        continue
                    mine_p = sorted((c for c, pp in forced.items() if pp == p),
                                    key=lambda c: order.index(clip_id(c)) if clip_id(c) in order else 99)
                    cue = (s.get("cues") or {}).get(p)
                    if not mine_p and cue and STYLE:
                        # no picture chosen under this paragraph: the free chosen clip closest to its note
                        mine_p = [c for c in clips if c not in forced and not c.name.startswith("rm_")]
                    if cue and len(mine_p) > 1 and STYLE:
                        # the background: the chosen picture closest to the paragraph's [gorsel: ...] note (the
                        # first clicked one was a Mars clip under 'the Sun trembles', Remotion test 9 Nov)
                        from uretici.montaj import picture_vec
                        tv = STYLE[0].texts([cue])[0]
                        score = {c: (float(v @ tv) if (v := picture_vec(c, work)) is not None else -9.0) for c in mine_p}
                        mine_p.sort(key=lambda c: -score[c])
                    # the whole stretch the montage gives this paragraph (a short section intro before it is joined
                    # to it): the scene covers all of it, its graphic starts when the paragraph itself starts
                    from uretici.montaj import para_span
                    s0, s1 = para_span(starts_, length, p)
                    secs_p = s1 - s0 + 2.0
                    bas = starts_[p] - s0 if starts_[p] - s0 > 0.5 else 0.0
                    own_p = [c for c in mine_p if forced.get(c) == p]
                    rm = remotion_sahne.render(spec, secs_p, mine_p[0] if mine_p else None, work,
                                               log=lambda m: print(f"[{s['num']}] {m}"), bas=bas)
                    if rm is None:
                        continue
                    if mine_p and mine_p[0] not in own_p and mine_p[0] in clips:
                        clips.remove(mine_p[0])     # a free clip became this background: not shown again
                    for c in own_p:                 # its own pictures: only the background now
                        forced.pop(c, None)
                        if c in clips:
                            clips.remove(c)
                    clips.append(rm)
                    durs[rm] = duration(rm)
                    forced = {rm: p, **forced}      # first in the paragraph
                    TRUSTED.add(rm)                 # text and graphics on purpose: the checks never replace it
                    print(f"[{s['num']}] paragraph {p + 1}: Remotion scene '{spec.split()[0]}' ({secs_p:.0f} s)")
            groups = match_paragraphs(clips, s.get("cues"), PARA_START.get(s["num"], {}), length, durs, lens,
                                      a.max_clip, work, forced)
            if groups:
                plan = plan_matched(groups, durs, a.max_clip, a.xfade, firsts, lens, opening)
                print(f"[{s['num']}] pictures matched to {len(groups)} paragraph(s): "
                      + "  ".join(f"{int(t0 // 60)}:{int(t0 % 60):02d} {len(cl)}" for t0, _, cl in groups))
            else:
                plan = plan_section(length, clips, durs, a.max_clip, a.xfade, firsts, lens, opening=opening)
            t_shot = t_section
            for c, _, dd in plan:
                timeline.append((t_shot, t_shot + dd, c, s["num"]))
                t_shot += dd
            t_section += length
            print(f"[{s['num']}] building {len(plan)} shots from {len(clips)} clips")
            starts = PARA_START.get(s["num"], {})
            marks = [(starts[i], lab) for i, lab in s.get("marks", []) if i in starts]
            mark_times += [(t_section - length + t0, t_section - length + t0 + MARK_SECS) for t0, _ in marks]
            video_parts.append(build_section(s["num"], length, plan, work, a,
                                             fade_in=2.0 if idx == 0 else 0.0,
                                             fade_out=3.0 if idx == len(sections) - 1 else 0.0, marks=marks))
            audio_parts.append(wav)
            amb = None
            if use_ambient:
                amb = pick_ambient(s["ambient"], work, fs_key, a.ambient_dir, used_amb)
                if isinstance(amb, Path):
                    used_amb.add(amb)
                amb_parts.append((amb, length))
            plan_txt.append(f"{s['num']:2d}. {s['title']} ({length:.0f}s): " + ", ".join(c.name for c in clips)
                            + (f"\n      sound: {amb.name if isinstance(amb, Path) else f'synthetic {amb}'}" if amb else ""))

        _t = tick("4 kurgu (bolumler)", _t)
        print("joining everything")
        (work / "plan.txt").write_text("\n".join(plan_txt), encoding="utf-8")
        write_list(audio_parts, work / "audio_list.txt")
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "audio_list.txt"),
             "-c", "copy", str(work / "voice_all.wav")])
        write_list(video_parts, work / "video_list.txt")
        visuals = work / "visuals.mp4"
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "video_list.txt"), "-c", "copy",
             str(visuals)])

        voice_file = work / "voice_final.wav"
        loudnorm_2pass(work / "voice_all.wav", voice_file, voice_chain(a), a.loudness)
        total = duration(voice_file)
        ambient = build_ambient_track(amb_parts, work, a.loudness + a.ambient_db) if amb_parts else None
        seed = int(hashlib.md5("".join(s["text"] for s in sections).encode()).hexdigest()[:8], 16)
        music, music_files, music_note = build_music_bed(total, a, work, fs_key, seed)
        used_amb |= set(music_files)
        ambient = combine_beds(ambient, music, total, work)
        drone = drone_source(a.drone, a.loudness + a.drone_db) if a.drone != "none" else None
        mix = work / "audio_mix.wav"
        mix_layers(voice_file, ambient, drone, total, mix)
        run(["ffmpeg", "-y", "-i", str(visuals), "-i", str(mix),
             "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
             "-movflags", "+faststart", "-t", f"{total:.3f}", str(out)])
        tick("5 birlestirme + ses miksaji", _t)
        print(f"Video written: {out}  ({total / 60:.1f} min)")
        return {"visuals": visuals, "ambient": ambient, "drone": drone, "total": total,
                "used": used, "used_amb": used_amb, "timeline": timeline, "music_note": music_note,
                "mark_times": mark_times,
                "styles": {s["num"]: section_style(s) for s in sections}}

    problems = {}
    for attempt in range(1, a.qc_rounds + 2):
        res = build_once()
        if res is None:                             # --stage footage
            print(f"Clips chosen and saved: {out.parent / 'secim.json'}  (montaj.bat makes the video)")
            print(time_report())
            return
        if not a.final_check:
            break
        print(f"Final check of the finished video (round {attempt}) ...")
        _t = time.time()
        problems, notes = final_check(out, res, a, work)
        tick("6 son kontrol", _t)
        quality_log.append(f"Round {attempt}: " + (f"{len(problems)} clip(s) with problems" if problems else "OK"))
        quality_log += [f"   note: {n}" for n in section_notes]
        quality_log += [f"   {n}" for n in notes]
        if not problems:
            break
        if attempt > a.qc_rounds:
            quality_log.append("   Could not fix everything automatically; the clips above are in blocklist.txt now.")
            break
        ban_clips(problems, a.blocklist)
        print(f"  {len(problems)} clip(s) replaced, building the affected parts again ...")
    if a.library and (not a.final_check or not problems):
        n = save_to_library([c for c in res["used"] if c.suffix.lower() in VIDEO_EXT | IMG_EXT], clip_text, a.category)
        if n:
            quality_log.append(f"library: {n} approved clip(s) saved to {LIBRARY / a.category} for future videos")
    if a.final_check:
        qpath = out.with_name(out.stem + "_kalite_raporu.txt")
        qpath.write_text("\n".join(quality_log), encoding="utf-8")
        print("\n".join(quality_log) + f"\n  quality report: {qpath}")
        try:
            print(f"  contact sheet (look it over before uploading): {contact_page(out)}")
        except Exception as e:
            print(f"  (contact sheet not made: {e})")

    if a.extend:
        long_out = extend_video(out, res["visuals"], res["ambient"], res["drone"], res["total"], a.extend, work)
        if long_out:
            print(f"Long version: {long_out}  ({duration(long_out) / 3600:.2f} h)")

    credits = out.with_name(out.stem + "_credits.txt")
    saved = {clip_id(x): m for v in RESUME.values() if isinstance(v, dict) for x, m in v.get("meta", {}).items()}
    missing = [c for c in res["used"] | res["used_amb"] if c not in META and clip_id(c) not in saved]
    cache = meta_from_cache(work) if missing else {}
    for c in res["used"] | res["used_amb"]:
        if isinstance(c, str):                      # synthetic ambience (a name, not a file)
            META.setdefault(c, {"source": "sound generated by this program (no licence needed)", "title": c,
                                "credit": ""})
        elif c not in META and (clip_id(c) in saved or clip_id(c) in cache):
            META[c] = saved.get(clip_id(c)) or cache[clip_id(c)]
    engine = {"azure": "Azure Speech", "yerel": "Chatterbox (your own voice, this computer)"}.get(a.tts, "Microsoft Edge TTS")
    lines = [f"Voice: {engine} ({a.voice})", "", "Footage and sounds:"]
    for c in sorted(res["used"] | res["used_amb"], key=str):
        m = META.get(c, {"source": "earlier run (see work/api_cache)", "title": c.name, "credit": ""})
        lines.append(f"- {m['source']}: {m['title']}" + (f"  - by/credit: {m['credit']}" if m["credit"] else ""))
    credits.write_text("\n".join(lines), encoding="utf-8")
    write_description(out, all_sections, lines)
    final_clips = [c for c in res["used"] if c.suffix.lower() in VIDEO_EXT | IMG_EXT]
    record_video(out, final_clips, clip_text, a.category)
    save_json(arch_file, ARCHIVE)
    save_json(rej_file, sorted(REJECTED))
    mix = work / "audio_mix.wav"
    if mix.exists() and not a.out:                  # the finished sound on its own (narration + music)
        run(["ffmpeg", "-y", "-i", str(mix), "-c:a", "aac", "-b:a", "192k", str(out.parent / "ses_final.m4a")])
    # bolumler.json stays: with it the approval page opens at once to change a section later (small JSON)
    save_probes()
    busy = other_runs(work) if a.cleanup else []
    if busy:
        print(f"work folder not cleaned up: another run is using it ({', '.join(busy)}) - next time")
    elif a.cleanup:
        freed = cleanup(work, set(final_clips), all_temp=shutil.disk_usage(work).free < 40 * 2 ** 30)
        print(f"cleaned up the work folder ({freed / 2 ** 30:.1f} GB freed)")
    project_note("montaj", video=out.name)
    tr = time_report()
    out.with_name(out.stem + "_zaman_raporu.txt").write_text(tr, encoding="utf-8")
    print(tr)
    print(f"Done: {out}\n  sources/credits: {credits}\n  footage per section: {work / 'plan.txt'}")

if __name__ == "__main__":
    main()
