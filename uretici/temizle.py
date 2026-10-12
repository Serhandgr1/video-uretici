"""Free disk space in the work folder (also after a run that stopped half-way).

  temizle.bat            temporary files of an unfinished montaj, clip previews and downloads that no video
                         has chosen; the cut pieces (work/segs, work/sections) stay so montaj is quicker
  temizle.bat --hepsi    also the cut pieces and every downloaded clip that is not chosen (empty cache)

Never deleted: finished videos and their voice (videolar/), clips chosen for any video (secim.json),
your library (kutuphane/), the API answers (work/api_cache).
"""
import argparse
import shutil
import subprocess
import sys

from .montaj import cleanup
from .ortak import HERE


def busy(work):
    for f in work.glob("calisiyor_*.txt"):
        pid = f.stem.split("_")[-1]
        if pid.isdigit() and f'"{pid}"' in subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"],
                                                         capture_output=True, text=True).stdout:
            return True
    return False


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hepsi", action="store_true", help="also the cut pieces and the whole download cache")
    a = ap.parse_args(argv)
    work = HERE / "work"
    if busy(work):
        sys.exit("A video is being made right now - run temizle.bat after it has finished.")
    before = shutil.disk_usage(work).free
    freed = cleanup(work, set(), everything=a.hepsi, all_temp=a.hepsi)
    after = shutil.disk_usage(work).free
    print(f"Freed {freed / 2 ** 30:.1f} GB. Free on the disk now: {after / 2 ** 30:.1f} GB "
          f"(was {before / 2 ** 30:.1f} GB).")


if __name__ == "__main__":
    main()
