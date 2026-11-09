"""Depth maps for still pictures (Depth Anything V2 Small, modeller/derinlik/da2_small), on the PROCESSOR only.
Run with ComfyUI's Python (it has torch + transformers):
    python_embeded\\python.exe uretici\\derinlik_cli.py list.txt
list.txt: one 'picture<TAB>depth.png' per line. Near = white, far = black (16-bit PNG, picture size / 2)."""
import os
import sys
from pathlib import Path

os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")        # never the graphics card (hardware safety)
os.environ.setdefault("HIP_VISIBLE_DEVICES", "")
HERE = Path(__file__).resolve().parent.parent
MODEL = HERE / "modeller" / "derinlik" / "da2_small"


def main():
    import numpy as np
    import torch
    from PIL import Image
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation
    torch.set_num_threads(max(2, (os.cpu_count() or 4) - 4))
    proc = AutoImageProcessor.from_pretrained(MODEL)
    model = AutoModelForDepthEstimation.from_pretrained(MODEL).to("cpu").eval()
    jobs = [l.split("\t") for l in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if "\t" in l]
    for i, (src, dst) in enumerate(jobs, 1):
        dst = Path(dst)
        if dst.exists():
            continue
        img = Image.open(src).convert("RGB")
        w, h = img.size
        small = img.resize((max(1, w // 2), max(1, h // 2)), Image.BICUBIC)
        with torch.no_grad():
            out = model(**proc(images=small, return_tensors="pt")).predicted_depth
        d = torch.nn.functional.interpolate(out[None] if out.dim() == 3 else out, size=small.size[::-1],
                                            mode="bicubic", align_corners=False)[0, 0].numpy()
        d = (d - d.min()) / max(1e-6, d.max() - d.min())
        tmp = dst.with_name(dst.stem + ".part.png")
        Image.fromarray((d * 65535).astype(np.uint16)).save(tmp)
        tmp.replace(dst)
        print(f"  derinlik {i}/{len(jobs)} {Path(src).name}", flush=True)


if __name__ == "__main__":
    try:
        main()
    finally:
        sys.stdout.flush()
