"""Voice-over: text to speech, pauses, pronunciation dictionary and check (Whisper)."""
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
from .ortak import (ELLIPSIS, HERE, PROBES, UA, duration, norm, run, save_probes, short_hash, snap_up, write_list)


def load_lexicon(path):
    """telaffuz.txt: 'word = how to write it for the voice' per line, # starts a comment."""
    lex, p = [], Path(path)
    if p.exists():
        for line in p.read_text(encoding="utf-8-sig").splitlines():
            line = line.split("#")[0]
            if "=" in line:
                word, say = (x.strip() for x in line.split("=", 1))
                if word and say:
                    lex.append((word, say))
    return lex


def spelled_out(word, say):
    """'Uranüs'ün = U ra nüs 'ün', 'yeniden = ye-ni-den': the same word cut into syllables. That helped the old
    Edge/Azure voices; your cloned voice reads it syllable by syllable with breaks ('U - ra - nüs - ün', 5 Nov)."""
    flat = lambda s: re.sub(r"[\s\-]", "", s).lower()
    return flat(word) == flat(say)


def apply_lexicon(text, lex):
    for word, say in lex:
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", say, text, flags=re.I)
    return text


def letters(s):
    return len(re.sub(r"\W", "", norm(s)))


SPLIT = set()           # paragraphs read sentence by sentence (the voice drifted into another language)
_SPLIT_FILE = []
SENTENCE_PAUSE = 0.6    # pause between the sentences of such a paragraph


def para_key(orig):
    return short_hash(" ".join(orig.split()))


def load_split(a):
    if not _SPLIT_FILE:
        f = Path(a.work) / "voice" / "cumle_cumle.json"
        _SPLIT_FILE.append(f)
        if f.exists():
            SPLIT.update(json.loads(f.read_text(encoding="utf-8")))


def save_split():
    if _SPLIT_FILE:
        _SPLIT_FILE[0].write_text(json.dumps(sorted(SPLIT)), encoding="utf-8")


def sentences(para):
    """A paragraph cut into sentences (very short ones stay with the next)."""
    out = []
    for p in re.split(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜÂÎÛ])", para):
        if out and len(out[-1].split()) < 5:
            out[-1] += " " + p
        else:
            out.append(p)
    return out


def speech_units(text, a):
    """The pieces the voice reads in one go: whole paragraphs, or the sentences of a paragraph in SPLIT.
    -> [(text with its '...', paragraph index, last piece of its paragraph?)]"""
    paras = [" ".join(p.split()) for p in text.split("\n\n") if p.strip()]
    load_split(a)
    # Azure is told the language (<lang>), it does not drift: it always reads whole paragraphs
    split = set() if getattr(a, "tts", "") in ("azure", "yerel") else SPLIT
    units = []
    for i, para in enumerate(paras):
        pieces = sentences(para) if para_key(ELLIPSIS.sub(",", para)) in split else [para]
        units += [(p, i, k == len(pieces) - 1) for k, p in enumerate(pieces)]
    return units


def speech_paragraphs(text, a, lex):
    """Each paragraph is spoken in one go. '...' before a capital letter ends a sentence: it is spoken as '.'
    and a real pause is put there afterwards; '...' inside a sentence becomes a comma (no cut - cutting there
    left the sentence hanging and sounded robotic). The voice then has the whole
    sentence as context (short pieces like 'Hos geldiniz.' alone were read as English) and '...' itself
    made it swallow or add sounds. The pauses are put back afterwards at the cut points.
    A multilingual voice guesses the language from the start of the text, so a short, clearly Turkish
    lead-in (a.lead_in, e.g. 'Ve şimdi,') is spoken first and cut away afterwards.
    -> [(original text, text for the voice, cut points as letter counts, pause after the paragraph, lead-in letters)]"""
    paras = [" ".join(p.split()) for p in text.split("\n\n") if p.strip()]
    lead = (getattr(a, "lead_in", "") or "").strip()
    out = []
    for para, i, para_end in speech_units(text, a):
        parts = [x.strip(" ,;") for x in (ELLIPSIS.split(apply_lexicon(para, lex)) if a.ellipsis_pause > 0
                                           else [apply_lexicon(para, lex)])]
        trailing = not parts[-1]
        parts = [x for x in parts if x]
        spoken, cuts, n = lead, [], letters(lead)
        for j, part in enumerate(parts):
            spoken += (" " if spoken else "") + part
            n += letters(part)
            if j < len(parts) - 1:
                if parts[j + 1][:1].isupper():     # '...' ends a sentence: falling tone, then a real pause
                    cuts.append(n)
                    if part[-1] not in ".!?":
                        spoken += "."
                elif part[-1] not in ".!?,;:":     # '...' inside a sentence: the voice's own short pause
                    spoken += ","
        if spoken and spoken[-1] not in ".!?":
            spoken += "."
        pause = max(a.ellipsis_pause, a.para_pause) if trailing else a.para_pause
        if not para_end:                            # a sentence of a paragraph read sentence by sentence
            pause = a.ellipsis_pause if trailing else SENTENCE_PAUSE
        elif i == len(paras) - 1:
            pause = max(pause, a.pause)
        out.append((ELLIPSIS.sub(",", para), spoken, cuts, pause, letters(lead)))
    return out


