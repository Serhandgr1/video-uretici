#!/usr/bin/env python3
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

# Titles/keywords that point to talking heads, text on screen or off-topic pictures (NASA / Commons).
BLOCK_WORDS = [
    "interview", "briefing", "press", "conference", "webinar", "lecture", "podcast", "panel", "ceremony", "award",
    "q ?& ?a", "what'?s up", "explain", "tutorial", "behind the scenes", "town hall", "update", "live", "launch",
    "rocket", "astronaut", "crew", "employee", "meeting", "visit", "portrait", "headshot", "team", "engineer",
    "technician", "facility", "test", "construction", "mission control", "clean ?room", "logo", "infographic",
    "diagram", "chart", "graph", "annotated", "labell?ed", "compass", "scale bar", "spectrum", "sonif", "caption",
    "subtitle", "countdown", "news", "reporter", "student", "teacher", "museum", "circled", "arrow",
    "astrophysicist", "scientist", "professor", "presenter", "host", "severe", "hurricane", "storm", "smoke",
    "wildfire", "tornado", "flood", "monitor", "weather", "forecast", "dome", "fisheye", "fulldome", "planetarium",
    "360", "vr", "equirectangular", "simulation", "magnetic field", "colou?r ?bar",
]


def compile_block(allow=()):
    return re.compile(r"\b(" + "|".join(w for w in BLOCK_WORDS if w not in allow) + ")", re.I)


BLOCK = compile_block()

# Category presets. Anything here can still be changed in the script's [SETTINGS | ...] line or on the command line.
PROFILES = {
    "sleep_space": {
        "query": FALLBACK_QUERIES,
        "source": "pixabay,pexels,images", "mix_stills": True, "max_stills": 2,
        "max_brightness": 60, "max_highlights": 105, "dim": True, "drone": "none",
        "ambient": ["soft night wind", "night ambience"], "allow": [],
        # decorative graphics that are tagged 'stars' / 'space' but are not space footage
        "avoid": ["particles", "particle", "wallpaper", "design", "graphic", "graphics", "motion graphics",
                  "glitter", "sparkle", "sparkles", "bokeh", "abstract background", "confetti", "christmas",
                  "intro", "logo reveal", "title", "text"],
        "music_queries": ["ambient space music", "calm ambient pad", "ambient drone music"], "music_style": "lydian",
        "objects": "vehicles", "people": "none",
        "clip_good": ["a starry night sky", "a nebula in space", "a galaxy", "the earth seen from space at night",
                      "the milky way over a dark landscape", "a calm dark night scene"],
        "clip_bad": ["a bright sunny daytime scene", "a busy city street", "people", "a cartoon or 3d render",
                     "a diagram or chart with text", "a horror scene",
                     "an object inside a glass bottle or jar on a table", "a room or a table indoors",
                     "a microscope view of cells, bubbles or liquid", "abstract colorful bubbles",
                     "golden glitter particles on a black background", "a decorative motion graphics wallpaper"],
    },
    "nature": {
        "query": "forest night, ocean waves night, misty mountains, calm lake night, starry night sky, moonlight forest",
        "source": "pixabay,pexels",
        "max_brightness": 60, "max_highlights": 105, "dim": True, "drone": "none",
        "ambient": ["forest night ambience", "soft wind"], "allow": [], "avoid": ["city", "building", "car", "road"],
        "music_queries": ["calm ambient piano", "soft ambient music", "relaxing ambient"], "music_style": "pentatonic",
        "objects": "vehicles", "people": "none",
        "clip_good": ["a calm forest at night", "calm ocean waves at night", "misty mountains at dusk",
                      "a quiet lake in the evening", "moonlight over nature", "a starry sky over a landscape"],
        "clip_bad": ["a city", "people", "cars or traffic", "a bright sunny day at the beach", "a cartoon or 3d render",
                     "a horror scene", "text or a logo"],
    },
    "history": {
        "query": "ottoman mosque, mosque dome interior, ottoman tiles, islamic calligraphy, hagia sophia, "
                 "topkapi palace, candle light, old manuscript",
        "source": "pixabay,pexels,commons_images", "max_stills": 1, "min_highlights": 35,
        "max_brightness": 150, "max_highlights": 235, "dim": True, "drone": "none",
        "ambient": ["fireplace crackle", "soft wind", "candle"],
        "music_queries": ["ney solo", "oud solo", "ney flute", "oud taksim"], "music_style": "hicaz",
        "objects": "modern", "people": "crowd",
        "painting_brightness": 170,
        "clip_good": ["a historical painting", "an old Ottoman mosque", "an old manuscript with calligraphy",
                      "a candle in a dark old room", "old historic architecture at night",
                      "an orientalist painting of Istanbul", "a medieval castle"],
        "clip_bad": ["a large modern cruise ship, ferry or motor boat", "a modern city street with cars", "a modern building or skyscraper",
                     "an electric light bulb or chandelier", "a crowd of people at a festival",
                     "a modern bookshelf with new books", "a highway or bridge with traffic", "a cartoon or 3d render",
                     "a horror scene", "a painting in a golden picture frame hanging on a museum wall", "christmas decorations and ornaments"],
        "allow": ["museum", "portrait", "ceremony", "visit", "construction"],
        # the narration is about the past: no modern city, traffic or tourists
        "avoid": ["bridge", "skyscraper", "modern", "traffic", "car", "cars", "ferry", "tourist", "tourists",
                  "highway", "office", "neon", "metro", "tram", "bus", "cityscape", "downtown", "business",
                  "aerial", "drone", "skyline", "nightlife", "city lights", "airplane", "plane",
                  "cartoon", "animation", "animated", "anime", "fantasy", "game", "sci fi", "futuristic"],
    },
}
PROFILES["ancient"] = {
    "query": "ancient ruins, ancient greek temple, roman ruins, pyramids egypt, classical painting antiquity, "
             "ancient statue, ancient columns",
    "source": "pixabay,pexels,commons_images", "max_stills": 1, "min_highlights": 35,
    "max_brightness": 150, "max_highlights": 235, "dim": True, "drone": "none", "painting_brightness": 170,
    "ambient": ["soft wind", "fireplace crackle"],
    "allow": ["museum", "visit", "construction"],
    "avoid": PROFILES["history"]["avoid"] + ["tourist", "tourists", "selfie"],
    "music_queries": ["lyre", "harp ambient", "ancient music ambient"], "music_style": "dorian",
    "objects": "modern", "people": "crowd",
    "clip_good": ["ancient ruins", "an ancient Greek temple", "Roman ruins and columns", "the pyramids of Egypt",
                  "a classical painting of antiquity", "an ancient marble statue", "an ancient amphitheatre at dusk"],
    "clip_bad": ["a large modern cruise ship, ferry or motor boat", "a modern city", "cars or traffic", "tourists taking photos", "a modern building",
                 "an electric light", "a cartoon or 3d render", "a horror scene",
                 "a painting in a golden picture frame hanging on a museum wall", "christmas decorations and ornaments"],
}
PROFILES["prehistory"] = {
    # deep time: early Earth, primeval forests, volcanoes, fossils, dinosaurs - no people, nothing modern
    "query": "foggy forest, fern forest, volcano night, lava flow, earth from space, ocean waves night, "
             "misty mountains, starry night sky",
    "source": "pixabay,pexels,images,commons_images", "mix_stills": True, "max_stills": 2,
    "max_brightness": 80, "max_highlights": 190, "dim": True, "drone": "none",
    "ambient": ["forest wind", "ocean waves"],
    "allow": ["museum"],
    "avoid": ["city", "building", "car", "road", "tourist", "tourists", "modern", "cartoon", "anime", "toy",
              "plastic", "lego", "skyscraper", "traffic"],
    "music_queries": ["ambient nature music", "calm ambient pad", "soft ambient music"], "music_style": "pentatonic",
    "objects": "modern", "people": "none",
    "clip_good": ["a primeval forest with giant ferns in fog", "ancient untouched wild nature", "a volcano or glowing lava at night",
                  "the earth seen from space", "a fossil in stone", "waves on an empty ancient coastline",
                  "a dinosaur in a prehistoric landscape", "misty ancient mountains"],
    "clip_bad": ["a large modern cruise ship, ferry or motor boat", "a modern city", "people", "cars or roads", "a modern building", "a cartoon for children",
                 "a plastic toy", "text or a diagram", "a horror scene", "a museum hall with visitors"],
}
PROFILES["modern"] = {
    "query": "modern city night, people using smartphone, office with computers, city traffic at night, "
             "modern technology, modern apartment",
    "source": "pixabay,pexels",
    "max_brightness": 140, "max_highlights": 230, "dim": False, "drone": "none",
    "ambient": ["city night ambience", "soft rain"],
    "allow": ["press", "news", "team", "employee", "meeting", "engineer", "technician", "test", "construction", "monitor"],
    "avoid": ["ancient", "medieval", "ruins", "stone age", "prehistoric", "dinosaur", "castle", "historical", "vintage"],
    "music_queries": ["calm ambient piano", "lofi ambient", "soft electronic ambient"], "music_style": "pentatonic",
    "objects": "none", "people": "allow",
    "clip_good": ["modern city life", "people using smartphones", "an office with computers", "modern technology",
                  "a city street with cars at night", "a modern apartment interior", "a busy modern train station"],
    "clip_bad": ["ancient ruins", "stone age cave people", "a medieval castle", "a historical painting",
                 "dinosaurs", "a cartoon or 3d render", "a horror scene"],
}
CATEGORY_WORDS = {
    "prehistory": r"tarih öncesi|tarihöncesi|prehistor|dinozor|dinosaur|fosil|fossil|pangea|pangaea|karbonifer|"
                  r"carbonifer|jura|kretase|cretaceous|jurassic|buz çağı|ice age|trilobit|mamut|mammoth|derin zaman|"
                  r"deep time|süper kıta|supercontinent",
    "history": r"tarih|imparator|krall|sultan|osmanl|bizans|ortaçağ|selçuk|savaş|fetih|hanedan|"
               r"şövalye|kral\b|kraliçe|yüzyıl|empire|king|queen|medieval|dynasty|castle|knight|century|ottoman|history",
    "ancient": r"antik|ilkçağ|roma\b|romal|yunan|helen|mısır|firavun|piramit|sezar|atina|sparta|truva|mezopotamya|"
               r"sümer|babil|ancient|antiquity|roman|greek|egypt|pharaoh|pyramid|caesar|athens|troy|babylon",
    "nature": r"orman|okyanus|deniz|dağ|nehir|göl\b|yağmur|ağaç|kuş|kıta|forest|ocean|sea\b|mountain|river|"
              r"lake|rain|tree|bird|continent|nature|doğa",
    "modern": r"modern|günümüz|teknoloji|akıllı telefon|telefon|internet|bilgisayar|ofis|şehir hayatı|"
              r"sosyal medya|technology|smartphone|computer|office|social media|modern life|21st century",
    "sleep_space": r"yıldız|galaksi|gökada|gezegen|evren|bulutsu|uzay|kara delik|star|galax|planet|univers|"
                   r"nebula|space|cosmic|kozmik",
}


