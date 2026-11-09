"""Reading the script: sections, settings, categories, search terms, what to avoid."""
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
from .ortak import (Rx, FALLBACK_AMBIENT, FALLBACK_QUERIES, FILLER, HEADER_PREFIX, norm)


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


BLOCK = Rx(compile_block())

# Things made by people: not wanted in a calm space / nature / deep-time video (stock tags and titles).
# All of these were found in finished videos (Derin Zaman, Güneşimiz) by a frame-by-frame scan.
HUMAN_MADE = ["tent", "tents", "camping", "campfire", "cabin", "lodge", "cottage", "house", "houses", "hut", "village",
              "town", "city", "cityscape", "skyline", "street", "boat", "boats", "sailboat", "sailing", "ship", "yacht",
              "ferry", "pier", "jetty", "dock", "harbour", "harbor", "lighthouse", "beach umbrella", "umbrella",
              "parasol", "sunbed", "paddy", "paddy field", "rice terraces", "terraces", "farm", "bridge", "railway",
              "rails", "boardwalk", "road", "satellite", "telescope", "observatory", "antenna", "alma", "paranal",
              "castle", "castles", "lamp", "lantern", "glass", "bottle", "drink", "whisky", "whiskey", "cocktail",
              "beer", "wine", "feet", "foot", "hands", "silhouette of a man", "silhouette of a woman", "hiker", "traveler"]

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
                  "intro", "logo reveal", "title", "text"] + HUMAN_MADE,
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
        "ambient": ["forest night ambience", "soft wind"], "allow": [], "avoid": ["building", "car"] + HUMAN_MADE,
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
PROFILES["egypt"] = {
    # Ancient Egypt: no photographs exist of that time, so royalty-free AI pictures and animations are welcome
    # (a pharaoh, a queen, a lit temple); still nothing modern, no tourists, no science fiction
    "query": "ancient egypt, egyptian temple, pyramids egypt, nile river egypt, pharaoh, egyptian columns, "
             "egyptian desert sunset, ancient egypt night",
    "source": "pixabay,commons_images", "max_stills": 2, "min_highlights": 35,
    "max_brightness": 120, "max_highlights": 235, "dim": True, "drone": "none", "painting_brightness": 170,
    "ambient": ["soft wind", "desert wind", "river water"],
    "allow": ["museum", "portrait", "visit"],
    "avoid": ["bridge", "skyscraper", "modern", "traffic", "car", "cars", "ferry", "cruise", "tourist", "tourists",
              "selfie", "highway", "office", "neon", "metro", "tram", "bus", "cityscape", "downtown", "business",
              "skyline", "nightlife", "city lights", "airplane", "plane", "ufo", "alien", "aliens", "spaceship",
              "sci fi", "scifi", "futuristic", "cyberpunk", "robot", "game", "anime", "chinese", "japanese",
              "pagoda", "buddha", "buddhist", "thailand", "india", "hindu", "christmas", "halloween", "zombie"],
    "music_queries": ["ancient egypt ambient", "oud ambient", "harp ambient", "desert ambient music"],
    "music_style": "hicaz",
    "objects": "modern", "people": "allow",
    "clip_good": ["an ancient Egyptian temple with tall columns", "the pyramids of Egypt at sunset",
                  "the Nile river in ancient Egypt with palm trees", "an ancient Egyptian pharaoh",
                  "an ancient Egyptian queen", "an ancient Egyptian palace by the river",
                  "a temple corridor lit by oil lamps", "ancient Egyptian wall paintings and hieroglyphs",
                  "the desert at night under the stars"],
    "clip_bad": ["a large modern cruise ship, ferry or motor boat", "a modern city", "cars or traffic",
                 "tourists taking photos", "a modern building", "an electric light", "a horror scene",
                 "a science fiction scene with UFOs or spaceships", "an Asian temple or pagoda",
                 "a European palace or castle", "a modern hotel swimming pool",
                 "a painting in a golden picture frame hanging on a museum wall", "christmas decorations and ornaments",
                 "text or a logo on the screen"],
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
              "plastic", "lego", "skyscraper", "traffic",
              # human-made things seen in the first Derin Zaman video (none existed before people)
              "telescope", "observatory", "antenna", "satellite", "tent", "camping", "pier", "jetty", "dock",
              "boat", "rowboat", "cabin", "house", "hut", "village", "town", "lighthouse", "bridge", "railway",
              "rails", "boardwalk", "spaceship", "castle", "castles", "cottage", "feet", "foot", "hands",
              "alma", "paranal", "vlt", "silla",
              # 'amber' also finds drinks: whisky glasses with ice
              "whisky", "whiskey", "drink", "drinks", "beverage", "alcohol", "cocktail", "beer", "wine", "glass",
              "bottle", "bar", "ice cube", "ice cubes", "liquor", "bourbon", "cognac", "rum"] + HUMAN_MADE,              # observatories (Wikimedia night-sky photos)
    "music_queries": ["ambient nature music", "calm ambient pad", "soft ambient music"], "music_style": "pentatonic",
    "objects": "modern", "people": "none",
    "clip_good": ["a primeval forest with giant ferns in fog", "ancient untouched wild nature", "a volcano or glowing lava at night",
                  "the earth seen from space", "a fossil in stone", "waves on an empty ancient coastline",
                  "a dinosaur in a prehistoric landscape", "misty ancient mountains"],
    "clip_bad": ["a large modern cruise ship, ferry or motor boat", "a modern city", "people", "cars or roads", "a modern building", "a cartoon for children",
                 "a plastic toy", "text or a diagram", "a horror scene", "a museum hall with visitors",
                 "radio telescope dishes", "a satellite in orbit", "camping tents", "a wooden pier or jetty",
                 "a small boat on a lake", "a house or cabin with lit windows", "railway tracks",
                 "lights of a town on the shore", "a futuristic science fiction city",
                 "a drink in a glass with ice", "a bottle or a glass on a table"],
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
    "egypt": r"mısır|firavun|piramit|nil|tapınak|hiyeroglif|egypt|pharaoh|pyramid|nile|hieroglyph",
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
AVOID = Rx(re.compile(r"\b(" + "|".join(AVOID_ALWAYS) + r")\b", re.I))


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
    r"(two|three|four|five|six) (famous |different )?(nebulae|galaxies|views|images|pictures)|"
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


