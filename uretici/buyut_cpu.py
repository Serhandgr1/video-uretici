"""Real-ESRGAN x4 on the PROCESSOR (never the graphics card): on the RX 7700 XT with ROCm on Windows the upscaler
froze / crashed the whole PC twice (24 Oct). Run with ComfyUI's Python (it has torch and spandrel):
  python_embeded\\python.exe uretici\\buyut_cpu.py in1.png out1.png [in2.png out2.png ...]
Each picture: 2x with Real-ESRGAN (1024x576 -> 2048x1152): plenty for the 1080p video, ~3x faster than 4x."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
MODEL = HERE / "ai_gorsel" / "ComfyUI_windows_portable" / "ComfyUI" / "models" / "upscale_models" / "RealESRGAN_x2plus.pth"
OUT_W, OUT_H = 2048, 1152
TILE = 256                       # pieces of the picture at a time (little memory, stays responsive)


def main(pairs):
    import numpy as np
    import torch
    from PIL import Image
    from spandrel import ModelLoader
    torch.set_num_threads(max(2, (os.cpu_count() or 4) - 2))       # two cores stay free for the computer
    desc = ModelLoader().load_from_file(str(MODEL))
    net, S = desc.model.eval().to("cpu"), desc.scale
    for src, out in pairs:
        if Path(out).exists():
            continue
        im = np.asarray(Image.open(src).convert("RGB"), np.float32) / 255.0
        x = torch.from_numpy(im).permute(2, 0, 1)[None]
        _, _, h, w = x.shape
        y = torch.zeros(1, 3, h * S, w * S)
        pad = 8
        with torch.inference_mode():
            for top in range(0, h, TILE):
                for left in range(0, w, TILE):
                    t0, l0 = max(0, top - pad), max(0, left - pad)
                    t1, l1 = min(h, top + TILE + pad), min(w, left + TILE + pad)
                    o = net(x[:, :, t0:t1, l0:l1]).clamp(0, 1)
                    ct, cl = (top - t0) * S, (left - l0) * S
                    th, tw = (min(h, top + TILE) - top) * S, (min(w, left + TILE) - left) * S
                    y[:, :, top * S:top * S + th, left * S:left * S + tw] = o[:, :, ct:ct + th, cl:cl + tw]
        big = Image.fromarray((y[0].permute(1, 2, 0).numpy() * 255).round().astype(np.uint8))
        big = big.resize((OUT_W, OUT_H), Image.LANCZOS)
        tmp = Path(out).with_suffix(".part.png")
        big.save(tmp)
        tmp.replace(out)
        print(f"  upscaled {Path(out).name}", flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        main(list(zip(a[0::2], a[1::2])))
    finally:
        sys.stdout.flush()
        os._exit(0)