def detect_category(sections):
    """Category whose words appear most often in the text and search terms."""
    text = norm(" ".join(s["text"] + " " + " ".join(s["queries"]) for s in sections))
    scores = {k: len(re.findall(r"\b(?:" + norm(rx) + ")", text)) for k, rx in CATEGORY_WORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "sleep_space", scores


SETTINGS = {}
# People's faces pull the eye in a calm video: never use clips tagged like this (any category).
AVOID_ALWAYS = ["face", "faces", "portrait", "woman", "women", "man", "men", "girl", "boy", "child", "people",
                "person", "crowd", "selfie", "smiling", "smile", "family", "couple", "elderly", "grandmother",
                # nothing scary in a sleep video
                "halloween", "zombie", "zombies", "horror", "scary", "creepy", "spooky", "grave", "graveyard",
                "cemetery", "skull", "skeleton", "ghost", "demon", "monster", "blood", "witch", "haunted", "dead"]
AVOID = re.compile(r"\b(" + "|".join(AVOID_ALWAYS) + r")\b", re.I)


def avoided(text):
    """True if stock tags/titles mention something this category must not show."""
    return bool(AVOID.search(text.replace("-", " ").replace("_", " ")))

# Sounds that would wake people up or do not fit a calm nature/space mood (Freesound names/tags).
SOUND_BLOCK = re.compile(
    r"\b(city|urban|street|traffic|car|cars|road|highway|train|plane|airport|siren|horn|alarm|construction|"
    r"people|crowd|voice|voices|talk|talking|speech|child|children|kid|dog|bark|music|song|beat|drum|"
    r"guitar|piano|scream|explosion|gun|machine|engine|motor|fan|hvac|office|restaurant|cafe|bar)\b", re.I)

# Phrases in NASA descriptions that mean a multi-panel / comparison / labelled image (not one clean picture).
COLLAGE = re.compile(
    r"\b((at|on|to) (the )?(far )?(left|right)\b|(left|right|middle|centre|center|top|bottom|upper|lower)[- ](panel|image|frame|view)|panels?\b|side[- ]by[- ]side|compar(ed|es|ison|ing)|before and after|"
    r"component images|different (instruments|telescopes)|same (galaxy|object|region|nebula|star|area|view) "
    r"(as )?(seen|viewed|shown|imaged)|inset|labell?ed|annotated|collage|montage|sequence of)", re.I)

# (weight, words that trigger the topic (EN + TR, matched at word start), search terms)
TOPICS = [
    (0.6, ["night sky", "gece gökyüzü", "gökyüzü", "samanyolu", "milky way", "starry", "yıldızlı"],
     ["milky way night sky", "night sky stars", "star field"]),
    (1.0, ["interstellar", "yıldızlar ?arası", "boşluk", "vacuum", "vakum", "empt", "atom"],
     ["interstellar medium", "dark nebula", "star field"]),
    (1.2, ["molecular cloud", "moleküler", "dust", "toz", "dark nebula", "karanlık bulutsu", "soğuk bulut", "cold cloud"],
     ["dark nebula", "molecular cloud", "dust pillars"]),
    (0.8, ["cloud", "bulut"], ["nebula", "dark nebula"]),
    (1.2, ["nebul", "bulutsu"], ["nebula", "orion nebula", "carina nebula"]),
    (1.0, ["gravit", "kütle ?çekim", "çekim kuvvet", "collaps", "çök", "pressure", "basınç", "balance", "denge", "tipping"],
     ["star forming region", "pillars of creation", "eagle nebula"]),
    (1.3, ["supernova", "süpernova", "shock", "şok dalga", "explo", "patla", "nudge", "collid", "collision", "çarpış"],
     ["supernova remnant", "crab nebula", "cassiopeia a"]),
    (1.0, ["fragment", "parçala", "pieces", "clump", "kümelen"],
     ["star forming region", "orion nebula", "young star cluster"]),
    (0.9, ["hot", "heat", "sıcak", "ısı", "ısın", "temperature", "infrared", "kızılötesi", "glow", "parıl"],
     ["infrared nebula", "star forming region infrared", "glowing nebula"]),
    (1.3, ["protostar", "proto-star", "ön ?yıldız", "öncü yıldız", "ilkel yıldız", "bebek yıldız", "baby star",
           "young star", "genç yıldız", "core", "çekirdek", "embryo"],
     ["protostar", "young stellar object", "herbig-haro"]),
    (1.3, ["disk", "disc", "spin", "rotat", "dönen", "dönme", "dönüyor", "döndü", "accretion", "yığılma", "girdap", "swirl"],
     ["protoplanetary disk", "accretion disk", "planet forming disk"]),
    (1.4, ["jet", "outflow", "fışkır", "herbig"], ["herbig-haro", "protostar jet", "stellar jet"]),
    (1.0, ["stellar wind", "yıldız rüzgar", "radiation", "radyasyon", "ışınım", "bubble", "kabarcık", "pillar", "sütun"],
     ["pillars of creation", "eagle nebula", "stellar wind bubble"]),
    (1.2, ["fusion", "füzyon", "ignit", "ateşlen", "spark", "kıvılcım", "hydrogen", "hidrojen", "helium", "helyum",
           "nuclear", "nükleer", "tutuş"],
     ["young star", "sun", "solar flare"]),
    (1.0, [r"sun\b", "sunlight", "güneş", "solar"], ["sun", "solar dynamics observatory", "solar flare"]),
    (1.0, ["massive", "büyük kütleli", "giant", r"dev\b", "dwarf", "cüce", "blue star", "mavi yıldız",
           "different sizes", "farklı boyut"],
     ["massive star", "wolf-rayet", "star cluster"]),
    (1.1, ["cluster", "küme", "neighbo", "komşu", "sibling", "pleiades", "ülker"],
     ["star cluster", "open cluster", "pleiades"]),
    (1.1, ["planet", "gezegen", "leftover", "asteroid", "comet", "kuyruklu ?yıldız"],
     ["protoplanetary disk", "planet formation", "earth from space"]),
    (1.0, ["galax", "galaksi", "gökada"], ["spiral galaxy", "galaxy", "andromeda galaxy"]),
    (1.2, ["black hole", "kara delik"], ["black hole", "quasar", "galaxy center"]),
    (0.8, ["earth", "dünya", "yerküre", "kıta", "continent", "pangea"], ["earth from space", "earth at night", "blue marble"]),
    (1.0, ["moon", "dolunay", "ay yüzey", "hilal", "lunar"], ["moon", "lunar surface", "full moon"]),
    (1.2, ["mars"], ["mars surface", "mars"]),
    (1.2, ["jupiter", "jüpiter"], ["jupiter"]),
    (1.2, ["saturn", "satürn"], ["saturn rings", "saturn"]),
    (1.0, ["webb", "hubble", "telescope", "teleskop"], ["james webb", "hubble deep field"]),
    (1.2, ["red giant", "kırmızı dev", "white dwarf", "beyaz cüce", "planetary nebula", "gezegenimsi bulutsu",
           "dying star", "ölen yıldız"],
     ["planetary nebula", "white dwarf", "red giant star"]),
    (1.2, ["neutron star", "nötron yıldız", "pulsar", "magnetar"], ["neutron star", "pulsar", "crab nebula"]),
    (1.2, ["ocean", "okyanus", "deniz", "sea\\b", "dalga", "wave", "kıyı", "shore", "tide", "gelgit"],
     ["ocean waves night", "calm sea night", "waves shore"]),
    (1.2, ["forest", "orman", "ağaç", "tree", "eğrelti", "fern", "yaprak", "leaves"],
     ["forest mist", "foggy forest", "forest trees night"]),
    (1.1, ["mountain", "dağlar", r"dağ\b", "dağın", "vadi", "valley", "peak", "zirve"],
     ["misty mountains", "mountain night sky", "mountain valley fog"]),
    (1.1, ["rain", "yağmur"], ["rain window night", "rain forest"]),
    (1.1, ["river", "nehir", "ırmak", "stream", "dere", "waterfall", "şelale"], ["river night", "forest stream"]),
    (1.1, ["campfire", "kamp ateşi", "ateş", "fire", "ember", "köz"], ["campfire night", "fire embers"]),
    (1.1, ["desert", "çöl", "dune", "kum tepe"], ["desert night sky", "sand dunes night"]),
    (1.1, ["snow", "kar\\b", "karlı", "ice", "buz"], ["snowy forest night", "falling snow night"]),
    (0.6, ["million", "milyon", "billion", "milyar"], ["hubble deep field", "galaxy", "star field"]),
    (0.5, ["sleep", "uyku", "uyu", "goodnight", "good night", "iyi geceler", "rest", "dinlen", "breath", "nefes",
           "relax", "rahat", "welcome", "hoş geldin", "patient", "sabır", "slow", "yavaş"],
     ["milky way night sky", "night sky stars", "star field"]),
    (0.4, ["star", "yıldız"], ["star field", "nebula", "star forming region"]),
    (1.2, ["antik", "ancient", "kadim uygarl", "harabe", "ruin"], ["ancient ruins", "ancient temple", "old stone columns"]),
    (1.3, ["roma", "roman", "sezar", "caesar"], ["roman ruins", "colosseum", "roman forum"]),
    (1.3, ["osmanl", "ottoman", "sultan", "istanbul", "saray"], ["ottoman architecture", "istanbul mosque", "topkapi palace"]),
    (1.3, ["mısır", "egypt", "firavun", "pharaoh", "piramit", "pyramid"], ["pyramids egypt", "ancient egypt temple", "nile river"]),
    (1.3, ["bizans", "byzant"], ["hagia sophia", "byzantine mosaic"]),
    (1.2, ["ortaçağ", "medieval", "kale", "castle", "şövalye", "knight"], ["medieval castle", "castle fog", "old stone wall"]),
    (1.1, ["savaş", "war", "ordu", "army", "battle", "muharebe"], ["old battlefield", "historical painting battle", "ancient helmet"]),
    (1.1, ["kitap", "book", "el yazma", "manuscript", "kütüphane", "library", "yazı", "parşömen"],
     ["old manuscript", "old library", "candle light book"]),
    (1.1, ["harita", "map", "keşif", "explor", "gemi", "ship", "yelken", "sail"], ["old map", "old sailing ship", "compass old map"]),
    (1.0, ["kral", "king", "kraliçe", "queen", "imparator", "emperor", "taht", "throne"], ["historical painting king", "throne room", "crown jewels"]),
]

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

PROBES, META, DISABLED, BLOCKED = {}, {}, set(), []
HERE = Path(__file__).resolve().parent
CLIP_START = {}          # seconds skipped at the start of a video (intro, logo, title card)
# Wikimedia asks for a User-Agent with a way to reach the author; generic ones get "429 Too many requests" sooner
UA = {"User-Agent": "sleep-video-maker/1.1 (https://github.com/Serhandgr1/video-uretici; personal video project)"}
# Commons licences that allow commercial use without share-alike: public domain, CC0, CC BY.
COMMONS_OK = re.compile(r"^(public domain|pd|cc0|cc[ -]?zero|cc[ -]by(?![ -]?(sa|nc|nd))([ -][\d.]+)?)$", re.I)


def norm(s):
    """Lower-case that treats Turkish I/İ/ı and English i alike, so both languages match."""
    return s.replace("İ", "i").replace("I", "i").lower().replace("ı", "i")


TOPIC_RX = [(w, re.compile(r"\b(?:" + "|".join(norm(t) for t in trig) + ")"), q) for w, trig, q in TOPICS]


def run(cmd):
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as e:
        sys.exit(f"Command failed: {' '.join(map(str, cmd))}\n{e.stderr.decode(errors='ignore')[-1500:]}")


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


# ---------- 1. script ----------
def clean_md(s):
    """Remove markdown bold/escapes and HTML entities (&amp;) that editors and chat tools add."""
    s = html.unescape(s).replace("\\", "")
    return re.sub(r"\*+|__", "", s).strip()


def parse_header(h):
    """'SECTION 1: TITLE | video_queries: a, b | ambient_audio: c, d' -> title, video terms, sound terms"""
    parts = [p.strip() for p in h.split("|")]
    title = HEADER_PREFIX.sub("", parts[0]).strip()
    video, ambient, look, not_look = [], [], [], []
    for p in parts[1:]:
        key, sep, val = p.partition(":")
        if not sep:
            key, val = "", p
        vals = [x.strip() for x in val.split(",") if x.strip()]
        key = norm(key).replace(" ", "_")
        if any(k in key for k in ("ambi", "audio", "sound", "ses")):
            ambient += vals
        elif key.startswith(("not_look", "no_look", "avoid_look", "olmasin")):
            not_look += vals
        elif key.startswith(("look", "gorunum", "görünüm", "visual", "gorsel", "görsel")):
            look += vals
        else:                                   # video_queries / queries / arama / plain list
            video += vals
    return title, video, ambient, look, not_look


def parse_script(path):
    raw = [clean_md(l) for l in Path(path).read_text(encoding="utf-8-sig").splitlines()]

    def bracket(s):
        return s[1:-1] if len(s) > 2 and s.startswith("[") and s.endswith("]") else None

    def md_heading(s):
        m = re.match(r"^#{1,3}\s+(.+)$", s)
        return m.group(1) if m else None

    has_brackets = any(bracket(l) is not None for l in raw)
    has_md = not has_brackets and any(md_heading(l) for l in raw)
    has_headers = has_brackets or has_md
    sections, cur = [], None
    for s in raw:
        h = bracket(s) if has_brackets else md_heading(s) if has_md else None
        if h is not None and re.match(r"^\s*(SETTINGS|AYARLAR)\b", h, re.I):
            for part in h.split("|")[1:]:           # [SETTINGS | category: history | voice: ... ]
                key, sep, val = part.partition(":")
                if sep:
                    SETTINGS[norm(key).strip().replace("-", "_").replace(" ", "_")] = val.strip()
            continue
        if h is not None:
            title, video, ambient, look, not_look = parse_header(h)
            cur = {"title": title, "queries": video, "ambient": ambient, "look": look, "not_look": not_look,
                   "lines": []}
            sections.append(cur)
            continue
        if re.fullmatch(r"-{3,}|_{3,}", s):
            if not has_headers:
                cur = None                      # without headers, --- starts a new section
            continue
        if s.startswith("#") or re.match(r"^END OF\b", s, re.I) or re.fullmatch(r"\(.*\)", s):
            continue                            # document title / end marker / stage direction
        if cur is None:
            if has_headers:
                continue                        # title and notes above the first header
            cur = {"title": "", "queries": [], "ambient": [], "look": [], "not_look": [], "lines": []}
            sections.append(cur)
        cur["lines"].append(s)

    out = []
    for sec in sections:
        text = re.sub(r"\n{3,}", "\n\n", "\n".join(sec["lines"])).strip()
        if not text:
            continue
        if not has_headers and len(text.split()) > 400:     # one long block: split by paragraphs
            part = ""
            for para in text.split("\n\n"):
                part += para + "\n\n"
                if len(part.split()) >= 180:
                    out.append(dict(sec, text=part.strip()))
                    part = ""
            if part.strip():
                out.append(dict(sec, text=part.strip()))
        else:
            out.append(dict(sec, text=text))
    for n, s in enumerate(out, 1):
        s["num"] = n
        s["title"] = s["title"] or f"Part {n}"
        s["auto"] = not s["queries"]
        if s["auto"]:
            s["queries"] = auto_queries(s["title"], s["text"])
        del s["lines"]
    return out


def auto_queries(title, text):
    """Pick search terms from the topics the section talks about most."""
    t = norm(f"{title} {title} {text}")         # the title counts double
    scored = sorted(((len(rx.findall(t)) * w, q) for w, rx, q in TOPIC_RX), key=lambda x: -x[0])
    out = []
    for score, qs in scored[:3]:
        if score <= 0:
            break
        out += [q for q in qs if q not in out]
    return out[:7]


def auto_ambient(texts, fallback=None):
    t = norm(" ".join(texts))
    if re.search(r"\b(ocean|sea|wave|shore|okyanus|deniz|dalga)", t):
        return ["ocean waves", "calm sea"]
    if re.search(r"\b(rain|yağmur)", norm(t)):
        return ["gentle rain"]
    if re.search(r"\b(forest|orman|tree|ağaç)", norm(t)):
        return ["forest night ambience", "soft wind trees"]
    return list(fallback or FALLBACK_AMBIENT)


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


def apply_lexicon(text, lex):
    for word, say in lex:
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", say, text, flags=re.I)
    return text


def letters(s):
    return len(re.sub(r"\W", "", norm(s)))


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
    for i, para in enumerate(paras):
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
        if i == len(paras) - 1:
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
    sem = asyncio.Semaphore(4)

    async def one(text, out):
        err = "empty audio"
        async with sem:
            for attempt in range(4):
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
                await asyncio.sleep(3 * (attempt + 1))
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
            if r.status_code == 429:                # free tier: 20 requests per minute
                err = "429 rate limit"
                time.sleep(15)
                continue
            if r.status_code in (400, 401, 403):
                sys.exit(f"Azure Speech refused the request ({r.status_code}): {r.text[:300]}\n"
                         "Check AZURE_SPEECH_KEY / AZURE_SPEECH_REGION and the voice name.")
            r.raise_for_status()
            out.write_bytes(r.content)
            return
        except requests.RequestException as e:
            err = e
            time.sleep(5 * (attempt + 1))
    sys.exit(f"Azure Speech failed: {err}")


def speak_once(text, vdir, a):
    """Audio file for a short text with the current voice settings (used by the pronunciation check)."""
    if a.tts == "azure":
        f = vdir / f"az_{short_hash(a.voice, a.voice_lang, a.rate, a.pitch, a.ellipsis_pause, text)}.wav"
        if not f.exists():
            azure_tts(azure_body(text, a, []), f, a)
        return f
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


def synth_section(num, text, work, a, lex):
    """Voice for one section with real pauses -> (wav whose length is a whole number of video frames,
    length, [(original paragraph, paragraph wav)])."""
    vdir = work / "voice"
    vdir.mkdir(exist_ok=True)
    paras = speech_paragraphs(text, a, lex)
    seq, checks = [], []
    if a.tts == "azure":
        raw_paras = [p for p in text.split("\n\n") if p.strip()]
        for (orig, _, _, pause, _), para in zip(paras, raw_paras):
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
    else:
        files = tts_files([sp for _, sp, _, _, _ in paras], vdir, a)
        for (orig, _, cuts, pause, lead_n), f in zip(paras, files):
            w = vdir / f"{f.stem}_{short_hash(cuts, a.ellipsis_pause, lead_n)}.wav"
            if not w.exists():
                render_paragraph(f, cuts, a.ellipsis_pause, w, lead_n)
            seq += [w, silence(pause, vdir)]
            checks.append((orig, w))
    lst = vdir / f"s{num:02d}.txt"
    write_list(seq, lst)
    raw = vdir / f"s{num:02d}_raw.wav"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:a", "pcm_s16le", str(raw)])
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
        if g.isdigit() or re.fullmatch(r"[\d\s.,]+", g):
            continue                                # the listener wrote a number word as digits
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


def para_files(wav):
    """All cached files behind one paragraph's audio (so it can be recorded again)."""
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
        for i, (orig, wav) in enumerate(checks):
            lang, prob, heard = listen(wav, a.whisper_model)
            bad = compare(orig, heard)
            takes = 1
            if bad and fix:
                # The voice does not read a text the same way every time: record the paragraph again
                # (up to a.voice_retakes times) and keep the take with the fewest wrong words.
                files = para_files(wav)
                best = (len(bad), lang, prob, heard, bad)
                for f in files:
                    shutil.copy(f, f.with_name(f.name + ".best"))
                for _ in range(a.voice_retakes):
                    takes += 1
                    for f in files:
                        f.unlink(missing_ok=True)
                    _, _, new_checks = synth_section(s["num"], s["text"], work, a, lex)
                    l2, p2, h2 = listen(new_checks[i][1], a.whisper_model)
                    b2 = compare(orig, h2)
                    if len(b2) < best[0]:
                        best = (len(b2), l2, p2, h2, b2)
                        for f in files:
                            shutil.copy(f, f.with_name(f.name + ".best"))
                    if not b2:
                        break
                for f in files:                     # put the best take in place
                    b = f.with_name(f.name + ".best")
                    if b.exists():
                        b.replace(f)
                _, lang, prob, heard, bad = best
                synth_section(s["num"], s["text"], work, a, lex)     # section audio with the best takes
            flag = f"   language heard: {lang} ({prob:.0%})" if lang != "tr" or prob < 0.8 else ""
            if takes > 1:
                retakes_log.append(f"[{s['num']}] {orig[:60]}...  {takes} takes -> "
                                   + ("fixed" if not bad else f"{len(bad)} word(s) still differ"))
            if bad or flag:
                report.append(f"[{s['num']}] {orig[:90]}{'...' if len(orig) > 90 else ''}\n   heard: {heard}{flag}")
                for e, g in bad:
                    report.append(f"     '{e}'  ->  heard as '{g or '(nothing)'}'")
                    for w in e.split():
                        problems.setdefault(w, (orig, g))
    path = work.parent / "telaffuz_raporu.txt"
    head = [f"Voice: {a.voice}  rate {a.rate}  pitch {a.pitch}"] + retakes_log + [
            f"{len(problems)} word(s) still heard differently from the text.", ""]
    if fix and problems:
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


def fetch_full(p, q, durs):
    """The 4K file behind a preview copy (downloaded now), checked for sharpness.
    -> (path to use, '' or the reason it was refused)"""
    info = PREVIEW_OF.get(p)
    if not info:
        return p, ""
    full = fetch(info["url"], info["dest"])
    if full is None:
        return None, "file too big"
    PROBES.pop(str(full), None)
    w, h = probe_dims(full)
    if not q.video_ok(w, h):
        return None, f"real size {w}x{h}"
    META[full] = dict(META.get(p, {}))
    durs[full] = durs.get(p) or duration(full)
    if p in CLIP_START:
        CLIP_START[full] = CLIP_START[p]
    if q.max_blur:
        b = blur(full, CLIP_START.get(full, 0.0), min(durs[full], 60))
        if b > q.max_blur:
            REJECTED.add(clip_id(full))
            return None, f"blurry or upscaled at full size (blur {b:.1f})"
    return full, ""
MAX_DOWNLOAD = 300e6           # bytes; longer files are skipped (we only use a few seconds of each clip)


_DEST_LOCKS, _DL_LOCK, _WIKI_LOCK = {}, threading.Lock(), threading.Lock()


def fetch(url, dest):
    """Download to dest (one thread per file; Wikimedia one at a time, 2 s apart)."""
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
    """Can FFmpeg encode H.264 on the AMD graphics card? (tested once)"""
    if not _AMF:
        r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=1920x1080:d=0.2",
                            "-c:v", "h264_amf", "-f", "null", "-"], capture_output=True)
        _AMF.append(r.returncode == 0)
    return GPU[0] and _AMF[0]


