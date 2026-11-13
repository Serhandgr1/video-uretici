"""AI pictures made on this computer (ComfyUI + FLUX.1 schnell, Apache 2.0 - free for commercial use) for the
paragraphs that stock footage cannot show (an ancient Egyptian kohl-lined eye, an alabaster perfume jar ...).

ComfyUI is NOT left running: start() opens it only while pictures are made, stop() closes it, so the graphics
card is free for games the rest of the time (ai_durdur.bat closes it at once; pictures made so far are kept).

Hardware first (the PC crashed once, BSOD 0x0A, while FLUX was still in video memory and the upscaler ran):
ComfyUI keeps RESERVE_GB of video memory free, all pictures are drawn first, then FLUX is taken out of video
memory, and the upscaler runs on the processor (on the graphics card it froze the PC twice).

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
UPSCALER = "RealESRGAN_x4plus.pth"   # BSD-3: free for commercial use; adds detail instead of blurring
OUT_W, OUT_H = 3840, 2160            # stored size: what the montaj uses for photos (slow zoom stays sharp)
W, H = 1024, 576             # drawn at this size (3x faster than 1344x768, same look), then upscaled to 4K
STEPS = 3                   # schnell: 3 steps looked the same as 4 in the test, 25% faster
# the same look for every picture of a video, so they read as one film. It depends on the video's category: until
# 13 Nov one Egyptian look was used for EVERY video (the Mars test got oil lamps and a pyramid). [SETTINGS | ai_style:
# ...] replaces it for one video.
_END = "soft shadows, rich detail, shallow depth of field, no text, no letters, no watermark"
STYLES = {
    "egypt": "cinematic film still, photorealistic, ancient Egypt around 1300 BC, warm oil-lamp and golden hour light, "
             "muted earthy colours, " + _END,
    "ancient": "cinematic film still, photorealistic, the ancient world, warm oil-lamp and golden hour light, "
               "muted earthy colours, " + _END,
    "history": "cinematic film still, photorealistic, historical period scene, warm candle and window light, "
               "muted natural colours, " + _END,
    "sleep_space": "cinematic film still, photorealistic, science documentary, space exploration and other worlds, "
                   "realistic modern spacesuits and habitats, soft natural light, muted rust red and deep blue colours, "
                   + _END,
    "nature": "cinematic nature documentary still, photorealistic, soft natural light, calm muted colours, " + _END,
    "prehistory": "cinematic film still, photorealistic, the prehistoric Earth, soft natural light, misty atmosphere, "
                  "muted earthy colours, " + _END,
    "modern": "cinematic film still, photorealistic, present day, soft natural light, calm muted colours, " + _END,
}
STYLE = STYLES["egypt"]


def use_style(category=None):
    """Set the look for this video: [SETTINGS | ai_style: ...] if given, else the category's look."""
    global STYLE
    try:
        from .metin import SETTINGS
        custom = str(SETTINGS.get("ai_style") or "").strip()
    except Exception:
        custom = ""
    STYLE = custom or STYLES.get(str(category or ""), "cinematic film still, photorealistic, soft natural light, "
                                                       "calm muted colours, " + _END)
    return STYLE
BELOW_NORMAL = 0x00004000
RESERVE_GB = 3              # video memory ComfyUI must leave free (the driver and Windows need room too)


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
                                      "--listen", "127.0.0.1", "--disable-auto-launch",
                                      "--reserve-vram", str(RESERVE_GB),
                                      # pinned RAM for the 8 GB model crashed ComfyUI (access violation) with ~7 GB
                                      # free while the approval page was open (3 Nov)
                                      "--disable-pinned-memory",
                                      # then it crashed again moving FLUX out for the VAE (async offload): the VAE
                                      # runs on the processor (a few seconds per picture), nothing has to move
                                      "--cpu-vae", "--disable-async-offload"],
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


def upscale_nodes(image, prefix):
    """Real-ESRGAN x4 (1344x768 -> 5376x3072), then down to 2560x1440: more real detail than a plain resize."""
    return {
        "10": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": UPSCALER}},
        "11": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["10", 0], "image": image}},
        "12": {"class_type": "ImageScale", "inputs": {"image": ["11", 0], "upscale_method": "lanczos",
                                                     "width": OUT_W, "height": OUT_H, "crop": "center"}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["12", 0], "filename_prefix": prefix}},
    }


