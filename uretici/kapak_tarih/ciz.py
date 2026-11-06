"""Cover pictures: 4 concepts x 3 seeds, drawn raw (1024x576) so the best one can be chosen before upscaling."""
import sys
from pathlib import Path

sys.path.insert(0, r"C:\Users\Gaming\Desktop\pykurulum_v2")
from uretici import ai_gorsel as ag

OUT = Path(__file__).resolve().parent
P = {
    "fA": "deep night-blue starry sky over the pyramids of Giza lit by warm golden torchlight, the Nile river "
          "reflecting gold in the foreground, on the right a dark silhouette of an ancient Egyptian pharaoh seen "
          "from the side wearing a glowing golden crown, majestic and calm, the left half of the picture is open "
          "dark blue night sky, cinematic matte painting, no text, no letters",
    "fB": "oil painting, warm golden painterly portrait of a young ancient Egyptian pharaoh wearing the blue and "
          "gold striped nemes headdress and a golden collar, face turned slightly to the left, behind him a sunlit "
          "Egyptian temple with tall columns and the Nile at golden hour, dramatic warm light, rich detail, "
          "classical history painting, no text, no letters",
    "nA": "deep night-blue starry sky over desert ruins of an ancient Egyptian city, a thin crescent moon, "
          "a faint warm golden glow on the horizon, calm and quiet, no people, dark blue tones, "
          "cinematic matte painting, no text, no letters",
    "nB": "oil painting, painterly portrait of the beautiful ancient Egyptian queen Nefertiti wearing her tall "
          "flat-topped blue crown with a golden band, elegant long neck, wide golden collar necklace, face in "
          "profile looking up toward golden sun rays of the sun disc, sunlit palace with columns behind her, "
          "warm golden light, classical history painting, no text, no letters",
    "tA": "deep night-blue starry sky over the Valley of the Kings in Egypt, dark limestone cliffs, at the bottom "
          "right a stone staircase cut into the rock leads down to a sealed tomb doorway glowing with warm golden "
          "candle light from inside, calm and mysterious, the left half of the picture is open dark blue night sky, "
          "cinematic matte painting, no people, no text, no letters",
    "tB": "oil painting, warm golden painterly portrait of the young boy pharaoh Tutankhamun, about eighteen years "
          "old, wearing the blue and gold striped nemes headdress with a golden cobra and a wide golden collar, "
          "calm sad eyes, face turned slightly to the left, behind him a candle-lit tomb chamber full of golden "
          "treasures, dramatic warm light, rich detail, classical history painting, no text, no letters",
    "bD": "inside a dark old observatory at night with brass telescopes and stacks of old books, a large glass sphere "
          "on a wooden table holds a small swirling black hole with a glowing orange ring of light, the silhouette of a "
          "scientist in a long coat stands beside it looking into it, the starry sky and the milky way through the open "
          "dome above, warm candle light and cool blue starlight, mysterious and calm, cinematic matte painting, highly "
          "detailed, no text, no letters",
    "gA": "a glowing golden sun in the centre of deep dark space, the eight planets of the solar system around it on "
          "thin elegant golden orbit rings seen at an angle, jupiter and saturn with its rings clearly visible, "
          "warm gold and amber light against deep navy blue starry space, soft glow, calm and majestic, the upper "
          "third of the picture is open dark starry sky, cinematic digital painting, highly detailed, no text, no letters",
}

with ag.Comfy():
    for key, prompt in P.items():
        if len(sys.argv) > 1 and key not in sys.argv[1:]:
            continue
        for seed in (11, 22, 33):
            out = OUT / f"raw_{key}_{seed}.png"
            if out.exists():
                continue
            wf = ag.workflow(prompt, seed, f"dz_kapak_{key}_{seed}")
            wf["4"]["inputs"]["text"] = prompt          # without the video STYLE (paintings must stay paintings)
            wf["7"]["inputs"]["steps"] = 4
            ag._run(wf, out)
            print(out.name, "free video memory", ag.vram_free_gb(), "GB", flush=True)
    pass                                            # (closing ComfyUI frees the card; /free crashed it, 3 Nov)
print("done")
