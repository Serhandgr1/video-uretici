"""AI pictures made on this computer (ComfyUI + FLUX.1 schnell, Apache 2.0 - free for commercial use) for the
paragraphs that stock footage cannot show (an ancient Egyptian kohl-lined eye, an alabaster perfume jar ...).

ComfyUI is NOT left running: start() opens it only while pictures are made, stop() closes it, so the graphics
card is free for games the rest of the time (ai_durdur.bat closes it at once; pictures made so far are kept).

  from uretici import ai_gorsel
  with ai_gorsel.Comfy():
      ai_gorsel.make("a close-up of an ancient Egyptian eye with black kohl makeup", out_path, seed=1)
"""
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .ortak import HERE

ROOT = HERE / "ai_gorsel" / "ComfyUI_windows_portable"
PY = ROOT / "python_embeded" / "python.exe"
PORT = 8188
URL = f"http://127.0.0.1:{PORT}"
UNET = "flux1-schnell-Q5_K_S.gguf"
T5 = "t5-v1_1-xxl-encoder-Q5_K_M.gguf"
CLIP_L = "clip_l.safetensors"
VAE = "ae.safetensors"
W, H = 1344, 768            # ~16:9, what FLUX draws well; scaled to 1920x1080 in the video
STEPS = 4                   # schnell is made for 1-4 steps
# the same look for every picture of a video, so they read as one film
STYLE = ("cinematic film still, photorealistic, ancient Egypt around 1300 BC, warm oil-lamp and golden hour light, "
         "soft shadows, rich detail, shallow depth of field, muted earthy colours, no text, no letters, no watermark")
BELOW_NORMAL = 0x00004000


def ready():
    try:
        with urllib.request.urlopen(URL + "/system_stats", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def available():
    """True when ComfyUI and the model files are installed."""
    m = ROOT / "ComfyUI" / "models"
    return PY.exists() and all(p.exists() for p in (m / "unet" / UNET, m / "clip" / T5, m / "clip" / CLIP_L,
                                                     m / "vae" / VAE))


class Comfy:
    """Opens ComfyUI for the 'with' block (if it is not open already) and closes it afterwards."""

    def __enter__(self):
        self.proc = None
        if ready():
            return self
        log = open(HERE / "work" / "comfy.log", "w", encoding="utf-8", errors="ignore")
        self.proc = subprocess.Popen([str(PY), "-s", str(ROOT / "ComfyUI" / "main.py"), "--port", str(PORT),
                                      "--listen", "127.0.0.1", "--disable-auto-launch"],
                                     cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT,
                                     creationflags=BELOW_NORMAL if os.name == "nt" else 0)
        for _ in range(120):
            if ready():
                return self
            if self.proc.poll() is not None:
                raise RuntimeError("ComfyUI did not start - see work/comfy.log")
            time.sleep(2)
        raise RuntimeError("ComfyUI did not answer in 4 minutes - see work/comfy.log")

    def __exit__(self, *exc):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(20)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def workflow(prompt, seed, prefix):
    text = f"{prompt}, {STYLE}"
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": UNET}},
        "2": {"class_type": "DualCLIPLoaderGGUF", "inputs": {"clip_name1": CLIP_L, "clip_name2": T5, "type": "flux"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": VAE}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": text, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["2", 0]}},
        "6": {"class_type": "EmptySD3LatentImage", "inputs": {"width": W, "height": H, "batch_size": 1}},
        "7": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0],
                                                   "latent_image": ["6", 0], "seed": seed, "steps": STEPS, "cfg": 1.0,
                                                   "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": prefix}},
    }


def _post(path, obj):
    req = urllib.request.Request(URL + path, data=json.dumps(obj).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def make(prompt, out, seed=1, timeout=600):
    """One picture for prompt -> out (PNG). Kept if it exists already (a stopped run continues where it was)."""
    out = Path(out)
    if out.exists() and out.stat().st_size > 0:
        return out
    pid = _post("/prompt", {"prompt": workflow(prompt, seed, "dz_" + out.stem)})["prompt_id"]
    t0 = time.time()
    while time.time() - t0 < timeout:
        with urllib.request.urlopen(f"{URL}/history/{pid}", timeout=30) as r:
            h = json.loads(r.read())
        if pid in h:
            st = h[pid].get("status", {})
            if st.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI error: {json.dumps(st)[:400]}")
            for node in h[pid].get("outputs", {}).values():
                for im in node.get("images", []):
                    q = urllib.parse.urlencode({"filename": im["filename"], "subfolder": im["subfolder"],
                                                "type": im["type"]})
                    with urllib.request.urlopen(f"{URL}/view?{q}", timeout=60) as r:
                        data = r.read()
                    out.parent.mkdir(parents=True, exist_ok=True)
                    tmp = out.with_suffix(".part")
                    tmp.write_bytes(data)
                    tmp.replace(out)
                    return out
        time.sleep(1.5)
    raise RuntimeError(f"picture not ready after {timeout} s: {prompt[:60]}")


if __name__ == "__main__":                          # python -m uretici.ai_gorsel "prompt" out.png [seed]
    with Comfy():
        print(make(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1))
