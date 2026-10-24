"""ses_yap.bat: a text (or a .txt file) read in your voice -> one .wav. Run with ComfyUI's Python (it has the
PyTorch for the AMD card):  python_embeded\\python.exe uretici\\yerel_ses_cli.py "text or file.txt" out.wav

The voice comes from ses_ornegi.wav in the project folder when it is there (any short clean recording of you),
otherwise from the Ülker recording. Long texts are read sentence by sentence and joined with short pauses."""
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))


def main():
    from uretici import yerel_ses
    src, out = sys.argv[1], Path(sys.argv[2])
    text = Path(src).read_text(encoding="utf-8") if src.lower().endswith(".txt") and Path(src).exists() else src
    ref = HERE / "ses_ornegi.wav"
    if not ref.exists():
        ref = HERE / "videolar" / "ulker" / "ulker-iyileştirilmiş-v2.wav"
    sents = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", " ".join(text.split())) if s.strip()]
    tmp = out.parent / (out.stem + "_parcalar")
    tmp.mkdir(parents=True, exist_ok=True)
    parts = []
    for i, s in enumerate(sents, 1):
        f = tmp / f"{i:04d}.wav"
        if not f.exists():
            yerel_ses.speak(s, ref, f)
        parts.append(f)
        print(f"  {i}/{len(sents)}  {s[:60]}", flush=True)
    sil = tmp / "sessizlik.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "0.45", str(sil)])
    lst = tmp / "liste.txt"
    lst.write_text("\n".join(f"file '{p.as_posix()}'\nfile '{sil.as_posix()}'" for p in parts), encoding="utf-8")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-af", "loudnorm=I=-18:TP=-2:LRA=7", "-ar", "48000", "-ac", "1", str(out)])
    print(out, flush=True)


if __name__ == "__main__":
    try:
        main()
    finally:
        sys.stdout.flush()
        os._exit(0)                     # (the voice model can hang while Python closes; the work is saved)
