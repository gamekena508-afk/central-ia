#!/usr/bin/env python3
"""Score Célia V2 reference using Resemblyzer, CPU only.

Comparisons are cosine similarities, NOT percentages of identity.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ambientes/qwen3-tts-addon"))
from resemblyzer import VoiceEncoder, preprocess_wav

REF = ROOT / "data/referencias-voz/oficiais-xtts-migradas/celia-oficial-v2.wav"
BENCH = ROOT / "data/experimentos/benchmarks/celia-piper-expressivo-v1/20261118"
OUT = ROOT / "data/experimentos/datasets/celia/piper-expressivo-v1-v2/auto-qwen/celiaspeaker-calibration.json"

def embed(path: Path, enc: VoiceEncoder):
    return enc.embed_utterance(preprocess_wav(path), return_partials=False)

def main():
    enc = VoiceEncoder(device="cpu")
    target = embed(REF, enc)
    positive = []
    negative = []
    for n in range(1, 11):
        for name, dest in ((f"omni-{n:02d}.wav", positive), (f"piper-amy-{n:02d}.wav", negative)):
            p = BENCH / name
            if p.is_file():
                sim = float(np.dot(target, embed(p, enc)))
                dest.append({"wav": name, "cosine": round(sim, 5)})
                print(name, round(sim, 4), flush=True)
    pos_scores = [row["cosine"] for row in positive]
    neg_scores = [row["cosine"] for row in negative]
    # O benchmark teve um outlier forte (omni-04), entao usar limiar robusto.
    # Exigir pelo menos 9/10 V2 acima do maior negativo + margem 0,08.
    threshold = None
    candidate_threshold = max(neg_scores) + 0.08
    tp = sum(v >= candidate_threshold for v in pos_scores)
    fp = sum(v >= candidate_threshold for v in neg_scores)
    if len(pos_scores) >= 10 and len(neg_scores) >= 10 and tp >= 9 and fp == 0:
        threshold = round(candidate_threshold, 4)
    report = {"method":"resemblyzer-0.1.4-cosine", "positive_omni_v2":positive,
              "negative_piper_amy":negative, "threshold_calibrated":threshold,
              "positive_above_threshold":tp, "negative_above_threshold":fp,
              "outlier_warning":"omni-04 abaixo dos demais positivos; revisão humana obrigatória",
              "usable_auto_speaker_gate":threshold is not None,
              "note":"Audio benchmark V2 is a calibration reference only, not training corpus; scores are not percentages."}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("CALIBRATION",json.dumps({"pos_min":min(pos_scores),"neg_max":max(neg_scores),"threshold":threshold}),flush=True)

if __name__=="__main__":main()
