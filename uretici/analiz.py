"""Checks of pictures: brightness, blur, text/logo (OCR), objects (RT-DETR), look (CLIP)."""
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
from .ortak import (ASPECT, CLIP_START, GPU, HERE, IMG_EXT, LOCKS, META, PREVIEW_OF, PROBES, REJECTED, SHARED_N, clip_id, duration, fetch, fetch_part, http_get, ort_providers, ort_session, probe_dims, run, short_hash)
from .metin import (RULES)


def fetch_full(p, q, durs, sharp=True):
    """The 4K file behind a preview copy (downloaded now), checked for sharpness.
    sharp=False: a clip you chose on the approval page - its preview already passed; the full copy is not measured
    again (at 4K the blur number reads higher: 30 of 150 chosen clips were refused, 3 Nov).
    -> (path to use, '' or the reason it was refused)"""
    info = PREVIEW_OF.get(p)
    if not info:
        return p, ""
    full = fetch_part(info["url"], info["dest"], duration(p))   # only the usable part of a long video
    if full is None:
        return None, "file too big"
    PROBES.pop(str(full), None)
    w, h = probe_dims(full)
    if not q.video_ok(w, h):
        return None, f"real size {w}x{h}"
    META[full] = dict(META.get(p, {}))
    durs[full] = durs.get(p) or duration(full)
    if p in CLIP_START and not full.stem.endswith("_cut"):
        CLIP_START[full] = CLIP_START[p]
    if full.stem.endswith("_cut"):
        durs[full] = duration(full)
    if q.max_blur and sharp:
        b = blur(full, CLIP_START.get(full, 0.0), min(durs[full], 60))
        if b > q.max_blur:
            REJECTED.add(clip_id(full))
            return None, f"blurry or upscaled at full size (blur {b:.1f})"
    return full, ""


def brightness(p):
    """(average brightness, brightness of the brightest 10 %) on a 0-255 scale, over 8 frames of a
    video or the whole still. The second value catches bright skies, moons, foam and sunsets."""
    key = f"Y2|{p}"
    if key not in PROBES:
        sample = "" if p.suffix.lower() in IMG_EXT else f"fps={8 / max(duration(p), 1):.5f},"
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(p), "-vf",
                            f"{sample}scale=320:-2,format=yuv420p,signalstats,metadata=print",
                            "-frames:v", "8", "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="ignore")
        avg = [float(x) for x in re.findall(r"YAVG=([\d.]+)", r.stderr)]
        high = [float(x) for x in re.findall(r"YHIGH=([\d.]+)", r.stderr)]
        PROBES[key] = [sum(avg) / len(avg) if avg else 0.0, sum(high) / len(high) if high else 0.0]
    return tuple(PROBES[key])


_OCR = []
UPRIGHT_MIN_H = 1400    # an upright photo is shown whole at 1080 p height, with room for the slow zoom


def ocr_engine():
    with LOCKS["ocr"]:
        if not _OCR:
            from rapidocr_onnxruntime import RapidOCR
            import rapidocr_onnxruntime.utils as ru
            if GPU[0] and ort_providers()[0] == "DmlExecutionProvider" and not hasattr(ru, "_cpu_session"):
                import onnxruntime as ort
                ru._cpu_session = ru.InferenceSession

                def dml_session(path, sess_options=None, providers=None):     # RapidOCR on the graphics card
                    so = sess_options or ort.SessionOptions()
                    so.enable_mem_pattern = False
                    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
                    return ru._cpu_session(path, sess_options=so, providers=ort_providers())
                ru.InferenceSession = dml_session
            _OCR.append(RapidOCR())
    return _OCR[0]


def clip_frames(p, start, length, n, work):
    """n frames (1280 px JPEG) of a clip, taken with ONE FFmpeg run; the text, object, look checks share them."""
    if p.suffix.lower() in IMG_EXT:
        return [small_copy(p, work)]
    d = work / "frames"
    d.mkdir(exist_ok=True)
    tag = short_hash(str(p), f"{start:.2f}", f"{length:.2f}", n)
    out = [d / f"{p.stem}_{tag}_{i}.jpg" for i in range(n)]
    if not all(f.exists() for f in out):
        cmd = ["ffmpeg", "-y", "-v", "error"]
        for i in range(n):
            cmd += ["-ss", f"{start + length * (i + 0.5) / n:.2f}", "-i", str(p)]
        for i in range(n):
            cmd += ["-map", f"{i}:v:0", "-frames:v", "1", "-vf", "scale=1280:-2", "-q:v", "3", str(out[i])]
        subprocess.run(cmd, capture_output=True)
    return [f for f in out if f.exists()]