def estimate_minutes(s, a):
    try:
        speed = 1 + float(a.rate.strip("%")) / 100
    except ValueError:
        speed = 1.0
    paras = speech_paragraphs(s["text"], a, [])
    pauses = sum(len(c) * a.ellipsis_pause + p for _, _, c, p, _ in paras)
    return len(s["text"].split()) / (145 * speed) + pauses / 60


# ---------- 2. voice ----------
async def _tts_many(jobs, voice, rate, pitch):
    """Speak each text to an mp3 and keep the word timings (.json) next to it."""
    import edge_tts
    # gentle on the free service: it refused every request for hours after a busy day (12 Oct 2026)
    sem = asyncio.Semaphore(2)

    async def one(text, out):
        err = "empty audio"
        async with sem:
            await asyncio.sleep(0.6)                # a short pause between requests
            for attempt in range(6):
                try:
                    bounds, tmp = [], out.with_name(out.name + ".part")
                    c = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
                    with open(tmp, "wb") as fh:
                        async for ch in c.stream():
                            if ch["type"] == "audio":
                                fh.write(ch["data"])
                            elif ch["type"] == "WordBoundary":
                                bounds.append([ch["offset"] / 1e7, ch["duration"] / 1e7, ch["text"]])
                    if tmp.stat().st_size > 0:
                        out.with_suffix(".json").write_text(json.dumps(bounds, ensure_ascii=False), encoding="utf-8")
                        tmp.replace(out)
                        return
                except Exception as e:
                    err = e
                await asyncio.sleep(min(60, 5 * 2 ** attempt))   # the service sometimes refuses (403) for a minute or two
        raise RuntimeError(f"voice generation failed ({voice}) for '{text[:40]}': {err}")

    await asyncio.gather(*(one(t, o) for t, o in jobs))


def tts_files(texts, vdir, a):
    """mp3 (+ word timings) for every text, cached by voice settings and text."""
    files = [vdir / f"t_{short_hash(a.voice, a.rate, a.pitch, t)}.mp3" for t in texts]
    todo = [(t, f) for t, f in zip(texts, files) if not f.exists() or not f.with_suffix(".json").exists()]
    if todo:
        try:
            asyncio.run(_tts_many(todo, a.voice, a.rate, a.pitch))
        except Exception as e:
            sys.exit(str(e))
    return files


def azure_body(para, a, lex):
    """SSML for one paragraph: '...' becomes a real pause (<break>), the text is XML-escaped."""
    from xml.sax.saxutils import escape
    parts = [x.strip(" ,;") for x in ELLIPSIS.split(apply_lexicon(" ".join(para.split()), lex))]
    parts = [x for x in parts if x]
    gap = f'<break time="{int(a.ellipsis_pause * 1000)}ms"/>' if a.ellipsis_pause > 0 else " "
    out = ""
    for j, x in enumerate(parts):                   # same rule as speech_paragraphs
        out += escape(x)
        if j < len(parts) - 1:
            if parts[j + 1][:1].isupper():
                out += ("." if x[-1] not in ".!?" else "") + gap
            else:
                out += ("," if x[-1] not in ".!?,;:" else "") + " "
    return out


class VoiceUnavailable(Exception):
    """The voice service cannot be used now (monthly quota used up, key refused, no connection)."""


def switch_to_edge(a, why):
    """Azure is not available: go on with the free edge-tts service (same voice). Every section is voiced
    again with it, so one video never mixes the two."""
    print(f"\n*** Azure Speech is not available: {why}\n"
          "*** Going on with the free edge-tts service (same voice). Azure is used again once it works.\n")
    a.tts = "edge"
    a.lead_in = getattr(a, "edge_lead_in", a.lead_in)
    a.engine_switched = True


def azure_tts(body, out, a):
    import requests
    key = os.environ.get("AZURE_SPEECH_KEY", "").strip()
    region = os.environ.get("AZURE_SPEECH_REGION", "").strip()
    ssml = (f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{a.voice_lang}">'
            f'<voice name="{a.voice}"><lang xml:lang="{a.voice_lang}"><prosody rate="{a.rate}" pitch="{a.pitch}">'
            f'{body}</prosody></lang></voice></speak>')
    err = ""
    for attempt in range(6):
        try:
            r = requests.post(f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
                              data=ssml.encode("utf-8"), timeout=120,
                              headers={"Ocp-Apim-Subscription-Key": key, "Content-Type": "application/ssml+xml",
                                       "X-Microsoft-OutputFormat": "riff-48khz-16bit-mono-pcm", **UA})
            if r.status_code == 429:                # free tier: 20 requests per minute (or the quota is used up)
                err = f"429 too many requests {r.text[:200]}"
                time.sleep(15)
                continue
            if r.status_code == 400:                # our SSML is wrong: another service would not help
                sys.exit(f"Azure Speech refused the request (400): {r.text[:300]}")
            if r.status_code in (401, 403):         # monthly quota used up ('Out of call volume quota') or key refused
                raise VoiceUnavailable(f"{r.status_code} {r.text[:200] or 'key refused or monthly quota used up'}")
            r.raise_for_status()
            out.write_bytes(r.content)
            return
        except requests.RequestException as e:
            err = e
            time.sleep(5 * (attempt + 1))
    raise VoiceUnavailable(str(err))