def venc(crf, preset="veryfast"):
    """Video encoder options: AMD hardware encoder when available (much faster), otherwise x264."""
    if amf_ok():
        qp = max(12, int(crf) - 1)
        return ["-c:v", "h264_amf", "-quality", "quality", "-rc", "cqp",
                "-qp_i", str(qp), "-qp_p", str(qp + 2), "-qp_b", str(qp + 4)]
    return ["-c:v", "libx264", "-preset", preset, "-crf", str(crf)]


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


STYLE = []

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


RULES = {"forbid": set(), "people": "allow"}     # filled by apply_settings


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


QUALITY_BAD = ["a blurry, low quality, pixelated image with compression artifacts", "a noisy low resolution video frame"]


def section_style(s):
    """'Should look like' / 'must not look like' for one section: preset or [SETTINGS] look + the section's look."""
    good = list(dict.fromkeys(s.get("look", []) + LOOK["good"]))
    bad = list(dict.fromkeys(LOOK["bad"] + s.get("not_look", []) + QUALITY_BAD))
    return good, bad


LOOK = {"good": [], "bad": []}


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
        key = f"PRE|{short_hash(url, *(self.style or ([], []))[0], '|', *(self.style or ([], []))[1], self.max_bright, self.max_high, *sorted(RULES['forbid']), RULES['people'])}"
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
            if not why and STYLE and self.style_min and self.style:
                sc, label = STYLE[0].score(local, *self.style)
                if sc < self.style_min * 0.8:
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
        """Commons paintings/photos: landscape, and the 16:9 crop at least --min-painting-width wide."""
        return w / max(h, 1) >= self.painting_aspect and min(w, h * ASPECT) >= self.min_painting_w

    def still_sharp(self, size, w, h):
        """A big picture saved as a tiny file is blurry or blocky: check bytes per pixel."""
        return size / max(w * h, 1) >= self.min_bpp