def small_copy(p, work):
    """1280 px wide JPEG of a still (made once), used by the checks instead of the full-size file."""
    if p.suffix.lower() not in IMG_EXT:
        return p
    out = work / "previews" / f"{p.stem}.jpg"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        run(["ffmpeg", "-y", "-i", str(p), "-vf", "scale='min(1280,iw)':-2", "-q:v", "3", str(out)])
    return out


def text_on_screen(p, start, length, n_frames, work):
    """OCR a few frames; returns the text found (logo, caption, title), or '' when the picture is clean."""
    key = f"T|{p}|{n_frames}"
    if key in PROBES:
        return PROBES[key]
    eng = ocr_engine()
    found = ""
    for tmp in clip_frames(p, start, length, n_frames, work):
        try:
            with LOCKS["ocr"]:
                res, _ = eng(str(tmp))
        except Exception:
            import gc
            gc.collect()
            try:
                with LOCKS["ocr"]:
                    res, _ = eng(str(tmp))
            except Exception:
                found = "(could not be checked)"
                break
        words = [r[1] for r in (res or []) if float(r[2]) >= 0.5 and len(r[1].strip()) >= 2]
        if words:
            found = " ".join(words)[:60]
            break
    PROBES[key] = found
    return found


class Style:
    """CLIP (open model, runs locally with onnxruntime): how well does a picture match the category's
    'should look like' descriptions compared with its 'must not look like' descriptions."""
    REPO, FILES = "Xenova/clip-vit-base-patch32", ["onnx/vision_model_quantized.onnx",
                                                   "onnx/text_model_quantized.onnx", "tokenizer.json"]

    def __init__(self):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        mdir = HERE / "models" / "clip"
        if not all((mdir / f).exists() for f in self.FILES):
            from huggingface_hub import hf_hub_download
            print("downloading the picture-style model (CLIP, about 150 MB, once) ...")
            for f in self.FILES:
                hf_hub_download(self.REPO, f, local_dir=str(mdir))
        opts = ["CPUExecutionProvider"]
        self.vis = ort_session(mdir / self.FILES[0], gpu=False)   # (this quantized model crashes DirectML)
        self.txt = ort_session(mdir / self.FILES[1], gpu=False)
        self.tok = Tokenizer.from_file(str(mdir / self.FILES[2]))
        self.tok.enable_padding(length=77, pad_id=49407)
        self.tok.enable_truncation(77)
        self.cache = {}
        self.mean = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
        self.std = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)

    def texts(self, prompts):
        import numpy as np
        key = tuple(prompts)
        if key not in self.cache:
            ids = np.array([e.ids for e in self.tok.encode_batch(list(prompts))], np.int64)
            t = self.txt.run(None, {"input_ids": ids})[0]
            self.cache[key] = t / np.linalg.norm(t, axis=1, keepdims=True)
        return self.cache[key]

    def score(self, image_path, good, bad):
        """-> (share of 'good' in the worst of three crops (left/centre/right), closest 'bad' description)"""
        import numpy as np
        from PIL import Image
        text, n_good, labels = self.texts(list(good) + list(bad)), len(good), list(good) + list(bad)
        im = Image.open(image_path).convert("RGB")
        w, h = im.size
        f = 224 / min(w, h)
        im = im.resize((max(224, round(w * f)), max(224, round(h * f))), Image.BICUBIC)
        w, h = im.size
        y = (h - 224) // 2
        crops = [im.crop((x, y, x + 224, y + 224)) for x in (0, (w - 224) // 2, w - 224)]
        a = np.stack([((np.asarray(c, np.float32) / 255 - self.mean) / self.std).transpose(2, 0, 1) for c in crops])
        e = self.vis.run(None, {"pixel_values": a})[0]
        e /= np.linalg.norm(e, axis=1, keepdims=True)
        logits = 100 * e @ text.T
        p = np.exp(logits - logits.max(axis=1, keepdims=True))
        p /= p.sum(axis=1, keepdims=True)
        share = p[:, :n_good].sum(axis=1)
        worst = int(np.argmin(share))
        bad_label = labels[n_good + int(np.argmax(p[worst, n_good:]))]
        return float(share[worst]), bad_label


    def embed(self, image_path):
        """CLIP fingerprint of the centre of a picture (unit vector): near-identical pictures are close to 1."""
        import numpy as np
        from PIL import Image
        im = Image.open(image_path).convert("RGB")
        w, h = im.size
        f = 224 / min(w, h)
        im = im.resize((max(224, round(w * f)), max(224, round(h * f))), Image.BICUBIC)
        w, h = im.size
        c = im.crop(((w - 224) // 2, (h - 224) // 2, (w - 224) // 2 + 224, (h - 224) // 2 + 224))
        a = ((np.asarray(c, np.float32) / 255 - self.mean) / self.std).transpose(2, 0, 1)[None]
        e = self.vis.run(None, {"pixel_values": a})[0][0]
        return e / np.linalg.norm(e)


STYLE = []
DUP_SIM = 0.88          # measured: same scene / same photo series 0.88-0.98, different scenes about 0.7
_VEC = {}


def picture_vec(p, work):
    """Fingerprint of a clip (its middle frame) or a photo; None without the CLIP model."""
    if not STYLE:
        return None
    if p not in _VEC:
        try:
            if p.suffix.lower() in IMG_EXT:
                f = small_copy(p, work)
            else:
                start = CLIP_START.get(p, 0.0)
                f = clip_frames(p, start, max(1.0, (duration(p) - start) * 0.85), 3, work)[1]
            _VEC[p] = STYLE[0].embed(f)
        except Exception:
            _VEC[p] = None
    return _VEC[p]


def dedupe(paths, work, also=()):
    """Keep the order, drop a picture that looks nearly the same as one kept before it (or as one in 'also',
    e.g. the clips of other sections) - Commons has whole series of the same scene."""
    keep, vecs = [], [v for v in (picture_vec(p, work) for p in also) if v is not None]
    for p in paths:
        v = picture_vec(p, work)
        if v is not None and any(float(v @ u) >= DUP_SIM for u in vecs):
            continue
        keep.append(p)
        if v is not None:
            vecs.append(v)
    return keep

# Objects that must never be on screen (COCO class names, found by the object detector).
VEHICLES = ["car", "bus", "truck", "motorbike", "bicycle", "train", "aeroplane"]   # names as the model uses them
MODERN_OBJECTS = VEHICLES + ["traffic light", "stop sign", "parking meter", "fire hydrant", "cell phone", "laptop",
                             "tvmonitor", "keyboard", "mouse", "remote", "microwave", "refrigerator", "toaster",
                             "hair drier"]


class Objects:
    """RT-DETR object detector (open model, Apache-2.0, runs locally): finds cars, planes, phones, people ..."""
    REPO, FILES = "onnx-community/rtdetr_r18vd", ["onnx/model.onnx", "config.json"]

    def __init__(self):
        import onnxruntime as ort
        mdir = HERE / "models" / "rtdetr"
        if not all((mdir / f).exists() for f in self.FILES):
            from huggingface_hub import hf_hub_download
            print("downloading the object detector (RT-DETR, about 80 MB, once) ...")
            for f in self.FILES:
                hf_hub_download(self.REPO, f, local_dir=str(mdir))
        self.sess = ort_session(mdir / self.FILES[0])
        cfg = json.loads((mdir / self.FILES[1]).read_text(encoding="utf-8"))
        self.labels = {int(k): v for k, v in cfg["id2label"].items()}
        unknown = [n for n in MODERN_OBJECTS + ["person"] if n not in self.labels.values()]
        if unknown:
            sys.exit(f"Internal check failed: the object detector does not know {unknown}. Please report this.")

    def find(self, image_path, min_score=0.5):
        """-> [(name, score, share of the picture)]"""
        import numpy as np
        from PIL import Image
        im = Image.open(image_path).convert("RGB").resize((640, 640), Image.BILINEAR)
        a = (np.asarray(im, np.float32) / 255).transpose(2, 0, 1)[None]
        logits, boxes = self.sess.run(None, {"pixel_values": a})
        prob = 1 / (1 + np.exp(-logits[0]))
        out = []
        for i in range(prob.shape[0]):
            c = int(prob[i].argmax())
            if prob[i, c] >= min_score:
                out.append((self.labels.get(c, str(c)), float(prob[i, c]), float(boxes[0, i, 2] * boxes[0, i, 3])))
        return out


OBJECTS = []
# Words you can write in forbid:/allow: (English or Turkish) -> the detector's class names
OBJECT_WORDS = {
    "car": ["car"], "cars": ["car"], "araba": ["car"], "otomobil": ["car"],
    "bus": ["bus"], "otobüs": ["bus"], "truck": ["truck"], "kamyon": ["truck"], "kamyonet": ["truck"],
    "motorcycle": ["motorbike"], "motorbike": ["motorbike"], "motosiklet": ["motorbike"],
    "bicycle": ["bicycle"], "bike": ["bicycle"], "bisiklet": ["bicycle"], "train": ["train"], "tren": ["train"],
    "plane": ["aeroplane"], "airplane": ["aeroplane"], "aeroplane": ["aeroplane"], "uçak": ["aeroplane"],
    "phone": ["cell phone"], "smartphone": ["cell phone"], "cell phone": ["cell phone"], "telefon": ["cell phone"],
    "computer": ["laptop", "keyboard", "mouse", "tvmonitor"], "pc": ["laptop", "keyboard", "mouse", "tvmonitor"],
    "laptop": ["laptop"], "bilgisayar": ["laptop", "keyboard", "mouse", "tvmonitor"],
    "tv": ["tvmonitor"], "television": ["tvmonitor"], "televizyon": ["tvmonitor"], "screen": ["tvmonitor"],
    "traffic light": ["traffic light"], "trafik lambası": ["traffic light"],
    "vehicles": VEHICLES, "taşıt": VEHICLES, "taşıtlar": VEHICLES, "modern": MODERN_OBJECTS,
    "modern objects": MODERN_OBJECTS, "modern eşya": MODERN_OBJECTS,
}


def object_names(text):
    """'car, uçak, phone' -> detector class names (unknown words are reported once)."""
    names = []
    for w in [x.strip().lower() for x in str(text or "").split(",") if x.strip()]:
        if w in OBJECT_WORDS:
            names += OBJECT_WORDS[w]
        elif w in MODERN_OBJECTS:
            names.append(w)
        elif w not in ("person", "people", "insan", "kalabalık", "crowd", "none", "yok"):
            print(f"Note: '{w}' is not an object the detector knows (it knows e.g. car, plane, phone, computer, tv)")
    return names


def forbidden_objects(image_path, category=None):
    """Objects this video must not show (preset + [SETTINGS] forbid/allow) -> short reason, or ''."""
    if not OBJECTS:
        return ""
    found = OBJECTS[0].find(image_path)
    hits = sorted({n for n, sc, area in found if n in RULES["forbid"] and area >= 0.002})   # ignore tiny specks
    if hits:
        return ", ".join(hits)
    people = [area for n, sc, area in found if n == "person" and area >= 0.002]
    if RULES["people"] == "crowd" and len(people) >= 4:
        return "crowd of people"
    if RULES["people"] == "none" and any(area >= 0.05 for area in people):
        return "person"
    return ""


# Things the object detector has no class for (it knows 80 everyday objects), asked to the CLIP model instead.
# Tested on the clips a frame scan caught by eye (Yıldızlar, 13 Oct): above 0.6 it finds a clock tower, a monk,
# a person before a city, a fantasy alien world, car light trails - and no real night sky, nebula or landscape.
# It does NOT see a few lit houses in a corner; the contact sheet (kontrol_sayfasi.html) is for that.
CONCEPTS = {
    "a building": ["a building", "a house", "a cabin", "a tower", "a clock tower", "a castle", "a church",
                   "a wooden pier", "a bridge"],
    "city lights": ["a city at night", "city lights", "street lights", "a village with lit windows",
                    "car light trails on a road"],
    "a person": ["a person", "a silhouette of a person", "a man standing", "a monk meditating", "people"],
    "a collage": ["a collage of many photos", "a grid of pictures"],
    "science fiction": ["a science fiction warp speed tunnel", "a fantasy alien world with waterfalls",
                        "a video game scene"],
    # history videos: another country or century (AI pictures of the Nefertiti video, 29 Oct)
    "another place or time": ["the great wall of china", "a christian cross in the sky", "a medieval european street",
                              "a woman with blonde curly hair", "a fairytale princess with blonde hair and a tiara",
                              "a european queen in a ball gown", "a victorian horse carriage",
                              "a book with printed pages", "a greek temple with a triangular roof", "an asian temple"],
    # stock clips too: American desert scenery found for 'desert valley' (Tutankamon test, 30 Oct)
    "another country's landscape": ["a red rock canyon in arizona", "a joshua tree"],
}
CONCEPT_NEUTRAL = ["a starry night sky", "the milky way", "a nebula in space", "a galaxy", "the sun in space",
                   "a planet in space", "a black hole", "northern lights over mountains", "a full moon over a lake",
                   "a mountain at night", "a dark forest at night", "the ocean at night", "sand dunes", "a comet",
                   "star trails", "an exploding star", "clouds at sunset", "a lake at night", "trees at night",
                   "a rocky beach at night", "glowing gas clouds", "a forest in daylight", "a river", "a waterfall",
                   "wild animals", "a flower meadow", "a coral reef", "a volcano", "ancient ruins", "a painting",
                   "an ancient egyptian temple with columns", "egyptian hieroglyphs carved in stone",
                   "an ancient egyptian statue", "an egyptian queen", "the nile river", "a clay tablet"]
CONCEPT_MIN = 0.6
# which groups count in which kind of video (history videos may show buildings and people)
CONCEPT_CATS = {"a building": ("sleep_space", "nature", "prehistory"), "city lights": ("sleep_space", "nature", "prehistory"),
                "a person": None, "a collage": "all", "science fiction": ("nature", "prehistory", "history", "ancient", "egypt"),
                "another place or time": ("egypt",), "another country's landscape": ("egypt",)}
# groups only for pictures WE drew: a real 1922 dig photo is 'another century' too (Tutankamon test, 30 Oct)
CONCEPT_DRAWN_ONLY = {"another place or time"}


def forbidden_concept(image_path, category, drawn=False):
    """CLIP: does the picture show a building, city lights, a person, a collage or science fiction (where the
    video must not)? -> short reason, or ''. A person counts only when the video allows no people.
    drawn: an AI picture (only those are checked for another country or century)."""
    if not STYLE:
        return ""
    groups = [g for g, cats in CONCEPT_CATS.items()
              if (cats == "all" or (cats is None and RULES["people"] == "none") or (cats and category in cats))
              and (drawn or g not in CONCEPT_DRAWN_ONLY)]
    if category == "sleep_space":
        groups.append("science fiction")            # a fantasy world or warp tunnel is not 'space' either
    if not groups:
        return ""
    import numpy as np
    from PIL import Image
    labels = [p for g in groups for p in CONCEPTS[g]] + CONCEPT_NEUTRAL
    owner = {p: g for g in groups for p in CONCEPTS[g]}
    im = Image.open(image_path).convert("RGB")
    w, h = im.size
    f = 224 / min(w, h)
    sm = im.resize((max(224, round(w * f)), max(224, round(h * f))), Image.BICUBIC)
    sw = sm.size[0]
    crops = [sm.crop((x, 0, x + 224, 224)) for x in (0, (sw - 224) // 2, sw - 224)] + [im.resize((224, 224), Image.BICUBIC)]
    a = np.stack([((np.asarray(c, np.float32) / 255 - STYLE[0].mean) / STYLE[0].std).transpose(2, 0, 1) for c in crops])
    with LOCKS["clip"]:
        text = STYLE[0].texts(labels)
        e = STYLE[0].vis.run(None, {"pixel_values": a})[0]
    e /= np.linalg.norm(e, axis=1, keepdims=True)
    lg = 100 * e @ text.T
    p = np.exp(lg - lg.max(axis=1, keepdims=True))
    p /= p.sum(axis=1, keepdims=True)
    best, why = 0.0, ""
    for row in p:
        for g in groups:
            s = float(sum(row[i] for i, lab in enumerate(labels) if owner.get(lab) == g))
            if s > best:
                best, why = s, g
    return f"looks like {why}" if best >= CONCEPT_MIN else ""


def turns_bright(p):
    """A night timelapse that ends in daylight (or a flash): the brightest second is far above the clip's
    usual brightness. -> (usual, brightest) or None.  (pixabay_409: about 25 for 12 s, then 114)"""
    key = f"J2|{p}"
    if key not in PROBES:
        # key frames only (about one per second or two): decoding every frame of a 4K clip took ~15 s per clip
        r = subprocess.run(["ffmpeg", "-hide_banner", "-skip_frame", "nokey", "-i", str(p), "-vf",
                            "scale=320:-2,signalstats,metadata=print",
                            "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
        y = sorted(float(x) for x in re.findall(r"YAVG=([\d.]+)", r.stderr))
        PROBES[key] = [y[len(y) // 2], y[-1]] if y else [0, 0]
    usual, top = PROBES[key]
    return (usual, top) if top >= 80 and top > 3 * max(usual, 1) else None


def style_check(p, start, length, n, work, min_score, good, bad):
    """Lowest style score over n frames of a clip (or the still itself). -> (score, reason)"""
    key = f"C|{short_hash(*good, '|', *bad)}|{p}"
    if key in PROBES:
        return tuple(PROBES[key])
    if not STYLE:
        return 1.0, ""
    if p.suffix.lower() in IMG_EXT:
        images = [small_copy(p, work)]
    else:
        frames_ = clip_frames(p, start, length, SHARED_N[0], work)
        images = frames_[len(frames_) // (2 * n)::max(1, len(frames_) // n)][:n] or frames_[:n]
    worst = (1.0, "")
    for f in images:
        sc = STYLE[0].score(f, good, bad)
        if sc[0] < worst[0]:
            worst = sc
        if worst[0] < min_score:
            break
    PROBES[key] = list(worst)
    return worst


class Quality:
    style = None                                    # (good, bad) of the section being filled

    def precheck(self, url, local):
        """Cheap test on a preview picture, so obviously unsuitable videos are never downloaded."""
        key = f"PRE|{short_hash(url, *(self.style or ([], []))[0], '|', *(self.style or ([], []))[1], self.max_bright, self.max_high, *sorted(RULES['forbid']), RULES['people'], 'K2', CONCEPT_MIN, self.category)}"
        if key in PROBES:
            return PROBES[key]
        why = ""
        try:
            if not local.exists():
                local.parent.mkdir(parents=True, exist_ok=True)
                local.write_bytes(http_get(url, timeout=30).content)
            avg, high = brightness(local)
            if (self.max_bright and avg > self.max_bright * 1.15) or (self.max_high and high > min(250, self.max_high * 1.1)):
                why = f"too bright, {avg:.0f}"
            elif self.min_high and high < self.min_high * 0.8:
                why = "too dark"
            if not why and OBJECTS:
                why = forbidden_objects(local)
            if not why and STYLE:
                why = forbidden_concept(local, self.category)
            if not why and STYLE and self.style_min and self.style:
                sc, label = STYLE[0].score(local, *self.style)
                # a thumbnail is small by nature: 'low resolution / blurry / pixelated' is judged later on the
                # real file (it threw away a third of good space clips on 14 Oct)
                low_res = any(w in label for w in ("low resolution", "blurry", "pixelated", "noisy"))
                if sc < self.style_min * 0.8 and not low_res:
                    why = f"looks like '{label}'"
        except Exception as e:
            why = ""                                 # preview missing: decide after download
        PROBES[key] = why
        return why

    def __init__(self, a):
        self.min_width = a.min_width
        self.min_img_w = a.min_img_width
        self.img_aspect = (1.74, 1.81) if a.strict_169 else (a.img_aspect, 2.4)
        self.max_bright = a.max_brightness
        self.max_high = a.max_highlights
        self.min_high = a.min_highlights
        self.max_blur = a.max_blur
        self.min_painting_w = a.min_painting_width
        self.painting_bright = a.painting_brightness
        self.style_min = a.style_min
        self.category = a.category
        self.min_w = a.min_width
        self.no_animation = a.category in ("history", "ancient")
        self.preview_mode = getattr(a, "preview_first", False)
        self.mix_stills = a.mix_stills
        self.category = a.category
        self.painting_aspect = 1.25
        self.min_bpp = a.min_img_bytes
        self.ocr_frames = a.ocr_frames
        SHARED_N[0] = a.ocr_frames or 8
        self.work = Path(a.work)

    def video_ok(self, w, h):
        """Full HD or better, 16:9 only (downloads: any copy >= --min-width; 2K is preferred while choosing)."""
        return w >= self.min_width and h >= self.min_width * 9 / 16 - 1 and abs(w / max(h, 1) - ASPECT) <= 0.02

    def still_ok(self, w, h):
        """Wide enough that the 16:9 crop is still sharp while zooming, and not too far from 16:9."""
        lo, hi = self.img_aspect
        return lo <= w / max(h, 1) <= hi and min(w, h * ASPECT) >= self.min_img_w and w * h <= 250e6

    def painting_ok(self, w, h):
        """Commons paintings/photos: landscape, and the 16:9 crop at least --min-painting-width wide.
        Upright photos too (every free photo of the Nefertiti bust is upright): the montage shows them whole
        on a blurred copy of themselves, so they only need to be tall enough for a 1080 p frame."""
        if w / max(h, 1) < self.painting_aspect:
            return h >= UPRIGHT_MIN_H
        return min(w, h * ASPECT) >= self.min_painting_w

    def still_sharp(self, size, w, h):
        """A big picture saved as a tiny file is blurry or blocky: check bytes per pixel."""
        return size / max(w * h, 1) >= self.min_bpp


def sharpest(files):
    """Largest copy up to Full HD: the video is made in 1080p, a 4K file is 3-4x the download for little gain."""
    small = [f for f in files if (f.get("width") or 0) <= 1920]
    return max(small or files, key=lambda f: f.get("width") or 0)


def blur(p, start, length):
    """Average blur of 6 frames at 1080p (FFmpeg blurdetect; higher = blurrier, about 3.5-4.5 is sharp)."""
    key = f"B|{p}"
    if key not in PROBES:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-ss", f"{start:.2f}", "-i", str(p), "-t", f"{length:.2f}",
                            "-vf", f"fps={6 / max(length, 1):.4f},scale=1920:-2,blurdetect=block_width=32:block_height=32",
                            "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
        m = re.findall(r"blur mean: ([\d.]+)", r.stderr)
        PROBES[key] = float(m[-1]) if m else 0.0
    return PROBES[key]


def permanent_reject(p, q):
    """True when a clip failed a check that does not depend on the video (text/logo, blur, size)."""
    if p.suffix.lower() not in IMG_EXT and not q.video_ok(*probe_dims(p)):
        return True
    if PROBES.get(f"T|{p}|{q.ocr_frames}"):
        return True
    return bool(q.max_blur and PROBES.get(f"B|{p}", 0) > q.max_blur)


def _locked(fn, lock):
    def w(*args, **kw):
        with lock:
            return fn(*args, **kw)
    return w


Style.score = _locked(Style.score, LOCKS["clip"])
Objects.find = _locked(Objects.find, LOCKS["obj"])
Style.embed = _locked(Style.embed, LOCKS["clip"])


def cut_end_card(p):
    """ESA/Hubble videos end with a ~3 s black card ('esa www.spacetelescope.org'); others fade to black.
    The last 6 s are sampled 4x a second: when the picture drops to a dark level and stays there until the
    end, that tail is cut off the file (stream copy, no re-encoding). The text check samples too few frames
    to see a 3 s card, and a clip shown a bit longer reaches it."""
    key = f"E|{p}"
    if key in PROBES or p.suffix.lower() in IMG_EXT:
        return
    PROBES[key] = 0.0
    d = duration(p)
    if d < 8:
        return
    r = subprocess.run(["ffmpeg", "-hide_banner", "-sseof", "-6", "-i", str(p), "-vf",
                        "fps=4,scale=320:-2,format=yuv420p,signalstats,metadata=print:key=lavfi.signalstats.YAVG",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    y = [float(x) for x in re.findall(r"YAVG=([\d.]+)", r.stderr)]
    if len(y) < 12:
        return
    cut = None
    for i in range(4, len(y) - 3):                          # the dark tail must last at least 1 s
        before = sorted(y[:i])[len(y[:i]) // 2]
        if max(y[i:]) < min(25.0, before * 0.6):
            cut = i
            break
    if cut is None:
        return
    keep = d - (len(y) - cut) / 4 - 0.3
    tmp = p.with_name(p.stem + "_trim" + p.suffix)
    run(["ffmpeg", "-y", "-v", "error", "-i", str(p), "-t", f"{keep:.2f}", "-map", "0", "-c", "copy", str(tmp)])
    tmp.replace(p)
    for k in [k for k in PROBES if str(p) in k.split("|") and not k.startswith("E|")]:
        del PROBES[k]                                        # measured on the longer file
    PROBES[key] = round(d - keep, 2)
    print(f"      end card / fade-out cut off ({d - keep:.1f} s): {p.name}")


def clip_length(p, q):
    """Usable seconds of a downloaded file (inf for stills), or 0 if it fails a quality check."""
    w, h = probe_dims(p)
    still = p.suffix.lower() in IMG_EXT
    if p.name.startswith("commonsimg_"):
        if not q.painting_ok(w, h):
            return 0
    elif not (q.still_ok(w, h) and q.still_sharp(p.stat().st_size, w, h) if still else q.video_ok(w, h)):
        return 0
    if not still:
        cut_end_card(p)
    d = math.inf if still else duration(p)
    if d < 4:
        return 0
    if not still and d > 20 and not p.stem.endswith("_cut"):   # skip intro/title (first 15 %) and credits
                                                # (last 10 %) - a _cut part is already past the intro
        CLIP_START[p] = d * 0.15
        d *= 0.75
    avg, high = brightness(p)
    max_bright, max_high = q.max_bright, q.max_high
    if p.name.startswith("commonsimg_") and q.painting_bright:   # paintings are darkened later anyway
        max_bright, max_high = q.painting_bright, 245
    if q.min_high and high < q.min_high:
        print(f"      skip (too dark / nearly empty: highlights {high:.0f}): {p.name}")
        return 0
    if (max_bright and avg > max_bright) or (max_high and high > max_high):
        print(f"      skip (too bright: average {avg:.0f}, highlights {high:.0f}): {p.name}")
        return 0
    if not still and q.max_blur and p not in PREVIEW_OF:      # sharpness is judged on the 4K file later
        b = blur(p, CLIP_START.get(p, 0.0), d)
        if b > q.max_blur:
            print(f"      skip (blurry or upscaled, blur {b:.1f}): {p.name}")
            return 0
    if q.ocr_frames:
        txt = text_on_screen(p, CLIP_START.get(p, 0.0), 0 if still else d, q.ocr_frames, q.work)
        if txt:
            print(f"      skip (text/logo on screen: '{txt}'): {p.name}")
            return 0
    if OBJECTS:
        key = f"O|{short_hash(*sorted(RULES['forbid']), RULES['people'])}|{p}"
        if key not in PROBES:
            PROBES[key] = ""
            frames_ = clip_frames(p, CLIP_START.get(p, 0.0), 0 if still else d, SHARED_N[0], q.work)
            for f in frames_[::max(1, len(frames_) // 4)][:4]:
                why = forbidden_objects(f, q.category)
                if why:
                    PROBES[key] = why
                    break
        if PROBES[key]:
            print(f"      skip (not allowed in this video: {PROBES[key]}): {p.name}")
            return 0
    if STYLE:                                   # buildings, city lights, collage, fantasy: things with no detector class
        key = f"K2|{q.category}|{RULES['people']}|{CONCEPT_MIN}|{len(CONCEPTS)}|{p}"   # (new groups: check again)
        if key not in PROBES:
            PROBES[key] = ""
            frames_ = clip_frames(p, CLIP_START.get(p, 0.0), 0 if still else d, SHARED_N[0], q.work)
            for f in frames_[::max(1, len(frames_) // 4)][:4]:
                why = forbidden_concept(f, q.category)
                if why:
                    PROBES[key] = why
                    break
        if PROBES[key]:
            print(f"      skip ({PROBES[key]}): {p.name}")
            return 0
    if not still:
        jump = turns_bright(p)
        if jump:
            print(f"      skip (turns bright: usually {jump[0]:.0f}, then {jump[1]:.0f}): {p.name}")
            return 0
    return d