TOPIC_RX = [(w, re.compile(r"\b(?:" + "|".join(norm(t) for t in trig) + ")"), q) for w, trig, q in TOPICS]


# ---------- 1. script ----------
def clean_md(s):
    """Remove markdown bold/escapes and HTML entities (&amp;) that editors and chat tools add."""
    s = html.unescape(s).replace("\\", "")
    return re.sub(r"\*+|__", "", s).strip()


def section_slug(text):
    """'THE CONTINENTS AT REST - PANGEA' -> 'the-continents-at-rest-pangea'"""
    tr = str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ", "cgiosuaiucgiosuaiu")
    return re.sub(r"[^a-z0-9]+", "-", text.translate(tr).lower()).strip("-")[:50] or "bolum"


def parse_header(h):
    """'SECTION 1: TITLE | video_queries: a, b | ambient_audio: c, d' -> title, video terms, sound terms"""
    parts = [p.strip() for p in h.split("|")]
    title = HEADER_PREFIX.sub("", parts[0]).strip()
    video, ambient, look, not_look, sid, chapter = [], [], [], [], "", ""
    for p in parts[1:]:
        key, sep, val = p.partition(":")
        if not sep:
            key, val = "", p
        vals = [x.strip() for x in val.split(",") if x.strip()]
        key = norm(key).replace(" ", "_")
        if key in ("id", "kimlik"):              # a fixed name for the section (keeps its clips if the title changes)
            sid = val.strip()
        elif key.startswith(("chapter", "bolum_adi", "bölüm_adı")):   # chapter name in the YouTube description
            chapter = val.strip()
        elif any(k in key for k in ("ambi", "audio", "sound", "ses")):
            ambient += vals
        elif key.startswith(("not_look", "no_look", "avoid_look", "olmasin")):
            not_look += vals
        elif key.startswith(("look", "gorunum", "görünüm", "visual", "gorsel", "görsel")):
            look += vals
        else:                                   # video_queries / queries / arama / plain list
            video += vals
    return title, video, ambient, look, not_look, sid, chapter


