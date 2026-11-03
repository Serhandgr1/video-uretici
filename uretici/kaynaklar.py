"""Footage sources (Pixabay, Pexels, NASA, Wikimedia Commons, Freesound), library and archive."""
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
from .ortak import (ARCHIVE, COMMONS_OK, DISABLED, FILLER, IMG_EXT, LIBRARY, LOCKS, META, PREVIEW_OF, PROBES, REJECTED, VIDEO_EXT, blocked, cached_json, clip_id, fetch, fetch_part, http_get, probe_dims, remote_length, remote_size, short_hash)
from .metin import (BLOCK, COLLAGE, SOUND_BLOCK, avoided, relevant)
from .analiz import (ocr_engine, sharpest)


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
    # 40, not 80: every item costs 3-4 requests (file list, sizes); the paragraph search of the 100 mysteries
    # spent ~20 minutes on one section this way (3 Nov)
    for item in data["collection"]["items"][:40]:
        d = item["data"][0]
        if d.get("nasa_id", "").startswith("NHQ") or d.get("center") == "HQ":
            continue                                # headquarters photography: ceremonies, people at a podium
        text = " ".join([d.get("title", ""), d.get("description", ""), " ".join(d.get("keywords", []))])
        if not relevant(query, text):
            continue
        if BLOCK.search(d.get("title", "") + " " + " ".join(d.get("keywords", []))) or COLLAGE.search(text):
            continue
        files = [u.replace("http://", "https://") for u in cached_json(work, item["href"].replace("http://", "https://"))]
        thumb = next((x.get("href", "") for x in item.get("links", []) if x.get("render") == "image"), "")
        yield d, files, thumb.replace("http://", "https://")


def _nasa_preview_ok(d, thumb, work, q):
    """NASA has no small copies of its videos: judge one by its preview picture before downloading it -
    brightness, objects, look, and text (most NASA clips open with a title card). -> reason, or ''"""
    if not thumb:
        return ""
    local = work / "thumbs" / f"nasa_{re.sub(r'[^A-Za-z0-9_-]', '_', d['nasa_id'])[:80]}.jpg"
    why = q.precheck(thumb, local)
    if not why and q.ocr_frames and local.exists():
        key = f"NT|{thumb}"
        if key not in PROBES:
            eng = ocr_engine()
            with LOCKS["ocr"]:
                found, _ = eng(str(local))
            words = [x[1] for x in (found or []) if float(x[2]) >= 0.5 and len(x[1].strip()) >= 2]
            PROBES[key] = f"text '{' '.join(words)[:30]}'" if words else ""
        why = PROBES[key]
    return why


def _nasa_meta(d):
    return {"source": "NASA Image and Video Library", "title": f"{d.get('title', '')} "
            f"(https://images.nasa.gov/details/{d['nasa_id']})",
            "credit": d.get("secondary_creator") or d.get("photographer") or d.get("center", "")}


def nasa_video_iter(query, work, q):
    for d, files, thumb in _nasa_items(query, work, "video"):
        why = _nasa_preview_ok(d, thumb, work, q)
        if why:
            print(f"      skip before download ({why}): nasa_{d['nasa_id'][:40]}")
            continue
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
        yield fetch_part(pick, dest, remote_length(pick))   # only the usable part


def nasa_image_iter(query, work, q):
    for d, files, _ in _nasa_items(query, work, "image"):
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


# ESA/Hubble, ESA/Webb and ESO (the same web system): space videos and animations under CC BY 4.0.
# Their rule: the credit must be VISIBLE in the video (a description alone is not enough) - the montaj burns
# 'Görüntü: <credit>' into every shot of such a clip (see BURN_CREDIT in montaj.py).
SPACE_SITES = {"esa": ("https://esahubble.org", "/videos/"), "webb": ("https://esawebb.org", "/videos/"),
               "eso": ("https://www.eso.org", "/public/videos/")}