def upscale(src, out):
    """(GPU upscaler - NOT used any more: it froze the PC on ROCm/Windows. See buyut_cpu.py.)"""
    import shutil
    name = "dz_in_" + Path(src).name
    shutil.copy2(src, ROOT / "ComfyUI" / "input" / name)
    wf = {"20": {"class_type": "LoadImage", "inputs": {"image": name}}, **upscale_nodes(["20", 0], "dz_up_" + Path(out).stem)}
    return _run(wf, out)


def _post(path, obj):
    req = urllib.request.Request(URL + path, data=json.dumps(obj).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def vram_free_gb():
    try:
        with urllib.request.urlopen(URL + "/system_stats", timeout=5) as r:
            d = json.loads(r.read())
        return round(d["devices"][0]["vram_free"] / 1e9, 1)
    except Exception:
        return None


def free_video_memory():
    """Takes every model (FLUX, text encoders) out of video memory."""
    try:
        _post("/free", {"unload_models": True, "free_memory": True})
    except Exception:
        pass
    time.sleep(3)


def make_all(items, log=print, upscale=True):
    """items: [(prompt, out_png, seed)]. Draws every missing picture first (FLUX in video memory), then takes FLUX
    out and upscales them (upscaler alone in video memory). A stopped run continues where it was.
    upscale=False (approval page): out is only a quick stretched copy of the drawing and <name>_raw.png stays
    next to it - finish() upscales the ones you choose (37 pictures took 28 min on the processor, 30 Oct)."""
    todo = [(p, Path(o), s) for p, o, s in items if not (Path(o).exists() and Path(o).stat().st_size > 0)]
    for k, (prompt, out, seed) in enumerate(todo, 1):
        raw = out.with_name(out.stem + "_raw.png")
        if not raw.exists():
            t = time.time()
            _run(workflow(prompt, seed, "dz_" + out.stem), raw)
            log(f"  picture {k}/{len(todo)}: {out.name} ({time.time() - t:.0f} s, free video memory {vram_free_gb()} GB)")
    # no free_video_memory() here: moving FLUX out of video memory crashed ComfyUI (access violation) under RAM
    # pressure, 3 Nov; the upscaler runs on the processor, and closing ComfyUI (Comfy.__exit__) frees the card
    if todo and not upscale:
        from PIL import Image
        for _, out, _ in todo:
            Image.open(out.with_name(out.stem + "_raw.png")).convert("RGB").resize((1920, 1080), Image.LANCZOS).save(out)
        return [Path(o) for _, o, _ in items]
    if todo:
        # the upscaler runs on the PROCESSOR: on the graphics card (ROCm, Windows) it froze the PC twice (24 Oct)
        log(f"  upscaling {len(todo)} picture(s) on the processor (~1 min each) ...")
        args = [str(x) for _, out, _ in todo for x in (out.with_name(out.stem + "_raw.png"), out)]
        subprocess.run([str(PY), str(HERE / "uretici" / "buyut_cpu.py"), *args], check=False)
        for _, out, _ in todo:
            if out.exists():
                out.with_name(out.stem + "_raw.png").unlink(missing_ok=True)
    return [Path(o) for _, o, _ in items]


def finish(paths, log=print):
    """Upscale the pictures made with make_all(upscale=False) that you chose (those with a _raw.png left)."""
    todo = [Path(p) for p in paths if Path(p).with_name(Path(p).stem + "_raw.png").exists()]
    if not todo:
        return
    log(f"  upscaling the {len(todo)} AI picture(s) you chose, on the processor (~1 min each) ...")
    big = {out: out.with_name(out.stem + "_big.png") for out in todo}  # (buyut_cpu skips an existing target)
    args = [str(x) for out in todo for x in (out.with_name(out.stem + "_raw.png"), big[out])]
    subprocess.run([str(PY), str(HERE / "uretici" / "buyut_cpu.py"), *args], check=False)
    for out in todo:
        if big[out].exists():                       # a failed upscale keeps the quick copy: the video still works
            big[out].replace(out)
            out.with_name(out.stem + "_raw.png").unlink(missing_ok=True)


def make(prompt, out, seed=1):
    """One picture (drawn, FLUX taken out of video memory, upscaled)."""
    return make_all([(prompt, out, seed)])[0]


def _run(wf, out, timeout=600):
    out = Path(out)
    pid = _post("/prompt", {"prompt": wf})["prompt_id"]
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
    raise RuntimeError(f"picture not ready after {timeout} s: {out.name}")


if __name__ == "__main__":                          # python -m uretici.ai_gorsel "prompt" out.png [seed]
    with Comfy():
        print(make(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1))
