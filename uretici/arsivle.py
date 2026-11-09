"""Move finished, uploaded videos to the archive disk (the USB HDD) and free the SSD.

  arsivle.bat firavun_30dk nefertiti_35dk     those videos
  arsivle.bat --deneme firavun_30dk           only show what would happen (nothing is copied or deleted)
  arsivle.bat --klipler                       only the clip cache (clips no video on the SSD still needs)

For each video:
 1. The whole folder videolar/<video>/ is copied to <ARSIV>/videolar_arsiv/<video>/. Its klipler/ (hard links
    into work/footage on the SSD) become real copies there, so the video can be re-cut later from the archive.
 2. Every copied file is checked (same size, and the same first and last MB). Only then is the SSD folder deleted.
    A hard-linked clip is only "unlinked" there: the clip itself stays in work/footage while another video
    on the SSD still uses it.
Then the clip cache (work/footage): every clip that no video on the SSD uses any more (no hard link, not in
any secim.json on the SSD, not touched in the last 3 days, no video being made) goes to <ARSIV>/klip_arsiv/.
A clip that already has a copy in an archived video's klipler/ is linked to it there (no second copy).
work/arsiv.json then points to the archive, so the approval page still offers those clips in its
"earlier videos" row while the HDD is connected (without it they are simply left out).

The production itself always stays on the SSD: the HDD writes ~37 MB/s, montage would take hours there.
The archive folder: environment variable DZ_ARSIV, else D:\\DerinZaman.
"""
import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

from .ortak import HERE, chosen_clip_ids, clip_id, write_safely
from .temizle import busy

ARSIV = Path(os.environ.get("DZ_ARSIV", r"D:\DerinZaman"))
VIDEOS, WORK = HERE / "videolar", HERE / "work"
FOOTAGE = WORK / "footage"
MB, GB = 2 ** 20, 2 ** 30


def same(a, b):
    """Same size and the same first and last megabyte (a full hash of 30 GB over USB would take an hour)."""
    sa, sb = a.stat().st_size, b.stat().st_size
    if sa != sb:
        return False
    with open(a, "rb") as fa, open(b, "rb") as fb:
        if fa.read(MB) != fb.read(MB):
            return False
        if sa > 2 * MB:
            fa.seek(-MB, 2)
            fb.seek(-MB, 2)
            return fa.read(MB) == fb.read(MB)
    return True


def own_size(d):
    """What deleting this folder frees on the SSD: files that are not also linked from somewhere else."""
    return sum(p.stat().st_size for p in d.rglob("*") if p.is_file() and p.stat().st_nlink == 1)


def archive_video(name, dry):
    src, dst = VIDEOS / name, ARSIV / "videolar_arsiv" / name
    if not src.is_dir():
        print(f"  {name}: no such folder in videolar/ - skipped")
        return 0
    files = [p for p in src.rglob("*") if p.is_file()]
    total = sum(p.stat().st_size for p in files)
    frees = own_size(src)
    print(f"  {name}: {len(files)} files, {total / GB:.1f} GB to copy, frees {frees / GB:.1f} GB on the SSD")
    if dry:
        return frees
    t0, done = time.time(), 0
    for p in files:
        q = dst / p.relative_to(src)
        q.parent.mkdir(parents=True, exist_ok=True)
        if not (q.exists() and same(p, q)):
            shutil.copy2(p, q)
        done += p.stat().st_size
        if time.time() - t0 > 20:
            print(f"    {done / GB:.1f} / {total / GB:.1f} GB copied ...", flush=True)
            t0 = time.time()
    bad = [p for p in files if not (dst / p.relative_to(src)).exists() or not same(p, dst / p.relative_to(src))]
    if bad:
        print(f"    COPY CHECK FAILED for {len(bad)} file(s), e.g. {bad[0]} - the SSD folder is kept")
        return 0
    shutil.rmtree(src)
    print(f"    checked {len(files)} files on the archive disk, SSD folder deleted")
    return frees


