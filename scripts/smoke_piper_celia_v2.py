#!/usr/bin/env python3
"""Smoke técnico de uma etapa de Piper com WAVs novos Qwen3, sem GPU.

Não cria checkpoint final nem altera a voz de produção. Apaga nada.
"""
from __future__ import annotations
import json
import os
import subprocess
import sys
import wave
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data/experimentos/datasets/celia/piper-expressivo-v1-v2/auto-qwen"
OUT=DATA/"smoke-piper"
CKPT=ROOT/"data/experimentos/benchmarks/celia-piper-expressivo-v1/20261118/weights/epoch=3642-val_mel=0.3319.ckpt"
PY=ROOT/"ambientes/celia-omni-win/Scripts/python.exe"

def main():
    rows=[json.loads(x) for x in (DATA/"generation.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    samples=[]
    known=set()
    for rec in rows:
        if rec.get("status") not in ("auto_approved", "qa_pass") or rec.get("text_sha256") in known:
            continue
        known.add(rec["text_sha256"])
        samples.append(rec)
        if len(samples)>=10:break
    if len(samples)<8:
        raise RuntimeError("Precisa de 8 amostras de geração real")
    (OUT/"wav").mkdir(parents=True, exist_ok=True)
    manifest=[]
    for rec in samples:
        wav=OUT/"wav"/(rec["id"]+".wav")
        if not wav.exists():
            cmd=["ffmpeg","-hide_banner","-loglevel","error","-nostdin",
                 "-i",rec["wav"],"-ac","1","-ar","22050","-c:a","pcm_s16le",str(wav)]
            result=subprocess.run(cmd,capture_output=True,text=True,timeout=60)
            if result.returncode:raise RuntimeError("FFmpeg: "+result.stderr)
        with wave.open(str(wav),"rb") as w:
            assert w.getframerate()==22050 and w.getnchannels()==1
        manifest.append(rec["id"]+".wav|"+rec["text"])
    (OUT/"metadata.csv").write_text("\n".join(manifest)+"\n",encoding="utf-8")
    cmd=[
        str(PY),"-X","utf8","-u",str(ROOT/"scripts/piper_train_native_win.py"),
        "fit","--seed_everything","7319",
        "--data.voice_name","celia_v2_smoke_private",
        "--data.csv_path",str(OUT/"metadata.csv"),
        "--data.audio_dir",str(OUT/"wav"),
        "--data.cache_dir",str(OUT/"cache"),
        "--data.config_path",str(OUT/"smoke-config.json"),
        "--data.espeak_voice","pt-br",
        "--data.batch_size","2",
        "--data.num_workers","0",
        "--data.num_test_examples","1",
        "--model.sample_rate","22050",
        "--model.warmstart_ckpt",str(CKPT),
        "--model.mos_metric","none",
        "--trainer.fast_dev_run","true",
        "--trainer.accumulate_grad_batches","1",
        "--trainer.accelerator","cpu",
        "--trainer.devices","1",
        "--trainer.precision","32-true",
        "--trainer.default_root_dir",str(OUT/"fit"),
        "--trainer.enable_progress_bar","false",
        "--trainer.log_every_n_steps","1",
    ]
    with (OUT/"run.log").open("wb") as log:
        env={**os.environ,"OMP_NUM_THREADS":"2","PYTHONUTF8":"1"}
        print("SMOKE_TRAIN_START 10 clips, 1 CPU batch",flush=True)
        ret=subprocess.call(cmd,cwd=str(ROOT),env=env,stdout=log,stderr=subprocess.STDOUT)
    print("SMOKE_TRAIN_RETURN",ret,flush=True)
    print("SMOKE_LOG",(OUT/"run.log"),flush=True)
    sys.exit(ret)

if __name__=="__main__":main()