def _stem(w):
    return w[:-1] if w.endswith("s") and len(w) > 3 else w


# Words that say when/how something looks but not what it is: they cannot make a match on their own.
GENERIC = {"night", "old", "light", "lights", "moon", "moonlight", "evening", "sky", "ancient", "historic",
           "historical", "time", "view", "landscape", "scene", "lamp", "glow", "shadow", "black", "blue", "golden",
           "warm", "cold", "big", "small", "beautiful", "nature", "water", "star", "stars", "starry"}


def relevant(query, text, strict=True):
    """Do the search words appear in the item's title/description/tags?
    strict: all of them (NASA); otherwise at least two thirds (stock sites have short tags)."""
    text = text.lower()
    words = {_stem(w) for w in re.findall(r"[a-z0-9]+", text)}
    need = [_stem(w) for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in FILLER]
    if not need:
        return True
    found = [w for w in need if w in words or w in text]
    if strict:
        return len(found) == len(need)
    specific = [w for w in need if w not in GENERIC]
    if specific and not any(w in found for w in specific):
        return False                                # e.g. 'old mosque night' needs 'mosque', not just 'night'
    return len(found) >= math.ceil(len(need) * 2 / 3)


def sharpest(files):
    """Largest copy up to 4K: a 4K picture scaled down to 1080p is much sharper than a 1080p file."""
    small = [f for f in files if (f.get("width") or 0) <= 3840]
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


