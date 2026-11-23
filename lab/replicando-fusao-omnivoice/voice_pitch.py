"""Analisa distribuição de F0 para detectar desvio de registro vocal.

F0 não classifica sexo/gênero de uma voz; usar somente como alarme de mudança de registro.
"""
from pathlib import Path
import numpy as np
import soundfile as sf
import librosa


def estimate(path: Path):
    x, sr = sf.read(str(path), dtype="float32", always_2d=True)
    x = x.mean(axis=1)
    if x.size == 0 or np.max(np.abs(x)) < 1e-4:
        return {"valid": False, "reason": "silence"}
    # Analisar somente os primeiros 12 segundos a 16 kHz.
    if sr != 16000:
        x = librosa.resample(x[: int(sr * 12)], orig_sr=sr, target_sr=16000)
    else:
        x = x[: 16000 * 12]
    hop = 256
    f0 = librosa.yin(x, fmin=65, fmax=500, sr=16000, frame_length=2048, hop_length=hop)
    rms = librosa.feature.rms(y=x, frame_length=2048, hop_length=hop)[0]
    f0 = f0[: len(rms)]
    rms = rms[: len(f0)]
    mask = (rms > max(0.007, float(np.quantile(rms, .45) * .65))) & (f0 > 72) & (f0 < 495)
    voiced = f0[mask]
    if len(voiced) < 8:
        return {"valid": False, "reason": "no reliable pitch"}
    return {"valid": True, "f0_median": round(float(np.median(voiced)), 1),
            "f0_p10": round(float(np.percentile(voiced, 10)), 1),
            "f0_p90": round(float(np.percentile(voiced, 90)), 1),
            "voiced_frames": int(mask.sum())}


if __name__ == "__main__":
    import sys
    for x in sys.argv[1:]:
        print(Path(x).name, estimate(Path(x)), flush=True)