def archive_clips(dry):
    """Clips of work/footage that no video on the SSD needs any more -> <ARSIV>/klip_arsiv/."""
    keep = chosen_clip_ids()                          # chosen for a video still on the SSD
    fresh = time.time() - 3 * 86400                   # a pre-search / video in progress may still want them
    moved, freed = [], 0
    in_videos = {p.name: p for p in (ARSIV / "videolar_arsiv").glob("*/klipler/*") if p.is_file()}
    for p in sorted(FOOTAGE.iterdir()) if FOOTAGE.is_dir() else []:
        if not p.is_file():
            continue
        st = p.stat()
        if st.st_nlink > 1 or clip_id(p) in keep or st.st_mtime > fresh:
            continue
        moved.append(p)
        freed += st.st_size
    print(f"  clip cache: {len(moved)} clips that no video on the SSD uses, {freed / GB:.1f} GB")
    if dry or not moved:
        return freed if dry else 0, {}
    target = ARSIV / "klip_arsiv"
    target.mkdir(parents=True, exist_ok=True)
    new_path, freed, t0 = {}, 0, time.time()
    for i, p in enumerate(moved):
        q = target / p.name
        if not q.exists():
            twin = in_videos.get(p.name)
            if twin is not None and same(p, twin):
                os.link(twin, q)                      # already in an archived video: no second copy
            else:
                shutil.copy2(p, q)
        if not same(p, q):
            print(f"    copy check failed: {p.name} - kept on the SSD")
            continue
        size = p.stat().st_size
        p.unlink()
        freed += size
        new_path[str(p)] = str(q)
        if time.time() - t0 > 20:
            print(f"    {i + 1} / {len(moved)} clips ...", flush=True)
            t0 = time.time()
    return freed, new_path


def repoint_archive(new_path, archived):
    """work/arsiv.json: clips that moved now point to the archive disk."""
    f = WORK / "arsiv.json"
    if not f.exists():
        return
    data = json.loads(f.read_text(encoding="utf-8"))
    n = 0
    for e in data.values():
        old = e.get("file", "")
        if old in new_path:
            e["file"] = new_path[old]
            n += 1
        elif old and not Path(old).exists():
            # a clip that only lived in an archived video's klipler/ (e.g. from the library): use that copy
            for v in e.get("videos", []):
                q = ARSIV / "videolar_arsiv" / v / "klipler" / Path(old).name
                if v in archived and q.exists():
                    e["file"] = str(q)
                    n += 1
                    break
    write_safely(f, json.dumps(data, ensure_ascii=False, indent=1))
    print(f"  work/arsiv.json: {n} clip paths now point to {ARSIV}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("videos", nargs="*", help="folder names in videolar/")
    ap.add_argument("--deneme", action="store_true", help="only show what would happen")
    ap.add_argument("--klipler", action="store_true", help="only the clip cache")
    a = ap.parse_args(argv)
    if not a.videos and not a.klipler:
        ap.print_help()
        return
    if not ARSIV.drive or not Path(ARSIV.drive + "\\").exists():
        sys.exit(f"The archive disk {ARSIV.drive} is not connected - plug in the HDD first.")
    if busy(WORK):
        sys.exit("A video is being made right now - archive after it has finished.")
    if not a.deneme:
        ARSIV.mkdir(parents=True, exist_ok=True)
    before = shutil.disk_usage(HERE).free
    print(f"Archive: {ARSIV}   ({'TRIAL - nothing changes' if a.deneme else 'copy, check, then free the SSD'})")
    freed, archived = 0, []
    for v in a.videos:
        got = archive_video(v.strip("\\/").split("\\")[-1].split("/")[-1], a.deneme)
        freed += got
        if got or a.deneme:
            archived.append(v)
    got, new_path = archive_clips(a.deneme)
    freed += got
    if not a.deneme:
        repoint_archive(new_path, set(archived))
        after = shutil.disk_usage(HERE).free
        print(f"Done. SSD free: {before / GB:.1f} GB -> {after / GB:.1f} GB. "
              f"Archive disk free: {shutil.disk_usage(ARSIV).free / GB:.0f} GB.")
    else:
        print(f"Would free about {freed / GB:.1f} GB on the SSD (SSD free now: {before / GB:.1f} GB).")


if __name__ == "__main__":
    main()