def pexels_iter(query, work, key, q):
    for page in (1, 2, 3):
        data = cached_json(work, "https://api.pexels.com/videos/search",
                           {"query": query, "per_page": 40, "page": page, "orientation": "landscape",
                            "size": "medium"}, {"Authorization": key})
        vids = data.get("videos", [])
        for v in vids:
            if not relevant(query, v.get("url", "").replace("-", " "), strict=False) or avoided(v.get("url", "")):
                continue
            files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4"
                     and q.video_ok(f.get("width") or 0, f.get("height") or 0)]
            if not files:
                continue
            f = sharpest(files)
            dest = work / "footage" / f"pexels_{v['id']}_{f['width']}.mp4"
            META[dest] = {"source": "Pexels (Pexels License)", "title": v.get("url", ""),
                          "credit": (v.get("user") or {}).get("name", "")}
            yield fetch(f["link"], dest)
        if len(vids) < 40:
            return


def pixabay_iter(query, work, key, q):
    for page in (1, 2, 3):
        data = cached_json(work, "https://pixabay.com/api/videos/",
                           {"key": key, "q": query[:100], "per_page": 50, "page": page, "safesearch": "true"})
        hits = data.get("hits", [])
        for h in hits:
            if not relevant(query, h.get("tags", ""), strict=False) or avoided(h.get("tags", "")):
                continue
            files = [v for v in (h.get("videos") or {}).values()
                     if v.get("url") and q.video_ok(v.get("width") or 0, v.get("height") or 0)]
            if not files:
                continue
            if q.no_animation and h.get("type") == "animation":
                continue                            # computer animation / AI render: not for this category
            f = sharpest(files)
            if f"pixabay_{h['id']}" in REJECTED:
                continue                            # failed a lasting check earlier (text, blur, size)
            dest = work / "footage" / f"pixabay_{h['id']}_{f['width']}.mp4"
            if q.preview_mode and not dest.exists():
                small = [v for v in (h.get("videos") or {}).values() if v.get("url") and (v.get("width") or 0) >= 900]
                if small:
                    lite = min(small, key=lambda v: v["width"])
                    if lite["width"] < f["width"]:
                        prev = work / "footage" / f"pixabay_{h['id']}_preview.mp4"
                        PREVIEW_OF[prev] = {"url": f["url"], "dest": dest, "w": f["width"], "h": f["height"]}
                        PROBES[str(prev)] = [f["width"], f["height"]]   # judged as the full file it stands for
                        dest_real, dest = dest, prev
                        f = dict(f, url=lite["url"])
            thumbs = [v.get("thumbnail") for k in ("small", "medium", "large") for v in [(h.get("videos") or {}).get(k) or {}]
                      if v.get("thumbnail")]
            if not dest.exists() and thumbs:
                why = q.precheck(thumbs[0], work / "thumbs" / f"pixabay_{h['id']}.jpg")
                if why:
                    print(f"      skip before download ({why}): pixabay_{h['id']}")
                    continue
            META[dest] = {"source": "Pixabay (Pixabay Content License)", "title": h.get("pageURL", ""),
                          "full_url": PREVIEW_OF.get(dest, {}).get("url", ""),
                          "credit": h.get("user", ""),
                          "scene": f"{h.get('user', '')}|{','.join(sorted(h.get('tags', '').split(', ')[:3]))}"}
            yield fetch(f["url"], dest)
        if page * 50 >= data.get("totalHits", 0):
            return


def _nasa_items(query, work, media):
    data = cached_json(work, "https://images-api.nasa.gov/search", {"q": query, "media_type": media})
    for item in data["collection"]["items"][:80]:
        d = item["data"][0]
        text = " ".join([d.get("title", ""), d.get("description", ""), " ".join(d.get("keywords", []))])
        if not relevant(query, text):
            continue
        if BLOCK.search(d.get("title", "") + " " + " ".join(d.get("keywords", []))) or COLLAGE.search(text):
            continue
        files = [u.replace("http://", "https://") for u in cached_json(work, item["href"].replace("http://", "https://"))]
        yield d, files


def _nasa_meta(d):
    return {"source": "NASA Image and Video Library", "title": f"{d.get('title', '')} "
            f"(https://images.nasa.gov/details/{d['nasa_id']})",
            "credit": d.get("secondary_creator") or d.get("photographer") or d.get("center", "")}


def nasa_video_iter(query, work, q):
    for d, files in _nasa_items(query, work, "video"):
        mp4s = [u for u in files if u.lower().endswith(".mp4")]
        pick = None
        for tag in ("~large", "~orig", "~medium"):
            pick = next((u for u in mp4s if tag in u and q.video_ok(*probe_dims(u))), None)
            if pick:
                break
        if not pick:
            continue
        dest = work / "footage" / f"nasa_{re.sub(r'[^A-Za-z0-9_-]', '_', d['nasa_id'])[:80]}.mp4"
        META[dest] = _nasa_meta(d)
        yield fetch(pick, dest)


def nasa_image_iter(query, work, q):
    for d, files in _nasa_items(query, work, "image"):
        imgs = [u for u in files if u.lower().endswith((".jpg", ".jpeg", ".png"))]
        pick = None
        for tag in ("~large", "~orig"):
            pick = next((u for u in imgs if tag in u and q.still_ok(*probe_dims(u))
                         and q.still_sharp(remote_size(u), *probe_dims(u))), None)
            if pick:
                break
        if not pick:
            continue
        dest = work / "footage" / f"nasaimg_{re.sub(r'[^A-Za-z0-9_-]', '_', d['nasa_id'])[:80]}{Path(pick).suffix.lower()}"
        META[dest] = _nasa_meta(d)
        yield fetch(pick, dest)


def commons_iter(query, work, q):
    """Wikimedia Commons videos: free licences only, 16:9 and >= 1080p, 1080p transcode preferred."""
    data = cached_json(work, "https://commons.wikimedia.org/w/api.php",
                       {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
                        "gsrsearch": f"{query} filetype:video", "gsrlimit": 50, "prop": "videoinfo",
                        "viprop": "url|size|mime|extmetadata|derivatives",
                        "viextmetadatafilter": "LicenseShortName|Artist|ImageDescription"})
    pages = sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
    for pg in pages:
        vi = (pg.get("videoinfo") or [{}])[0]
        meta = vi.get("extmetadata", {})
        lic = meta.get("LicenseShortName", {}).get("value", "").strip()
        title = pg.get("title", "")
        desc = re.sub(r"<[^>]+>", " ", meta.get("ImageDescription", {}).get("value", ""))
        if not COMMONS_OK.match(lic) or not q.video_ok(vi.get("width", 0), vi.get("height", 0)):
            continue
        if not relevant(query, f"{title} {desc}", strict=False) or BLOCK.search(title) or COLLAGE.search(desc)                 or avoided(title):
            continue
        derivs = [d for d in vi.get("derivatives", []) if str(d.get("type", "")).startswith("video/")
                  and q.video_ok(d.get("width") or 0, d.get("height") or 0)]
        if derivs:
            src = min(derivs, key=lambda d: d["width"])["src"]
        elif vi.get("size", 0) < 150e6:             # no small copy: skip huge originals
            src = vi["url"]
        else:
            continue
        dest = work / "footage" / f"commons_{short_hash(title)}{Path(src.split('?')[0]).suffix.lower() or '.webm'}"
        META[dest] = {"source": f"Wikimedia Commons ({lic})",
                      "title": f"{title} (https://commons.wikimedia.org/wiki/{title.replace(' ', '_')})",
                      "credit": re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "")).strip()}
        yield fetch(src, dest)