# 1080p first: the video is made in 1080p, and their 4K files are 100-250 MB each (60 of them filled the
# disk on 13 Oct); 4K only when there is no 1080p copy
SPACE_FORMATS = ("hd_1080p25_screen", "hd_1080p30_screen", "hd_and_apple", "ultra_hd", "4k", "uhd")
SPACE_PER_QUERY = 4      # their clips are big and most fail the checks: a few per search
SPACE_MAX_BYTES = 60e6       # a few seconds of a clip are used: bigger files are not worth the disk
SPACE_SKIP = re.compile(r"hubblecast|esocast|webbcast|episode|fulldome|full dome|dome|planetarium|interview|"
                        r"press conference|trailer|teaser|logo|intro|alma|antenna|telescope|observatory|\bvlt\b|paranal|"
                        r"la silla|chajnantor|\belt\b|astronomer|people", re.I)   # ESO: its own buildings


def cached_page(work, url, params=None):
    key = short_hash(url, json.dumps(params or {}, sort_keys=True))
    f = work / "api_cache" / f"{key}.html"
    if f.exists():
        return f.read_text(encoding="utf-8")
    text = http_get(url, params).text
    f.parent.mkdir(exist_ok=True)
    f.write_text(text, encoding="utf-8")
    return text


def space_site_iter(site, query, work, q):
    """Search one of the ESA/ESO sites; short clips (no episodes, no fulldome), 1080p or better."""
    base, path = SPACE_SITES[site]
    try:
        listing = cached_page(work, base + path, {"search": query})
    except Exception as e:
        print(f"      {site}: search failed ({e})")
        return
    ids = list(dict.fromkeys(re.findall(re.escape(path) + r"([a-z0-9_]+)/\"", listing)))
    taken = 0
    for vid in [i for i in ids if i not in ("feed", "archive", "search")][:40]:
        if taken >= SPACE_PER_QUERY:
            break
        if "dome" in vid or vid.endswith("_fd") or "cast" in vid or vid.startswith(("astro_", "ann")):
            continue
        try:
            page = cached_page(work, f"{base}{path}{vid}/")
        except Exception:
            continue
        title = html.unescape((re.findall(r"<h1[^>]*>([^<]*)", page) or [""])[0]).strip()
        if SPACE_SKIP.search(title) or BLOCK.search(title) or COLLAGE.search(title):
            continue                                # (the site's own search already matched the words)
        m = re.search(r"Duration:</t[hd]><td[^>]*>(?:(\d+) m )?(\d+) s", page)
        secs = (int(m.group(1) or 0) * 60 + int(m.group(2))) if m else 0
        if not 6 <= secs <= 180:                    # long ones are documentaries with narration and titles
            continue
        links = re.findall(r'href="(https?://[^"]+/videos/([a-z0-9_]+)/' + re.escape(vid) + r'\.(?:mp4|m4v))"', page)
        pick = next((u for fmt in SPACE_FORMATS for u, f in links if f == fmt and q.video_ok(*probe_dims(u))
                     and 0 < remote_size(u) <= SPACE_MAX_BYTES), None)
        if not pick:
            continue
        credit_html = (re.findall(r'<div class="credit"><p>(.*?)(?:<br|</p>)', page, re.S) or [""])[0]
        credit_html = re.split(r"Music:|<strong>Music", credit_html)[0]      # (their music is not used)
        credit = html.unescape(re.sub(r"<[^>]+>", "", credit_html)).strip(" ;,.") or {"esa": "ESA/Hubble", "webb": "ESA/Webb",
                                                                                 "eso": "ESO"}[site]
        thumb = (re.findall(r'og:image" content="([^"]+)"', page) or [""])[0].replace("http://", "https://")
        if thumb:
            why = q.precheck(thumb, work / "thumbs" / f"{site}_{vid}.jpg")
            if why:
                print(f"      skip before download ({why}): {site}_{vid}")
                continue
        taken += 1
        dest = work / "footage" / f"{site}_{vid}.mp4"
        lite = next((u for u, f in links if f in ("medium_podcast", "medium_mpeg1", "hd_and_apple") and u != pick), None)
        full_url = ""
        if q.preview_mode and lite and not dest.exists() and 0 < remote_size(lite) <= 15e6:
            # like Pixabay: judge a smaller copy, fetch the full-size part only if the clip is chosen
            w, h = probe_dims(pick)
            prev = work / "footage" / f"{site}_{vid}_preview.mp4"
            PREVIEW_OF[prev] = {"url": pick, "dest": work / "footage" / f"{site}_{vid}_{w}.mp4", "w": w, "h": h}
            PROBES[str(prev)] = [w, h]              # judged as the full file it stands for
            dest, pick, full_url = prev, lite, pick
        META[dest] = {"source": f"{credit} (CC BY 4.0)", "title": f"{title} ({base}{path}{vid}/)",
                      "credit": credit, "burn_credit": credit, "full_url": full_url}
        yield fetch_part(pick, dest, remote_length(pick))   # only the usable part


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


