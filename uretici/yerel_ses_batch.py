"""Many sentences in your voice with ONE model load (called by ses.py for the 'yerel' voice engine).
Runs in ComfyUI's Python:  python_embeded\\python.exe uretici\\yerel_ses_batch.py jobs.json
jobs.json: {"ref": "voice sample.wav", "jobs": [{"text": "...", "out": "....wav"}, ...]} - files that exist are kept."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))


def main():
    from uretici import yerel_ses
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    todo = [j for j in job["jobs"] if not (Path(j["out"]).exists() and Path(j["out"]).stat().st_size > 0)]
    for k, j in enumerate(todo, 1):
        tmp = Path(j["out"]).with_suffix(".part.wav")
        yerel_ses.speak(j["text"], job["ref"], tmp)
        tmp.replace(j["out"])
        print(f"  voice {k}/{len(todo)}: {j['text'][:60]}", flush=True)


if __name__ == "__main__":
    code = 0
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        code = 1
    finally:
        sys.stdout.flush()
        os._exit(code)                  # (the voice model can hang while Python closes; the work is saved)