def commons_thumb(ii):
    """Wikimedia only serves pictures at its standard thumbnail widths (3840, 1920, 1280, 960 ...); asking for
    the original file (what MediaWiki returns when the picture is smaller than 3840 px) gets '429 Too many
    requests'. -> URL of the largest standard width that is not wider than the picture."""
    url, w = ii.get("url", ""), ii.get("width", 0)
    thumb = ii.get("thumburl", "")
    if "/thumb/" in thumb:
        return thumb
    step = next((x for x in (3840, 1920, 1280, 960) if x < w), 0)
    m = re.match(r"(https://upload\.wikimedia\.org/wikipedia/commons)/(\w/\w\w)/(.+)$", url.split("?")[0])
    if not step or not m:
        return ""                                   # too small anyway
    return f"{m.group(1)}/thumb/{m.group(2)}/{m.group(3)}/{step}px-{m.group(3)}"


def commons_image_iter(query, work, q):
    """Wikimedia Commons pictures: public-domain paintings, miniatures, photos (PD / CC0 / CC BY only).
    A 3840 px copy is downloaded; the picture gets the same slow zoom as other stills."""
    data = cached_json(work, "https://commons.wikimedia.org/w/api.php",
                       {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
                        "gsrsearch": f"{query} filetype:bitmap", "gsrlimit": 50, "prop": "imageinfo",
                        "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 3840,
                        "iiextmetadatafilter": "LicenseShortName|Artist|ImageDescription|Categories"})
    pages = sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
    for pg in pages:
        ii = (pg.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata", {})
        lic = meta.get("LicenseShortName", {}).get("value", "").strip()
        title = pg.get("title", "")
        desc = re.sub(r"<[^>]+>", " ", meta.get("ImageDescription", {}).get("value", ""))
        cats = meta.get("Categories", {}).get("value", "")
        if not COMMONS_OK.match(lic) or not q.painting_ok(ii.get("width", 0), ii.get("height", 0)):
            continue
        text = f"{title} {desc} {cats}"
        if not relevant(query, text, strict=False) or BLOCK.search(title) or COLLAGE.search(desc) or avoided(text):
            continue
        src = commons_thumb(ii)
        if not src or not src.lower().split("?")[0].endswith((".jpg", ".jpeg", ".png")):
            continue
        dest = work / "footage" / f"commonsimg_{short_hash(title)}{Path(src.split('?')[0]).suffix.lower()}"
        META[dest] = {"source": f"Wikimedia Commons ({lic})",
                      "title": f"{title} (https://commons.wikimedia.org/wiki/{title.replace(' ', '_')})",
                      "credit": re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "")).strip()}
        yield fetch(src, dest)


def freesound_iter(query, work, key):
    """CC0 sounds (free for any use, no credit needed). The HQ preview mp3 needs no login."""
    data = cached_json(work, "https://freesound.org/apiv2/search/text/",
                       {"query": query, "filter": 'license:"Creative Commons 0" duration:[30 TO 1800]',
                        "fields": "id,name,tags,previews,username,duration", "page_size": 40, "token": key})
    for s in data.get("results", []):
        text = s.get("name", "") + " " + " ".join(s.get("tags", []))
        if not relevant(query, text, strict=False) or SOUND_BLOCK.search(text.replace("-", " ").replace("_", " ")):
            continue
        url = (s.get("previews") or {}).get("preview-hq-mp3")
        if not url:
            continue
        dest = work / "ambient" / f"freesound_{s['id']}.mp3"
        META[dest] = {"source": "Freesound (CC0)", "title": f"{s.get('name', '')} (https://freesound.org/s/{s['id']}/)",
                      "credit": s.get("username", "")}
        yield fetch(url, dest)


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


def take_turns(gens):
    """Yield from several (source, query, generator) in turns; a failing source is dropped."""
    gens = list(gens)
    while gens:
        for g in list(gens):
            src, query, it = g
            try:
                yield next(it)
            except StopIteration:
                gens.remove(g)
            except Exception as e:
                print(f"      ({src} failed for '{query}': {str(e)[:150]})")
                if any(c in str(e) for c in ("429", "401", "403")):
                    print(f"      ({src} switched off for this run)")
                    DISABLED.add(src)
                gens.remove(g)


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


def save_probes():
    if PROBE_FILE[0]:
        with _SAVE_LOCK:
            PROBE_FILE[0].write_text(json.dumps(PROBES.copy()), encoding="utf-8")


def save_json(path, data):
    with _SAVE_LOCK:
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def permanent_reject(p, q):
    """True when a clip failed a check that does not depend on the video (text/logo, blur, size)."""
    if p.suffix.lower() not in IMG_EXT and not q.video_ok(*probe_dims(p)):
        return True
    if PROBES.get(f"T|{p}|{q.ocr_frames}"):
        return True
    return bool(q.max_blur and PROBES.get(f"B|{p}", 0) > q.max_blur)


def previously_used(queries, extra_text, category, exclude=(), limit=8):
    """Clips of earlier videos (library first, then the local archive) that fit this section - offered on the
    approval page in their own row, never chosen automatically."""
    words = {w for x in list(queries) + [extra_text] for w in re.findall(r"[a-z0-9]+", x.lower()) if w not in FILLER}
    found, seen = [], {clip_id(x) for x in exclude}
    folder, entries = library_index(category)
    items = [(folder / e["file"], e.get("text", ""), e) for e in entries]
    items += [(Path(e["file"]), e.get("text", ""), e) for e in ARCHIVE.values() if e.get("category") == category]
    for f, text, e in items:
        cid = clip_id(f)
        if cid in seen or not f.exists() or blocked(f):
            continue
        hit = len(words & set(re.findall(r"[a-z0-9]+", text.lower())))
        if hit:
            seen.add(cid)
            META.setdefault(f, {"source": e.get("source", "earlier video"), "title": e.get("title", f.name),
                                "credit": e.get("credit", "")})
            found.append((hit, f))
    found.sort(key=lambda x: -x[0])
    return [f for _, f in found[:limit]]


def used_in(f):
    return ARCHIVE.get(clip_id(f), {}).get("videos", [])


def record_video(out, clips, clip_text, category):
    """After a finished video: usage history (work/arsiv.json) and hard links in videolar/<video>/klipler/."""
    folder = out.parent / "klipler"
    folder.mkdir(exist_ok=True)
    for c in clips:
        cid = clip_id(c)
        e = ARCHIVE.setdefault(cid, {"videos": []})
        lib = LIBRARY / category / c.name
        m = META.get(c, {})
        e.update({"file": str(lib if lib.exists() else c), "category": category,
                  "text": " ".join([e.get("text", ""), clip_text.get(c, "")])[-600:],
                  "source": m.get("source", ""), "title": m.get("title", c.name), "credit": m.get("credit", "")})
        if out.stem not in e["videos"]:
            e["videos"].append(out.stem)
        link = folder / c.name
        if not link.exists():
            try:
                os.link(lib if lib.exists() else c, link)      # no extra disk space
            except OSError:
                pass


def cleanup(work, keep, cap_gb=15.0):
    """Delete what is only needed while a video is made, and keep the download cache under cap_gb."""
    for d in ("segs", "sections", "frames", "qc", "review", "previews"):
        shutil.rmtree(work / d, ignore_errors=True)
    for f in ("visuals.mp4", "audio_mix.wav", "voice_all.wav", "voice_final.wav"):
        (work / f).unlink(missing_ok=True)
    for f in (work / "footage").glob("*_preview.mp4"):
        if f not in keep:
            f.unlink(missing_ok=True)
    files = sorted((f for f in (work / "footage").iterdir() if f.is_file()), key=lambda f: f.stat().st_mtime)
    size = sum(f.stat().st_size for f in files)
    freed = 0
    for f in files:
        if size <= cap_gb * 2 ** 30:
            break
        if f in keep:
            continue
        n = f.stat().st_size
        f.unlink(missing_ok=True)
        size -= n
        freed += n
    return freed
POOL_LOG = []           # (score, clip) of every suitable candidate of the section being filled
REVIEW = None           # onayli_video.py puts its approval page here; None = fully automatic
TRUSTED = set()         # clips you added yourself: the final check reports them but never replaces them
APPROVED = set()        # clips you chose on the approval page: a guess about their look does not replace them


def library_index(category):
    folder = LIBRARY / category
    f = folder / "index.json"
    entries = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    known = {e["file"] for e in entries}
    if folder.exists():                             # files you put there yourself
        for x in sorted(folder.iterdir()):
            if x.suffix.lower() in VIDEO_EXT | IMG_EXT and x.name not in known:
                entries.append({"file": x.name, "text": re.sub(r"[_\-.]+", " ", x.stem),
                                "source": "your own clip", "title": x.name, "credit": ""})
    return folder, entries