CUE = "\x01"      # marks a [gorsel: ...] picture note inside a section while the script is read
REMO = "\x02"     # marks a [remotion: ...] scene note (uretici/remotion_sahne.py) the same way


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
        if h is not None and re.match(r"^\s*g[öo]rsel\s*:", h, re.I):
            if cur is not None:                     # [gorsel: the Nile at sunrise] - never spoken; the montaj
                cur["lines"].append(CUE + h.split(":", 1)[1].strip())   # puts the matching clips here
            continue
        if h is not None and re.match(r"^\s*remotion\s*:", h, re.I):
            if cur is not None:                     # [remotion: karakter yas=5 hareket=zipla] - never spoken: the
                cur["lines"].append(REMO + h.split(":", 1)[1].strip())   # paragraph below becomes that scene
            continue
        if h is not None and re.match(r"^\s*PAKET\b", h, re.I):
            continue                                # [PAKET ...] lines are for paket_yap.bat (title, cover, Shorts)
        if h is not None:
            title, video, ambient, look, not_look, sid, chapter = parse_header(h)
            cur = {"title": title, "queries": video, "ambient": ambient, "look": look, "not_look": not_look,
                   "id": sid, "chapter": chapter, "lines": []}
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
    for s in out:                                   # '§28 / 100§ Venüs ...': shown on screen, never spoken
        paras, marks, cues, terms, pending, scenes, scene = [], [], {}, {}, None, {}, None
        for p in (x for x in s["text"].split("\n\n") if x.strip()):
            lines = p.split("\n")
            notes = [l[len(CUE):].strip() for l in lines if l.startswith(CUE)]
            rem = [l[len(REMO):].strip() for l in lines if l.startswith(REMO)]
            if notes or rem:                        # (text without notes stays byte for byte the same:
                p = "\n".join(l for l in lines if not l.startswith((CUE, REMO))).strip()   # resume keys use it)
            pending = notes[-1] if notes else pending
            scene = rem[-1] if rem else scene
            if not p:
                continue                            # a picture note on a line of its own
            i = len(paras)
            if scene:
                scenes[i] = scene
                scene = None
            if pending:
                # '[gorsel: a kohl-lined eye | ara: kohl eye makeup, egyptian cosmetic jar]': the part after
                # 'ara:' is what the clip search looks for under this paragraph (short stock-site words)
                note, _, ara = pending.partition("|")
                ara = re.sub(r"^\s*ara\s*:", "", ara, flags=re.I)
                cues[i] = note.strip()
                if ara.strip():
                    terms[i] = [t.strip() for t in ara.split(",") if t.strip()]
                pending = None
            m = re.match(r"\s*§\s*([^§]{1,20}?)\s*§\s*", p)
            if m:
                marks.append((i, m.group(1)))
                p = p[m.end():]
            paras.append(p)
        s["text"], s["marks"], s["cues"], s["cue_terms"] = "\n\n".join(paras), marks, cues, terms
        s["remotion"] = scenes                      # {paragraph index: 'karakter yas=5 hareket=zipla'}
    seen = set()
    for n, s in enumerate(out, 1):
        s["num"] = n
        s["title"] = s["title"] or f"Part {n}"
        sid = section_slug(s.get("id") or s["title"])       # stays the same when sections are added or moved
        while sid in seen:
            sid += "-2"
        seen.add(sid)
        s["id"] = sid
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


RULES = {"forbid": set(), "people": "allow"}     # filled by apply_settings


QUALITY_BAD = ["a blurry, low quality, pixelated image with compression artifacts", "a noisy low resolution video frame"]


def section_style(s):
    """'Should look like' / 'must not look like' for one section: preset or [SETTINGS] look + the section's look."""
    good = list(dict.fromkeys(s.get("look", []) + LOOK["good"]))
    bad = list(dict.fromkeys(LOOK["bad"] + s.get("not_look", []) + QUALITY_BAD))
    return good, bad


LOOK = {"good": [], "bad": []}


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