def speak_once(text, vdir, a):
    """Audio file for a short text with the current voice settings (used by the pronunciation check)."""
    if a.tts == "yerel":
        f = vdir / f"yr_{short_hash(YEREL_REF_KEY(), text)}.wav"
        yerel_batch([(text, f)], vdir)
        return f
    if a.tts == "azure":
        f = vdir / f"az_{short_hash(a.voice, a.voice_lang, a.rate, a.pitch, a.ellipsis_pause, text)}.wav"
        try:
            if not f.exists():
                azure_tts(azure_body(text, a, []), f, a)
            return f
        except VoiceUnavailable as e:
            switch_to_edge(a, e)
    lead = (a.lead_in or "").strip()
    return tts_files([f"{lead} {text}".strip()], vdir, a)[0]


def silence(sec, vdir):
    p = vdir / f"silence_{int(round(sec * 1000))}.wav"
    if not p.exists():
        run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", f"{sec:.3f}",
             "-c:a", "pcm_s16le", str(p)])
    return p


def pcm(path, sr=44100):
    """Decode any audio file to raw 16-bit mono samples."""
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(sr), "-"],
                          capture_output=True, check=True).stdout


def render_paragraph(mp3, cuts, ell_pause, dst, lead_letters=0):
    """Cut away the lead-in, insert silence at the '...' points (found through the word timings), trim the edges."""
    import wave
    bounds = json.loads(mp3.with_suffix(".json").read_text(encoding="utf-8"))
    sr, raw = 44100, pcm(mp3)
    cum, acc = [], 0
    for b in bounds:
        acc += letters(b[2])
        cum.append(acc)
    out, prev = bytearray(), 0
    if lead_letters:
        j = next((k for k, v in enumerate(cum) if v >= lead_letters), None)
        if j is not None and j < len(bounds) - 1:
            end, nxt = bounds[j][0] + bounds[j][1], bounds[j + 1][0]
            prev = int((end + nxt) / 2 * sr) * 2
    for c in cuts:
        j = next((k for k, v in enumerate(cum) if v >= c), None)
        if j is None or j >= len(bounds) - 1:
            continue
        end, nxt = bounds[j][0] + bounds[j][1], bounds[j + 1][0]
        k = int((end + nxt) / 2 * sr) * 2              # middle of the gap between the two words
        out += raw[prev:k] + b"\0\0" * int(max(0.0, ell_pause - max(0.0, nxt - end)) * sr)
        prev = k
    out += raw[prev:]
    tmp = dst.with_name(dst.stem + "_untrimmed.wav")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(out))
    trim = "silenceremove=start_periods=1:start_threshold=-50dB"
    run(["ffmpeg", "-y", "-i", str(tmp), "-af", f"{trim},areverse,{trim},areverse", "-c:a", "pcm_s16le", str(dst)])


PARA_START = {}    # section number -> {paragraph index: seconds from the section start}