def library_iter(query, q):
    """Clips from kutuphane/<category>/ whose description matches the search term."""
    folder, entries = library_index(q.category)
    for e in entries:
        f = folder / e["file"]
        if f.exists() and relevant(query, e.get("text", ""), strict=False):
            META.setdefault(f, {"source": e.get("source", ""), "title": e.get("title", f.name),
                                "credit": e.get("credit", "")})
            yield f


def save_to_library(clips, clip_text, category):
    """Copy the clips of a finished, checked video into kutuphane/<category>/ (with their credits)."""
    folder, entries = library_index(category)
    folder.mkdir(parents=True, exist_ok=True)
    known = {e["file"] for e in entries}
    added = 0
    for c in clips:
        if c.parent == folder or c.name in known or not c.exists() or blocked(c):
            continue
        shutil.copy2(c, folder / c.name)
        m = META.get(c, {})
        entries.append({"file": c.name, "text": " ".join([clip_text.get(c, ""), m.get("title", ""),
                                                          m.get("scene", "")]),
                        "source": m.get("source", ""), "title": m.get("title", c.name), "credit": m.get("credit", "")})
        added += 1
    (folder / "index.json").write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
    return added


def footage_iter(sources, query, work, keys, q):
    """Your clip library first, then real 16:9 videos (taking turns between the sites); NASA stills only after
    them - or, with --mix-stills, taking turns with the videos."""
    makers = {"commons": lambda: commons_iter(query, work, q),
              "commons_images": lambda: commons_image_iter(query, work, q),
              "pexels": lambda: pexels_iter(query, work, keys["pexels"], q),
              "pixabay": lambda: pixabay_iter(query, work, keys["pixabay"], q),
              "nasa": lambda: nasa_video_iter(query, work, q)}
    if q.mix_stills:
        makers["images"] = lambda: nasa_image_iter(query, work, q)
    yield from take_turns((s, query, makers[s]()) for s in sources if s in makers and s not in DISABLED)
    if "images" in sources and "images" not in DISABLED and not q.mix_stills:
        yield from take_turns([("images", query, nasa_image_iter(query, work, q))])


def _locked(fn, lock):
    def w(*args, **kw):
        with lock:
            return fn(*args, **kw)
    return w


Style.score = _locked(Style.score, LOCKS["clip"])
Objects.find = _locked(Objects.find, LOCKS["obj"])


def clip_length(p, q):
    """Usable seconds of a downloaded file (inf for stills), or 0 if it fails a quality check."""
    w, h = probe_dims(p)
    still = p.suffix.lower() in IMG_EXT
    if p.name.startswith("commonsimg_"):
        if not q.painting_ok(w, h):
            return 0
    elif not (q.still_ok(w, h) and q.still_sharp(p.stat().st_size, w, h) if still else q.video_ok(w, h)):
        return 0
    d = math.inf if still else duration(p)
    if d < 4:
        return 0
    if not still and d > 20:                    # skip intro/title (first 15 %) and credits (last 10 %)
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
    return d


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
                    total += min(durs[p], max_clip)
        for fut in list(running) + list(loading):
            fut.cancel()
    clips, have, scenes = [], 0.0, {}
    for score, p in sorted(pool, key=lambda x: -x[0]):     # best match with the wanted look first
        if max_stills is not None and p.suffix.lower() in IMG_EXT and \
                sum(1 for c in clips if c.suffix.lower() in IMG_EXT) >= max_stills:
            continue                                # enough paintings/photos in this section
        scene = META.get(p, {}).get("scene")
        if scene and scenes.get(scene, 0) >= 2:
            continue                                # variety: not a third clip of the same series
        if scene:
            scenes[scene] = scenes.get(scene, 0) + 1
        clips.append(p)
        have += min(durs[p], max_clip)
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


def render_still_seg(src, dst, length, dim, variant, work):
    """Slow 10% zoom (in or out) over a still, drawn with sub-pixel accuracy (OpenCV, bicubic).
    FFmpeg's zoompan rounds the crop to whole pixels every frame, which makes slow zooms jitter."""
    import cv2
    import numpy as np
    W, H, Z = 1920, 1080, 0.10
    base = work / "footage" / f"prep_{src.stem}.jpg"
    if not base.exists():
        run(["ffmpeg", "-y", "-i", str(src), "-vf",
             "scale=3840:2160:force_original_aspect_ratio=increase:flags=lanczos,crop=3840:2160",
             "-q:v", "2", str(base)])
    img = cv2.imdecode(np.fromfile(str(base), np.uint8), cv2.IMREAD_COLOR)
    sw, sh = round(W * (1 + Z)), round(H * (1 + Z))     # at the closest zoom 1 picture pixel = 1 video pixel
    img = cv2.resize(img, (sw, sh), interpolation=cv2.INTER_AREA)
    n = max(1, frames(length))
    ax, ay = ANCHORS[variant % len(ANCHORS)]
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
            frame = cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
            proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()
        proc.wait()
    if proc.returncode or not dst.exists():
        raise RuntimeError(f"could not render the still {src.name}")
    return dst


STILL_SECS = [8.0]      # longest time a photo is on screen (12 s in long videos)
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


def plan_section(length, clips, durs, max_clip, xfade, firsts=None, lens=None):
    """Cut the section time into pieces (clip, start, seconds). No piece is shorter than min_seg.
    firsts: where each clip starts (its best part), lens: seconds wanted per clip (else max_clip)."""
    min_seg = max(2 * xfade, 3.0)
    plan, t, k, offs = [], 0.0, 0, dict(firsts or {})
    lens = lens or {}
    while length - t > 1e-6:
        c = clips[k % len(clips)]
        k += 1
        ss = offs.get(c, 0.0)
        if durs[c] - ss < min_seg:
            ss = 0.0
        avail = durs[c] - ss
        if c.suffix.lower() in IMG_EXT:
            avail = min(avail, STILL_SECS[0])       # a photo is on screen 8 s at most (12 s in long videos)
        rem = length - t
        d = min(lens.get(c, max_clip), avail, rem)
        if 0 < rem - d < min_seg:               # do not leave a tiny piece at the end
            short = min_seg - (rem - d)
            d = rem if (rem <= avail or d - short < min_seg) else d - short
        d = min(rem, math.floor(d * FPS + 1e-6) / FPS)
        plan.append((c, CLIP_START.get(c, 0.0) + ss, d))
        offs[c] = ss + d
        t += d
    return plan


def build_section(num, length, plan, work, a, fade_in=0.0, fade_out=0.0):
    sdir = work / "segs"
    sdir.mkdir(exist_ok=True)
    xfade = a.xfade
    segs = []
    for n, (c, ss, d) in enumerate(plan):
        ext = d + (xfade if n < len(plan) - 1 else 0)   # extra time that the crossfade overlaps
        smooth = "smooth1" if c.suffix.lower() in IMG_EXT else ""      # (new still motion: old parts not reused)
        seg = sdir / f"seg_{short_hash(c, ss, ext, a.dim and dim_filter(c), n + num, smooth)}.mp4"
        if not seg.exists():
            if c.suffix.lower() in IMG_EXT:
                render_still_seg(c, seg, ext, a.dim, n + num, work)
            else:
                render_video_seg(c, seg, ss, ext, a.dim)
        segs.append(seg)

    out = work / "sections" / f"section_{num:02d}_{short_hash(*segs, length, xfade, a.crf, a.preset, fade_in, fade_out)}.mp4"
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
    fades = ""
    if fade_in:
        fades += f",fade=t=in:st=0:d={fade_in}"
    if fade_out:
        fades += f",fade=t=out:st={max(0.0, length - fade_out):.3f}:d={fade_out}"
    graph.append(f"[{prev}]tpad=stop_mode=clone:stop_duration=2{fades},format=yuv420p[v]")
    cmd = ["ffmpeg", "-y"]
    for s in segs:
        cmd += ["-i", str(s)]
    run(cmd + ["-filter_complex", ";".join(graph), "-map", "[v]", "-frames:v", str(frames(length)),
               *venc(a.crf, a.preset), "-r", str(FPS),
               "-pix_fmt", "yuv420p", "-color_range", "tv", str(out)])
    return out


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


def voice_chain(a):
    chain = ["aresample=44100"]
    if a.raw_voice:
        return chain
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
        if c in APPROVED and "wanted look" in reason:   # you saw it and chose it: CLIP's guess does not overrule you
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
        why_obj = forbidden_objects(f)
        if why_obj:
            return f"not allowed in this video: {why_obj}"
        style = res.get("styles", {}).get(section_at(t))
        in_fade = any(t0 > 0 and abs(t - t0) <= a.xfade for t0, _, _, _ in res.get("timeline", []))
        if STYLE and a.style_min and style and not in_fade:     # crossfade: two pictures blended, not the clip's fault
            sc, why = STYLE[0].score(f, *style)
            if sc < a.style_min * 0.8:
                return f"does not match the wanted look (looks like '{why}')"
        if use_ocr:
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