def meta_from_cache(work):
    """Source info rebuilt from the saved API answers (work/api_cache), keyed like clip_id():
    for clips that came from a saved choice and were not searched in this run."""
    out = {}
    for f in (work / "api_cache").glob("*.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        for h in data.get("hits", []):                       # Pixabay
            if "id" in h and "pageURL" in h:
                vids = [v for v in (h.get("videos") or {}).values() if v.get("url")]
                best = sharpest(vids) if vids else {}
                out[f"pixabay_{h['id']}"] = {"source": "Pixabay (Pixabay Content License)",
                                              "title": h["pageURL"], "credit": h.get("user", ""),
                                              "tags": h.get("tags", ""),
                                              "full": [best.get("url", ""), best.get("width") or 0]}
        for v in data.get("videos", []):                     # Pexels
            if isinstance(v, dict) and "id" in v and "url" in v:
                out[f"pexels_{v['id']}"] = {"source": "Pexels (Pexels License)", "title": v["url"],
                                             "credit": (v.get("user") or {}).get("name", ""),
                                             "tags": v["url"].rstrip("/").rsplit("/", 1)[-1].replace("-", " ")}
        for pg in (data.get("query") or {}).get("pages", {}).values():   # Wikimedia Commons
            info = (pg.get("videoinfo") or pg.get("imageinfo") or [{}])[0]
            meta = info.get("extmetadata", {})
            title = pg.get("title", "")
            m = {"source": f"Wikimedia Commons ({meta.get('LicenseShortName', {}).get('value', '').strip()})",
                 "title": f"{title} (https://commons.wikimedia.org/wiki/{title.replace(' ', '_')})",
                 "credit": re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "")).strip(),
                 "tags": title + " " + re.sub(r"<[^>]+>", " ", meta.get("ImageDescription", {}).get("value", ""))}
            out[f"{'commons' if 'videoinfo' in pg else 'commonsimg'}_{short_hash(title)}"] = m
        for item in (data.get("collection") or {}).get("items", []):     # NASA
            d = (item.get("data") or [{}])[0]
            if "nasa_id" in d:
                nid = re.sub(r"[^A-Za-z0-9_-]", "_", d["nasa_id"])[:80]
                out[f"nasa_{nid}"] = out[f"nasaimg_{nid}"] = dict(
                    _nasa_meta(d), tags=" ".join([d.get("title", ""), *d.get("keywords", [])]))
        for s in data.get("results", []):                    # Freesound (sounds and music)
            if isinstance(s, dict) and "id" in s and "name" in s:
                lic = "CC0" if "zero" in s.get("license", "zero") else "CC BY - credit required"
                m = {"source": f"Freesound ({lic})", "credit": s.get("username", ""),
                     "title": f"{s['name']} (https://freesound.org/s/{s['id']}/)"}
                out[f"freesound_{s['id']}"] = out[f"fsmusic_{s['id']}"] = m
    return out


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
              "nasa": lambda: nasa_video_iter(query, work, q),
              "esa": lambda: space_site_iter("esa", query, work, q),
              "webb": lambda: space_site_iter("webb", query, work, q),
              "eso": lambda: space_site_iter("eso", query, work, q)}
    if q.mix_stills:
        makers["images"] = lambda: nasa_image_iter(query, work, q)
    yield from take_turns((s, query, makers[s]()) for s in sources if s in makers and s not in DISABLED)
    if "images" in sources and "images" not in DISABLED and not q.mix_stills:
        yield from take_turns([("images", query, nasa_image_iter(query, work, q))])