def ready_section(num, text, work, a):
    """--ses-hazir <video folder>: the section's finished, approved voice-over (<folder>/ses/bolum_NN.wav) is used
    as it is - nothing is read again (re-edit of a finished video whose sentence cache is gone, Bilim 9 Nov).
    Paragraph starts come from the paragraph pauses (para_pause, 2.5 s) found in the audio.
    -> (wav, length, []) or None when the file is missing or the pauses do not match the paragraphs."""
    src = Path(a.ses_hazir) / "ses" / f"bolum_{num:02d}.wav"
    if not src.exists():
        return None
    paras = sorted({i for _, i, _ in speech_units(text, a)})
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(src), "-af",
                        f"silencedetect=noise=-45dB:d={max(1.0, a.para_pause * 0.6):.2f}", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    ends = [float(m) for m in re.findall(r"silence_end: ([0-9.]+)", r.stderr)]
    length_raw = duration(src)
    ends = [e for e in ends if 1.0 < e < length_raw - 1.0]      # (not the padding at the very end)
    if len(ends) != len(paras) - 1:
        print(f"[{num}] ready voice: {len(ends) + 1} paragraph pause(s) heard, the text has {len(paras)} - not used")
        return None
    PARA_START[num] = {i: round(s, 3) for i, s in zip(paras, [0.0] + ends)}
    vdir = work / "voice"
    vdir.mkdir(exist_ok=True)
    length = snap_up(length_raw)
    out = vdir / f"s{num:02d}_hazir.wav"
    run(["ffmpeg", "-y", "-i", str(src), "-af", "apad", "-t", f"{length:.4f}",
         "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(out)])
    return out, length, []


def synth_section(num, text, work, a, lex):
    """Voice for one section with real pauses -> (wav whose length is a whole number of video frames,
    length, [(original paragraph, paragraph wav)])."""
    if getattr(a, "ses_hazir", None):
        got = ready_section(num, text, work, a)
        if got:
            return got
        sys.exit(f"[{num}] --ses-hazir: the finished voice-over does not fit this section - stopped "
                 f"(nothing is read again without asking)")
    vdir = work / "voice"
    vdir.mkdir(exist_ok=True)
    paras = speech_paragraphs(text, a, lex)
    seq, checks = [], []
    if a.tts == "yerel":
        # your voice (Chatterbox, on this computer): every sentence alone (the model reads ~30 s at most),
        # the sentences of a paragraph joined with short breaths, one paragraph file per piece as with Azure
        units = speech_units(text, a)
        plan = []
        for (orig, _, _, pause, _), (para, _, _) in zip(paras, units):
            own = [(w, s) for w, s in lex if not spelled_out(w, s)]     # no syllable spellings for your voice
            sents = [x for x in sentences(ELLIPSIS.sub(",", apply_lexicon(para, own))) if x.strip()]
            if not YEREL_V1():
                sents = join_short(sents)
            files = [vdir / f"yr_{short_hash(YEREL_REF_KEY(), x)}.wav" for x in sents]
            plan.append((orig, pause, sents, files))
        yerel_batch([(x, f) for _, _, sents, files in plan for x, f in zip(sents, files)], vdir)
        for orig, pause, sents, files in plan:
            v1 = YEREL_V1()
            w = vdir / f"{'ylw' if v1 else 'ylw2'}_{short_hash(*[f.name for f in files])}.wav"
            if not w.exists():
                breath = silence(0.35, vdir)
                tight = [level_match(word_trim(f, a.whisper_model)) for f in files]   # (no new voice: also in v1)
                lst = w.with_suffix(".txt")
                write_list([x for f in tight for x in (f, breath)][:-1], lst)
                trim = "silenceremove=start_periods=1:start_threshold=-50dB"
                run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-af",
                     f"{trim},areverse,{trim},areverse", "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(w)])
                w.with_suffix(".json").write_text(json.dumps([f.name for f in files]), encoding="utf-8")
            seq += [w, silence(pause, vdir)]
            checks.append((orig, w))
    elif a.tts == "azure":
        try:
            # the same pieces as speech_paragraphs (a paragraph read sentence by sentence is several pieces),
            # so every audio file is checked against its own text
            for (orig, _, _, pause, _), (para, _, _) in zip(paras, speech_units(text, a)):
                body = azure_body(para, a, lex)
                f = vdir / f"az_{short_hash(a.voice, a.voice_lang, a.rate, a.pitch, body)}.wav"
                if not f.exists():
                    azure_tts(body, f, a)
                w = f.with_name(f.stem + "_trim.wav")
                if not w.exists():
                    trim = "silenceremove=start_periods=1:start_threshold=-50dB"
                    run(["ffmpeg", "-y", "-i", str(f), "-af", f"{trim},areverse,{trim},areverse",
                         "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(w)])
                seq += [w, silence(pause, vdir)]
                checks.append((orig, w))
        except VoiceUnavailable as e:
            switch_to_edge(a, e)
            return synth_section(num, text, work, a, lex)
    else:
        files = tts_files([sp for _, sp, _, _, _ in paras], vdir, a)
        for (orig, _, cuts, pause, lead_n), f in zip(paras, files):
            w = vdir / f"{f.stem}_{short_hash(cuts, a.ellipsis_pause, lead_n)}.wav"
            if not w.exists():
                render_paragraph(f, cuts, a.ellipsis_pause, w, lead_n)
            seq += [w, silence(pause, vdir)]
            checks.append((orig, w))
    starts, t = {}, 0.0                             # where each paragraph begins (for on-screen marks)
    for k, (_, i, _) in enumerate(speech_units(text, a)):
        if 2 * k + 1 >= len(seq):
            break
        starts.setdefault(i, round(t, 3))
        t += duration(seq[2 * k]) + duration(seq[2 * k + 1])
    PARA_START[num] = starts
    lst = vdir / f"s{num:02d}.txt"
    write_list(seq, lst)
    raw = vdir / f"s{num:02d}_raw.wav"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:a", "pcm_s16le", str(raw)])
    if a.tts == "yerel":                            # studio polish for the cloned voice (version C)
        polished = vdir / f"s{num:02d}_studio.wav"
        run(["ffmpeg", "-y", "-i", str(raw), "-af", STUDIO_CHAIN, "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le",
             str(polished)])
        raw = polished
    length = snap_up(duration(raw))
    out = vdir / f"s{num:02d}.wav"
    run(["ffmpeg", "-y", "-i", str(raw), "-af", "apad", "-t", f"{length:.4f}",
         "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(out)])
    return out, length, checks


# ---------- 2b. pronunciation check (Whisper listens to the voice and compares with the text) ----------
_WHISPER = []


def whisper(model_name):
    if not _WHISPER:
        from faster_whisper import WhisperModel
        print(f"loading Whisper ({model_name}) ...")
        # leave two processor cores free so the computer stays usable while the voice is checked
        _WHISPER.append(WhisperModel(model_name, device="cpu", compute_type="int8",
                                     cpu_threads=max(2, (os.cpu_count() or 4) - 2)))
    return _WHISPER[0]


def listen(path, model_name):
    """-> (detected language, its probability, Turkish transcript)   (remembered in the probe cache)"""
    key = f"W|{model_name}|{Path(path).name}|{Path(path).stat().st_size}"
    if key in PROBES:
        return tuple(PROBES[key])
    r = _listen(path, model_name)
    PROBES[key] = list(r)
    save_probes()
    return r


def _listen(path, model_name):
    import numpy as np
    audio = np.frombuffer(pcm(path, 16000), np.int16).astype(np.float32) / 32768
    m = whisper(model_name)
    lang, prob, _ = m.detect_language(audio)
    segs, _ = m.transcribe(audio, language="tr", beam_size=5, condition_on_previous_text=False)
    return lang, prob, " ".join(s.text.strip() for s in segs)


def words_of(s):
    """Words for comparing text with what Whisper heard: no punctuation, apostrophes or circumflexes
    (Whisper writes 'rüzgar' for 'rüzgâr'; that is not a pronunciation error)."""
    s = norm(s).translate(str.maketrans("âîû", "aiu"))
    return [w for w in re.sub(r"[^\w\s']", " ", s).replace("'", "").split() if w]


def compare(expected, heard):
    """Words of the text that the listener did not hear as written -> [(text words, heard words)]."""
    import difflib
    exp, got = words_of(expected), words_of(heard)
    bad = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, exp, got, autojunk=False).get_opcodes():
        if op == "equal" or i1 == i2:
            continue                                # inserted words are usually listener noise
        e, g = " ".join(exp[i1:i2]), " ".join(got[j1:j2])
        if re.search(r"\d", g):
            continue                                # the listener wrote a number word as digits ('7 buçuktur')
        if g and difflib.SequenceMatcher(None, e, g).ratio() >= 0.85:
            continue                                # same word, small spelling difference
        bad.append((e, g))
    return bad


def syllables(word):
    """Turkish syllables: a consonant before a vowel starts a new syllable."""
    v = set("aeıioöuüâîû")
    idx = [i for i, ch in enumerate(word.lower()) if ch in v]
    cuts = []
    for a_, b_ in zip(idx, idx[1:]):
        cuts.append(a_ + 1 if b_ - a_ == 1 else b_ - 1)
    parts, prev = [], 0
    for c in cuts:
        parts.append(word[prev:c])
        prev = c
    return parts + [word[prev:]]


YEREL_PY = HERE / "ai_gorsel" / "ComfyUI_windows_portable" / "python_embeded" / "python.exe"
# light broadcast chain: rumble cut, gentle denoise and de-ess, compression, warmth and presence
STUDIO_CHAIN = ("highpass=f=75,afftdn=nf=-35,deesser=i=0.25,"
                "acompressor=threshold=-21dB:ratio=2.5:attack=6:release=120:makeup=1.5,"
                "equalizer=f=170:t=q:w=1:g=1.5,equalizer=f=3200:t=q:w=1.2:g=2,equalizer=f=8500:t=h:w=2500:g=1.5")


REF_NAME = "ulker-iyileştirilmiş-v2.wav"


def yerel_ref():
    """Your voice sample: ses_ornegi.wav in the project folder, else the Ülker recording in ses_referans/.
    (It lived in videolar/ulker/ until that video went to the archive HDD on 9 Nov and every run stopped.
    The file keeps its name: the voice cache keys use name + size, a new name would re-read every sentence.)"""
    own = HERE / "ses_ornegi.wav"
    if own.exists():
        return own
    for f in (HERE / "ses_referans" / REF_NAME, HERE / "videolar" / "ulker" / REF_NAME):
        if f.exists():
            return f
    return HERE / "ses_referans" / REF_NAME


def YEREL_REF_KEY():
    r = yerel_ref()
    return f"{r.name}|{r.stat().st_size}"


def level_match(f, target=-20.0):
    """Every sentence of your voice at the same speech level: the model makes each one alone and some came out
    4-6 dB quieter (you turned the volume up for them and the music got too loud). Level = mean of the louder
    half of 20 ms pieces (pauses do not count)."""
    out = f.with_name(f.stem + "_l.wav")
    if out.exists():
        return out
    import numpy as np
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-ac", "1", "-ar", "44100", "-f", "s16le", "-"],
                       capture_output=True)
    x = np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768
    n = 882
    k = len(x) // n
    if k < 3:
        shutil.copy2(f, out)
        return out
    rms = np.sqrt((x[:k * n].reshape(k, n) ** 2).mean(axis=1))
    loud = np.sort(rms)[k // 2:]
    level = 20 * np.log10(float(np.sqrt((loud ** 2).mean())) + 1e-9)
    gain = max(-12.0, min(12.0, target - level))
    run(["ffmpeg", "-y", "-i", str(f), "-af", f"volume={gain:.2f}dB,alimiter=limit=0.95:level=disabled",
         "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(out)])
    return out


def YEREL_V1():
    """[SETTINGS | yerel_v1: evet]: the first way of reading (sentence by sentence, plain trim) - only so the
    section-3 test can reuse the voice made on 24 Oct; new videos use the better way."""
    from .metin import SETTINGS
    return str(SETTINGS.get("yerel_v1", "")).lower() in ("evet", "yes", "1", "true")


def join_short(sents, min_words=5):
    """A very short sentence ('Sonra makyaj gelirdi.') is read together with the next one: alone, the local
    voice stretches its first word ('Sonraaa')."""
    out = []
    for x in sents:
        if out and len(out[-1].split()) < min_words:
            out[-1] = f"{out[-1]} {x}"
        else:
            out.append(x)
    if len(out) > 1 and len(out[-1].split()) < min_words:
        out[-2:] = [f"{out[-2]} {out[-1]}"]
    return out


def word_trim(f, model_name="small", tail=0.12, head=0.04):
    """Cut a local-voice sentence from its first to its last WORD (Whisper word times). The model sometimes goes
    on for 1-1.5 s after the text with a loud wordless sound ('abuk subuk sesler', 25 Oct) that a level-based
    trim keeps because it is as loud as speech. Falls back to the level trim when no word is heard."""
    out = f.with_name(f.stem + "_w.wav")
    if out.exists():
        return out
    import numpy as np
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                       capture_output=True)
    a = np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768
    segs, _ = whisper(model_name).transcribe(a, language="tr", word_timestamps=True, vad_filter=False)
    words = [w for s in segs for w in (s.words or [])]
    if not words:
        shutil.copy2(tight_trim(f), out)
        return out
    t0 = max(0.0, words[0].start - head)
    t1 = min(len(a) / 16000, words[-1].end + tail)
    run(["ffmpeg", "-y", "-i", str(f), "-af", f"atrim={t0:.3f}:{t1:.3f},asetpts=PTS-STARTPTS,"
         f"afade=t=in:d=0.02,afade=t=out:st={max(0.0, t1 - t0 - 0.08):.3f}:d=0.08",
         "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(out)])
    return out


def tight_trim(f, below=34.0, tail=0.08, head=0.03):
    """Cut a local-voice sentence at the first / last moment of speech: the model leaves a breath or a rustle
    (~0.3 s, about 30 dB under the voice) after the last word, which the plain silence trim kept.
    Speech = 20 ms pieces within 'below' dB of the loudest piece. A short fade keeps the cut soft."""
    out = f.with_name(f.stem + "_t.wav")
    if out.exists():
        return out
    import numpy as np
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-ac", "1", "-ar", "44100", "-f", "s16le", "-"],
                       capture_output=True)
    x = np.frombuffer(r.stdout, np.int16).astype(np.float32)
    n = 882                                                   # 20 ms
    k = len(x) // n
    if k < 5:
        shutil.copy2(f, out)
        return out
    db = 20 * np.log10(np.sqrt((x[:k * n].reshape(k, n) ** 2).mean(axis=1)) + 1e-6)
    on = np.nonzero(db > db.max() - below)[0]
    t0 = max(0.0, on[0] * 0.02 - head)
    t1 = min(len(x) / 44100, (on[-1] + 1) * 0.02 + tail)
    run(["ffmpeg", "-y", "-i", str(f), "-af", f"atrim={t0:.3f}:{t1:.3f},asetpts=PTS-STARTPTS,"
         f"afade=t=in:d=0.02,afade=t=out:st={max(0.0, t1 - t0 - 0.06):.3f}:d=0.06",
         "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(out)])
    return out


def yerel_batch(items, vdir):
    """[(sentence, out.wav)] read in your voice by ONE run of the voice model (loaded once, then closed, so the
    graphics card is free again). Files that exist are kept."""
    todo = [(t, f) for t, f in items if not f.exists()]
    if not todo:
        return
    jf = vdir / f"yerel_is_{short_hash(*[str(f) for _, f in todo])}.json"
    jf.write_text(json.dumps({"ref": str(yerel_ref()), "jobs": [{"text": t, "out": str(f)} for t, f in todo]},
                             ensure_ascii=False), encoding="utf-8")
    print(f"  your voice: {len(todo)} sentence(s) ...")
    subprocess.run([str(YEREL_PY), str(HERE / "uretici" / "yerel_ses_batch.py"), str(jf)], check=False)
    missing = [f for _, f in todo if not f.exists()]
    if missing:
        raise RuntimeError(f"voice model made only {len(todo) - len(missing)} of {len(todo)} sentences")


def para_files(wav):
    """All cached files behind one paragraph's audio (so it can be recorded again)."""
    if wav.stem.startswith(("yp_", "yp2_", "yl_", "yl2_", "ylt_", "ylt2_", "ylw_", "ylw2_")):   # your voice
        j = wav.with_suffix(".json")
        names = json.loads(j.read_text(encoding="utf-8")) if j.exists() else []
        return [f for f in [wav, j] + [wav.with_name(n) for n in names]
                + [wav.with_name(Path(n).stem + sfx) for n in names
                   for sfx in ("_t.wav", "_l.wav", "_t_l.wav", "_w.wav", "_w_l.wav")]
                if f.exists()]
    if wav.stem.endswith("_trim"):                           # Azure
        return [f for f in (wav, wav.with_name(wav.stem[:-5] + ".wav")) if f.exists()]
    base = wav.stem.rsplit("_", 1)[0]                          # edge-tts: t_<hash>_<cuts>.wav
    return [f for f in (wav, wav.with_name(base + ".mp3"), wav.with_name(base + ".json")) if f.exists()]


def check_voice(sections, work, a, lex, fix):
    """Report words the voice says badly. With fix=True: record bad paragraphs again (keeping the best take),
    then try other spellings for words that are still wrong and save the ones that work."""
    report, problems, retakes_log = [], {}, []
    for s in sections:
        _, _, checks = synth_section(s["num"], s["text"], work, a, lex)
        def retake(orig, wav, lang, prob, heard, bad):
            """The voice does not read a text the same way every time: record it again (up to
            a.voice_retakes times) and keep the take with the fewest wrong words. -> takes, lang, prob, heard, bad"""
            files, takes = para_files(wav), 1
            best = (len(bad), lang, prob, heard, bad)
            for f in files:
                shutil.copy(f, f.with_name(f.name + ".best"))
            for _ in range(a.voice_retakes):
                takes += 1
                for f in files:
                    f.unlink(missing_ok=True)
                _, _, new_checks = synth_section(s["num"], s["text"], work, a, lex)
                w2 = next((w for o, w in new_checks if o == orig), None)
                if w2 is None:
                    break
                l2, p2, h2 = listen(w2, a.whisper_model)
                b2 = compare(orig, h2)
                if len(b2) < best[0]:
                    best = (len(b2), l2, p2, h2, b2)
                    for f in files:
                        shutil.copy(f, f.with_name(f.name + ".best"))
                if not b2:
                    break
            for f in files:                         # put the best take in place
                b = f.with_name(f.name + ".best")
                if b.exists():
                    b.replace(f)
            _, lang, prob, heard, bad = best
            synth_section(s["num"], s["text"], work, a, lex)     # section audio with the best takes
            return takes, lang, prob, heard, bad

        local = a.tts == "yerel"
        heard_first = {orig: listen(wav, a.whisper_model) for orig, wav in checks}
        again = {}                                   # your voice: every paragraph to record again, in ONE model run
        if fix and local and a.voice_retakes > 0:
            for orig, wav in checks:
                lang, prob, heard = heard_first[orig]
                bad = compare(orig, heard)
                if len(bad) >= 2:
                    again[orig] = (wav, para_files(wav), (len(bad), lang, prob, heard, bad))
        if again:
            # Nefertiti, 29 Oct: each paragraph alone reloaded the model (~1 min for 3-5 sentences), 42 min in all
            for _, files, _ in again.values():
                for f in files:
                    shutil.copy(f, f.with_name(f.name + ".best"))
                    f.unlink(missing_ok=True)
            print(f"  your voice: {len(again)} paragraph(s) of section {s['num']} again, in one run ...")
            _, _, new_checks = synth_section(s["num"], s["text"], work, a, lex)
            for orig, w2 in new_checks:
                if orig not in again:
                    continue
                wav, files, best = again[orig]
                l2, p2, h2 = listen(w2, a.whisper_model)
                b2 = compare(orig, h2)
                if len(b2) < best[0]:
                    again[orig] = (wav, files, (len(b2), l2, p2, h2, b2))
                    for f in files:
                        if f.exists():
                            shutil.copy(f, f.with_name(f.name + ".best"))
            for _, files, _ in again.values():       # put the best take of each paragraph in place
                for f in files:
                    b = f.with_name(f.name + ".best")
                    if b.exists():
                        b.replace(f)
            synth_section(s["num"], s["text"], work, a, lex)     # section audio with the best takes

        for orig, wav in checks:
            lang, prob, heard = heard_first[orig]
            bad = compare(orig, heard)
            takes, how = 1, ""
            if orig in again:
                takes, (_, lang, prob, heard, bad) = 2, again[orig][2]
            # your own voice (local model, ~3x slower than real time): one more take (above, all together), and
            # only when more than one word was heard differently - a single word is usually the listener
            if bad and fix and not local:
                takes, lang, prob, heard, bad = retake(orig, wav, lang, prob, heard, bad)
            if (bad and fix and a.tts not in ("azure", "yerel") and any(len(e.split()) >= 2 for e, _ in bad)
                    and para_key(orig) not in SPLIT):
                # whole phrases still wrong (the voice drifted into another language): sentence by sentence
                SPLIT.add(para_key(orig))
                save_split()
                _, _, new_checks = synth_section(s["num"], s["text"], work, a, lex)
                parts = []
                for o2, w2 in new_checks:
                    if o2 != orig and o2.rstrip(" ,.") in orig:
                        l3, p3, h3 = listen(w2, a.whisper_model)
                        b3 = compare(o2, h3)
                        if b3:
                            t3, l3, p3, h3, b3 = retake(o2, w2, l3, p3, h3, b3)
                            takes += t3 - 1
                        parts.append((l3, p3, h3, b3))
                if parts:
                    heard = " ".join(h for _, _, h, _ in parts)
                    bad = [x for *_, b in parts for x in b]
                    lang = "tr" if all(p[0] == "tr" for p in parts) else next(p[0] for p in parts if p[0] != "tr")
                    prob = min(p[1] for p in parts)
                    how = " (read sentence by sentence)"
            flag = f"   language heard: {lang} ({prob:.0%})" if lang != "tr" or prob < 0.8 else ""
            if takes > 1:
                retakes_log.append(f"[{s['num']}] {orig[:60]}...  {takes} takes{how} -> "
                                   + ("fixed" if not bad else f"{len(bad)} word(s) still differ"))
            if bad or flag:
                report.append(f"[{s['num']}] {orig[:90]}{'...' if len(orig) > 90 else ''}\n   heard: {heard}{flag}")
                for e, g in bad:
                    report.append(f"     '{e}'  ->  heard as '{g or '(nothing)'}'")
                    for w in e.split():
                        problems.setdefault(w, (orig, g))
    path = Path(getattr(a, "report_dir", "") or work.parent) / "telaffuz_raporu.txt"   # in the video folder
    head = [f"Voice: {a.voice}  rate {a.rate}  pitch {a.pitch}"] + retakes_log + [
            f"{len(problems)} word(s) still heard differently from the text.", ""]
    if fix and problems and a.tts == "yerel":
        # respellings ('pe-ru-ğu') were made for Azure; for your cloned voice each try reloads the model (~45 s)
        # and they do not help (25 Oct: 29 tries, none useful) - the report lists the words instead
        head.append("(your own voice: no respelling tries - see the words above)")
    elif fix and problems:
        head.append("Trying other spellings (a spelling is kept only if the original fails again and the new one works twice):")
        vdir = work / "voice"

        def heard_ok(word, text):
            f = speak_once(text, vdir, a)
            heard = listen(f, a.whisper_model)[2]
            return any(difflib_ratio(word, h) >= 0.85 for h in words_of(heard)), heard

        found = []
        for w, (orig, _) in problems.items():
            if len(w) < 4:
                continue
            original = next((x for x in re.findall(r"[\w']+", orig) if words_of(x) == [w]), None)
            if not original or heard_ok(w, orig + " ")[0]:
                head.append(f"   {w}: fine on a second try, left as it is")
                continue
            syl = syllables(original)
            if len(syl) < 2:
                continue
            cands = ["-".join(syl), " ".join(syl)]
            if "italian" in a.voice.lower() or a.voice.lower().startswith("it-"):
                hard = re.sub(r"g(?=[eiı])", "gh", original)          # Italian reads 'ge' as 'je'
                if hard != original:
                    cands.insert(0, hard)
            for cand in cands:
                trial = re.sub(rf"(?<!\w){re.escape(original)}(?!\w)", cand, orig, count=1)
                ok1, heard = heard_ok(w, trial)
                ok2 = ok1 and heard_ok(w, trial + " ")[0]
                head.append(f"   {original}: '{cand}' -> {'OK' if ok2 else 'no'}   (heard: {heard[:60]})")
                if ok2:
                    found.append((original, cand))
                    break
            else:
                head.append(f"   {original}: no spelling helped - write another word for it in {a.lexicon}")
        if found:
            lex_path = Path(a.lexicon)
            old = lex_path.read_text(encoding="utf-8-sig") if lex_path.exists() else LEXICON_HEADER
            lex_path.write_text(old.rstrip("\n") + "\n" + "".join(f"{w} = {c}    # found by --fix-voice\n"
                                                                     for w, c in found), encoding="utf-8")
            head.append(f"Saved {len(found)} spelling(s) to {lex_path}. Build the video again to use them.")
        head.append("")
    path.write_text("\n".join(head + report), encoding="utf-8")
    print("\n".join(head + report[:60]))
    print(f"\nFull report: {path}")


def difflib_ratio(x, y):
    import difflib
    return difflib.SequenceMatcher(None, x, y).ratio()


LEXICON_HEADER = """# Telaffuz sozlugu: sese gonderilmeden once metindeki kelimeler buradaki yazimla degistirilir.
# Metin dosyan degismez, sadece seslendirme etkilenir. Ornek:
#   Pangea = Pancea
#   biyolüminesans = biyo lüminesans
"""


def voice_chain(a):
    chain = ["aresample=44100"]
    if a.raw_voice:
        return chain
    if getattr(a, "tts", "") == "yerel":
        # your cloned voice is warm already (and has had the studio polish): the "sleep" EQ below, made for the
        # bright Azure voice, halved its brightness (centroid 1650 -> 880 Hz) and made it sound muffled
        # every sentence is made alone and comes out at its own level (loudness range 6.5 LU against 3.7 for
        # Azure: you turned the volume up for the quiet ones and the music got too loud) - evened out first
        return chain + ["highpass=f=70", "deesser=i=0.2",
                        "acompressor=threshold=-26dB:ratio=3:attack=15:release=300"]
    if a.deeper > 0:
        f = 1 - a.deeper / 100
        chain += [f"asetrate={int(44100 * f)}", "aresample=44100", f"atempo={1 / f:.5f}"]
    return chain + ["highpass=f=70",
                    "equalizer=f=130:t=q:w=1:g=4",          # warmth
                    "equalizer=f=3000:t=q:w=1.5:g=-3",      # less harsh
                    "equalizer=f=6500:t=q:w=2:g=-6",
                    "deesser",                               # soft "s" sounds
                    "lowpass=f=7000",
                    "acompressor=threshold=-26dB:ratio=3:attack=15:release=300"]