def pick_sections(sections, spec):
    if not spec:
        return sections
    pick = set()
    for part in spec.split(","):
        lo, _, hi = part.strip().partition("-")
        pick |= set(range(int(lo), int(hi or lo) + 1))
    return [s for s in sections if s["num"] in pick]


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
    global BLOCK, AVOID
    BLOCK = compile_block(prof["allow"])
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
    AVOID = re.compile(r"\b(" + "|".join(tag_avoid) + r")\b", re.I)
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
    if a.tts == "azure":
        a.lead_in = ""                              # Azure is told the language directly (SSML)
    if not a.work:
        a.work = str(Path(a.script).resolve().parent / "work")
    print(f"Category: {a.category} ({how})   voice engine: {a.tts}   voice: {a.voice}")
    print(f"  not allowed on screen: {', '.join(sorted(RULES['forbid'])) or 'nothing'}; people: {RULES['people']}")
    if SETTINGS.get("look") or SETTINGS.get("not_look"):
        print(f"  wanted look: {', '.join(LOOK['good'][:4])} ...  |  not: {', '.join(LOOK['bad'][-3:])}")
    if a.tts == "edge":
        print("Note: edge-tts is free but not cleared for commercial use. For YouTube monetisation set "
              "AZURE_SPEECH_KEY and AZURE_SPEECH_REGION (free F0 tier) to use Azure with the same voice.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--script", required=True, help="narration .txt (UTF-8)")
    ap.add_argument("--category", choices=sorted(PROFILES),
                    help="preset for search terms, brightness, sources (default: [SETTINGS] line or detected from the text)")
    ap.add_argument("--out", help="output video (default: <script name>.mp4)")
    g = ap.add_argument_group("voice")
    g.add_argument("--tts", default="auto", choices=["auto", "edge", "azure"],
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
    g.add_argument("--loudness", type=float, default=-26.0, help="voice loudness in LUFS (more negative = quieter)")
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
    g.add_argument("--keep-work", dest="cleanup", action="store_false",
                   help="do not delete the in-between files in the work folder after the video is finished")
    g.add_argument("--no-gpu", dest="gpu", action="store_false",
                   help="do not use the graphics card (models and video encoding on the processor only)")
    g.add_argument("--choose", type=float, default=2.5,
                   help="look at this many times the footage a section needs and keep the best (1 = first found)")
    g.add_argument("--mix-stills", action="store_true",
                   help="use photos (e.g. NASA) together with videos instead of only when videos run out")
    g.add_argument("--prefer-width", type=int, default=2560,
                   help="videos of at least this width are used first (2560 = 2K); 1080p only fills what is missing")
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
    g.add_argument("--no-dim", dest="dim", action="store_false", help="do not darken the footage")
    g.add_argument("--crf", type=int, default=20, help="video quality (lower = better, bigger file)")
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
    if probe_file.exists():
        PROBES.update(json.loads(probe_file.read_text(encoding="utf-8")))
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

    durs, quality_log, section_notes, clip_text = {}, [], [], {}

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

    def build_once():
        used, used_amb = set(), set()
        section_notes.clear()
        audio_parts, video_parts, amb_parts, plan_txt, timeline = [], [], [], [], []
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
            rs = RESUME.get(str(s["num"]), {})
            resumed = None
            if rs.get("key") == rkey and rs.get("clips") and all(Path(x).exists() and not blocked(Path(x)) for x in rs["clips"]):
                for x, m in rs.get("meta", {}).items():
                    META.setdefault(Path(x), m)
                resumed = [Path(x) for x in rs["clips"]]
                POOL_LOG.extend((sc, Path(x)) for x, sc in rs.get("pool", []) if Path(x).exists())
                for c in [c for _, c in POOL_LOG] + resumed:
                    if c not in durs:
                        durs[c] = clip_length(c, q) or duration(c) or 8.0
                print(f"  footage of this section was already gathered in an earlier run ({len(resumed)} clips)")
            if resumed:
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
                need_n = max(3, math.ceil(length / 12))     # never one picture looping for a whole section
                if len(clips) < need_n:
                    print(f"  only {len(clips)} suitable clip(s), widening the search")
                    old_style = q.style_min
                    q.style_min = old_style * 0.7 if old_style else old_style
                    clips += gather_clips(list(dict.fromkeys(queries + fallback)), length, work, sources, keys, q,
                                          a.max_clip, used | set(clips), durs, None, style)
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
            secs.append({"s": s, "idx": idx, "wav": wav, "length": length, "clips": list(clips), "queries": queries,
                         "pool": sorted(pool, key=lambda c: -pool[c]), "scores": pool})
            RESUME[str(s["num"])] = {"key": rkey, "clips": [str(c) for c in clips],
                                     "pool": [[str(c), sc] for c, sc in pool.items()],
                                     "meta": {str(c): META[c] for c in pool if c in META}}
            save_json(resume_file, RESUME)              # a crash later does not lose this section
            save_json(rej_file, sorted(REJECTED))
            probe_file.write_text(json.dumps(PROBES), encoding="utf-8")

        if voice_done():                            # final takes (after the pronunciation check)
            for d in secs:
                d["wav"], d["length"] = synth_section(d["s"]["num"], d["s"]["text"], work, a, lex)[:2]
        if REVIEW:                                  # approval page (onayli_video.py)
            _t = time.time()
            REVIEW(secs, {"work": work, "a": a, "lex": lex, "durs": durs, "fs_key": fs_key, "sections": sections,
                          "out": out,
                          "max_clip": a.max_clip, "q": q, "sources": sources, "keys": keys, "fallback": fallback})
            used = {c for d in secs for c in d["clips"]}
            tick("3 onay sayfasi + 4K indirme", _t)

        _t = time.time()
        t_section = 0.0
        for d in secs:
            s, idx, wav, length, clips, queries = d["s"], d["idx"], d["wav"], d["length"], d["clips"], d["queries"]
            for c in clips:
                clip_text[c] = " ".join([clip_text.get(c, ""), s["title"], *queries, *s.get("look", [])])
            for c in clips:                         # e.g. clips added on the approval page (library, your own)
                if not durs.get(c):
                    durs[c] = clip_length(c, q) or (math.inf if c.suffix.lower() in IMG_EXT else duration(c))
            lens = {c: PER_CLIP[clip_id(c)] for c in clips if clip_id(c) in PER_CLIP}
            firsts = {c: best_offset(c, durs[c], lens.get(c, a.max_clip), section_style(s), work)
                      for c in clips} if a.best_part else {}
            plan = plan_section(length, clips, durs, a.max_clip, a.xfade, firsts, lens)
            t_shot = t_section
            for c, _, dd in plan:
                timeline.append((t_shot, t_shot + dd, c, s["num"]))
                t_shot += dd
            t_section += length
            print(f"[{s['num']}] building {len(plan)} shots from {len(clips)} clips")
            video_parts.append(build_section(s["num"], length, plan, work, a,
                                             fade_in=2.0 if idx == 0 else 0.0,
                                             fade_out=3.0 if idx == len(sections) - 1 else 0.0))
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
                "styles": {s["num"]: section_style(s) for s in sections}}

    problems = {}
    for attempt in range(1, a.qc_rounds + 2):
        res = build_once()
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

    if a.extend:
        long_out = extend_video(out, res["visuals"], res["ambient"], res["drone"], res["total"], a.extend, work)
        if long_out:
            print(f"Long version: {long_out}  ({duration(long_out) / 3600:.2f} h)")

    credits = out.with_name(out.stem + "_credits.txt")
    engine = "Azure Speech" if a.tts == "azure" else "Microsoft Edge TTS"
    lines = [f"Voice: {engine} ({a.voice})", "", "Footage and sounds:"]
    for c in sorted(res["used"] | res["used_amb"], key=str):
        m = META.get(c, {"source": "earlier run (see work/api_cache)", "title": c.name, "credit": ""})
        lines.append(f"- {m['source']}: {m['title']}" + (f"  - by/credit: {m['credit']}" if m["credit"] else ""))
    credits.write_text("\n".join(lines), encoding="utf-8")
    final_clips = [c for c in res["used"] if c.suffix.lower() in VIDEO_EXT | IMG_EXT]
    record_video(out, final_clips, clip_text, a.category)
    save_json(arch_file, ARCHIVE)
    save_json(rej_file, sorted(REJECTED))
    mix = work / "audio_mix.wav"
    if mix.exists() and not a.out:                  # the finished sound on its own (narration + music)
        run(["ffmpeg", "-y", "-i", str(mix), "-c:a", "aac", "-b:a", "192k", str(out.parent / "ses_final.m4a")])
    resume_file.unlink(missing_ok=True)
    save_probes()
    if a.cleanup:
        freed = cleanup(work, set(final_clips))
        print(f"cleaned up the work folder ({freed / 2 ** 30:.1f} GB of old downloads removed)")
    tr = time_report()
    out.with_name(out.stem + "_zaman_raporu.txt").write_text(tr, encoding="utf-8")
    print(tr)
    print(f"Done: {out}\n  sources/credits: {credits}\n  footage per section: {work / 'plan.txt'}")

if __name__ == "__main__":
    main()
