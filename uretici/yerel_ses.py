"""Voice-over in YOUR voice, made on this computer: Chatterbox Multilingual (Resemble AI, MIT licence, Turkish
supported) copies the voice of a short clean recording (the Ülker recording) and reads the script with it.

It runs in ComfyUI's Python (that one has PyTorch for the AMD card); its own libraries live in ai_gorsel/ses_lib so
ComfyUI is not touched. Like the picture tool it only runs while it reads, then the graphics card is free.

  python_embeded\\python.exe -m uretici.yerel_ses <reference.wav> <text file> <out.wav>
Every output carries Resemble's inaudible PerTh watermark (responsible-AI marking; it does not change the sound).
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
LIB = HERE / "ai_gorsel" / "ses_lib"
os.environ.setdefault("HF_HOME", str(HERE / "ai_gorsel" / "hf"))       # model files next to the tool, not in C:\Users
if str(LIB) not in sys.path:
    sys.path.insert(0, str(LIB))

_MODEL = []


def model():
    if not _MODEL:
        import torch
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        _MODEL.append(ChatterboxMultilingualTTS.from_pretrained(device=dev))
    return _MODEL[0]


def speak(text, ref, out, exaggeration=0.4, cfg_weight=0.5, temperature=0.7):
    """One piece of text (a sentence or a short paragraph) -> out.wav in the voice of ref."""
    import soundfile as sf
    m = model()
    wav = m.generate(text, language_id="tr", audio_prompt_path=str(ref), exaggeration=exaggeration,
                     cfg_weight=cfg_weight, temperature=temperature)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(out), wav.squeeze(0).detach().cpu().numpy(), m.sr)     # (torchaudio.save needs torchcodec)
    return out


if __name__ == "__main__":
    ref, src, out = sys.argv[1], sys.argv[2], sys.argv[3]
    speak(Path(src).read_text(encoding="utf-8").strip(), ref, out)
    print(out)
