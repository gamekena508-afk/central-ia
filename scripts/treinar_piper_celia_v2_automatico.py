#!/usr/bin/env python3
"""Fila autônoma: após geração e QA Qwen3, fine-tune N0 Piper VITS no Windows.

Linhagem PRIVADA experimental. Não altera modelo de produção e nunca publica
voz/outputs comercialmente. A seleção automática não substitui aprovação humana.
"""
from __future__ import annotations

import argparse
import collections
import ctypes
import hashlib
import json
import os
import subprocess
import sys
import time
import wave
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/experimentos/datasets/celia/piper-expressivo-v1-v2/auto-qwen"
GEN = DATA / "generation.jsonl"
GEN_STATE = DATA / "state.json"
CALIB = DATA / "celiaspeaker-calibration.json"
AUDIT = ROOT / "data/experimentos/datasets/celia/piper-expressivo-v1-v2/auditoria-20261119/roteiros-existentes.jsonl"
REF = ROOT / "data/referencias-voz/oficiais-xtts-migradas/celia-oficial-v2.wav"
REF_HASH = "578ff1ec7a7f26c60be866053e8c01d1e023d7e29b44a2c0dfbd5284b6a6b6ba"
PIPER = ROOT / "data/experimentos/benchmarks/celia-piper-expressivo-v1/20261118/weights/epoch=3642-val_mel=0.3319.ckpt"
PYTHON = ROOT / "ambientes/celia-omni-win/Scripts/python.exe"
WORK = DATA / "n0-experimental"
STATUS = DATA / "auto-training-state.json"
MIN_ACCEPTED = 150
MIN_AUDIO_SECONDS = 9 * 60
DATASET_SOURCE = "Qwen3 TTS Base (Apache 2.0), Célia V2 reference, automatic QA"

def sha(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda:f.read(1<<20), b""):
            h.update(block)
    return h.hexdigest()

def load(path):
    if not path.exists(): return {}
    return json.loads(path.read_text(encoding="utf-8"))

def rows(path):
    if not path.exists(): return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]

def save(**fields):
    v=load(STATUS)
    v.update(fields)
    v["updated_utc"]=datetime.now(timezone.utc).isoformat()
    STATUS.parent.mkdir(parents=True, exist_ok=True)
    tmp=STATUS.with_suffix(".tmp")
    tmp.write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    os.replace(tmp, STATUS)

def keep_awake(enable=True):
    if sys.platform=="win32":
        flags=0x80000000 | (0x00000001 if enable else 0)
        ctypes.windll.kernel32.SetThreadExecutionState(flags)

def eligible():
    source={row["id"]:row for row in rows(AUDIT)}
    threshold=load(CALIB).get("threshold_calibrated")
    if threshold is None:
        raise RuntimeError("Speaker similarity não calibrada")
    latest={}
    for r in rows(GEN):
        latest[r["id"]]=r
    accepted=[]
    reasons=collections.Counter()
    for key, r in latest.items():
        if r.get("status")!="auto_approved":
            continue
        sid=r.get("source_script_id")
        if sid not in source or r.get("text")!=source[sid]["text_original"]:
            reasons["text_mismatch"]+=1
            continue
        if r.get("reference_sha256")!=REF_HASH or r.get("engine_license")!="Apache-2.0":
            reasons["identity_or_license_mismatch"]+=1
            continue
        if r.get("speaker_cosine",0)<threshold or r.get("wer",1)>0.15:
            reasons["speaker_or_diction_gate_failed"]+=1
            continue
        if r.get("clipped_fraction",1)>=0.002 or r.get("duration_s",0)<1 or r.get("duration_s",99)>18:
            reasons["invalid_acoustics"]+=1
            continue
        path=Path(r.get("wav",""))
        if not path.is_file() or not path.resolve().is_relative_to((DATA.parent/"candidates").resolve()):
            reasons["path_missing_or_outside"]+=1
            continue
        if sha(path)!=r.get("sha256"):
            reasons["audio_hash_mismatch"]+=1
            continue
        if r.get("text_sha256")!=source[sid]["text_sha256"]:
            reasons["text_hash_mismatch"]+=1
            continue
        accepted.append(r)
    unique={}
    for r in accepted:
        unique.setdefault(r["text_sha256"],r)
    selected=list(unique.values())
    selected.sort(key=lambda r:hashlib.sha256(("split-n0-20261119-"+r["text_sha256"]).encode()).hexdigest())
    return selected,dict(reasons)

def preflight():
    if sha(REF)!=REF_HASH or not PIPER.is_file() or PIPER.stat().st_size<800000000:
        raise RuntimeError("Referência V2 ou checkpoint Hi-Fi 92 alterado")
    if not PYTHON.is_file():
        raise RuntimeError("Python CUDA nativo não encontrado")
    accepted, rejected = eligible()
    seconds=sum(float(x["duration_s"]) for x in accepted)
    return {"accepted_clips":len(accepted),"accepted_seconds":round(seconds,1),
            "minimum_clips":MIN_ACCEPTED,"minimum_seconds":MIN_AUDIO_SECONDS,
            "ready":len(accepted)>=MIN_ACCEPTED and seconds>=MIN_AUDIO_SECONDS,
            "rejection_reasons":rejected, "experiment_only":True}

def stage_dataset():
    data=preflight()
    if not data["ready"]:
        raise RuntimeError("Não atingiu gatilho N0: "+json.dumps(data,ensure_ascii=False))
    if (WORK/"dataset-ready.json").is_file():
        return load(WORK/"dataset-ready.json")
    samples,_=eligible()
    WORK.mkdir(parents=True, exist_ok=True)
    wavdir=WORK/"wav"
    wavdir.mkdir(exist_ok=True)
    # Split deterministico por roteiro, sem variacoes por seed.
    n=len(samples)
    test_ids={x["id"] for x in samples[:max(1,int(n*0.1))]}
    manifest=[]
    lines=[]
    for i,r in enumerate(samples):
        sid=r["id"]
        out=wavdir/(sid+".wav")
        if not out.is_file():
            proc=subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-nostdin",
                 "-i",r["wav"],"-ac","1","-ar","22050","-c:a","pcm_s16le",str(out.with_suffix(".part.wav")),
                 "-y"],
                 capture_output=True,text=True,timeout=90)
            if proc.returncode:
                raise RuntimeError("FFmpeg "+sid+": "+proc.stderr[-250:])
            os.replace(out.with_suffix(".part.wav"), out)
        with wave.open(str(out),"rb") as w:
            if w.getnchannels()!=1 or w.getframerate()!=22050 or w.getnframes()<22050:
                raise RuntimeError("Conversão WAV inválida "+sid)
        split="test" if sid in test_ids else "train_val"
        if split=="train_val":
            if "|" in r["text"] or "\n" in r["text"]:
                raise RuntimeError("Transcrição inválida "+sid)
            lines.append(sid+".wav|"+r["text"])
        manifest.append({"id":sid,"split":split,"text":r["text"],
                         "wav_sha256":sha(out),"source_sha256":r["sha256"],
                         "source_script_id":r["source_script_id"],
                         "speaker_cosine":r["speaker_cosine"],"wer":r["wer"],
                         "source_license":r["engine_license"],"reference_hash":REF_HASH})
        if i%40==0: print("EXPORT",i,"/",n,flush=True)
    (WORK/"metadata.csv").write_text("\n".join(lines)+"\n",encoding="utf-8")
    (WORK/"manifest.jsonl").write_text("\n".join(json.dumps(r,ensure_ascii=False) for r in manifest)+"\n",encoding="utf-8")
    data.update({"train_val_clips":len(lines),"holdout_clips":len(test_ids),
                 "source":DATASET_SOURCE,
                 "commercial_publication_allowed":False,
                 "human_review_pending":True})
    (WORK/"dataset-ready.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("DATASET_READY",json.dumps(data,ensure_ascii=False),flush=True)
    return data

def run_train():
    stage_dataset()
    experiment=WORK/"training"
    experiment.mkdir(exist_ok=True)
    command=[
       str(PYTHON),"-X","utf8","-u",str(ROOT/"scripts/piper_train_native_win.py"),
       "fit","--seed_everything","7319",
       "--data.voice_name","celia_v2_n0_qwen_private",
       "--data.csv_path",str(WORK/"metadata.csv"),
       "--data.audio_dir",str(WORK/"wav"),
       "--data.cache_dir",str(WORK/"cache"),
       "--data.config_path",str(WORK/"celia-v2-n0.json"),
       "--data.espeak_voice","pt-br",
       "--data.batch_size","2",
       "--data.num_workers","0",
       "--data.num_test_examples","3",
       "--model.sample_rate","22050",
       "--model.warmstart_ckpt",str(PIPER),
       "--model.mos_metric","none",
       "--trainer.max_epochs","12",
       "--trainer.accelerator","gpu",
       "--trainer.devices","1",
       "--trainer.precision","16-mixed",
       "--trainer.accumulate_grad_batches","1",
       "--trainer.default_root_dir",str(experiment),
       "--trainer.enable_progress_bar","false",
       "--trainer.log_every_n_steps","10",
    ]
    save(status="training_launch",command=command)
    env=os.environ.copy()
    env.update(PYTHONUTF8="1",PYTHONUNBUFFERED="1",OMP_NUM_THREADS="4")
    logfile=experiment/"train.log"
    with logfile.open("ab") as log:
        log.write(("START "+datetime.now(timezone.utc).isoformat()+"\n").encode("utf-8"))
        with subprocess.Popen(command,cwd=str(ROOT),env=env,stdout=log,stderr=subprocess.STDOUT) as proc:
            save(status="training_active",pid=proc.pid,training_log=str(logfile))
            while proc.poll() is None:
                ckpts=list(experiment.rglob("*.ckpt"))
                save(status="training_active",pid=proc.pid,
                     checkpoint_count=len(ckpts),
                     checkpoints=[str(p) for p in sorted(ckpts,key=lambda p:p.stat().st_mtime)[-5:]])
                time.sleep(30)
            code=proc.returncode
    save(status="training_completed" if code==0 else "training_failed",
         training_return_code=code,
         checkpoints=[str(p) for p in experiment.rglob("*.ckpt")])
    print("TRAIN_EXIT",code,flush=True)
    return code

def ensure_generation_finished():
    # O serviço gerador lançado separadamente libera a GPU ao terminar.
    finish_states={"generation_complete","corpus_exhausted","generation_finished"}
    wait_started=time.monotonic()
    while True:
        state=load(GEN_STATE)
        ready=preflight()
        save(status="waiting_for_dataset",dataset_progress=ready,
             generator_status=state.get("status","unknown"))
        if state.get("status") in finish_states:
            if ready["ready"]:
                print("GENERATOR_DONE DATASET_OK",ready,flush=True)
                return
            if state.get("queue_total",0)<800:
                # Ampliar somente com roteiros já existentes; nenhuma frase nova.
                print("EXTENDING_EXISTING_SCRIPTS",ready,flush=True)
                cmd=[str(PYTHON),"-X","utf8","-u",str(ROOT/"scripts/gerar_dataset_celia_v2_qwen.py"),
                     "--limit","850","--target-approved","350"]
                logpath=DATA/"extended-generation.log"
                with logpath.open("ab") as log:
                    code=subprocess.call(cmd,cwd=str(ROOT),stdout=log,stderr=subprocess.STDOUT)
                if code!=0:
                    raise RuntimeError("Ampliação do dataset falhou, log: "+str(logpath))
                continue
            raise RuntimeError("Dataset acabou sem volume mínimo N0: "+json.dumps(ready))
        if state.get("status","").startswith(("blocked","failed")):
            raise RuntimeError("Gerador bloqueou: "+json.dumps(state,ensure_ascii=False)[-800:])
        # Não esperar eternamente se geração não está progredindo.
        if time.monotonic()-wait_started>12*3600:
            raise TimeoutError("Nenhum corpus aprovado após 12h; requer auditoria")
        time.sleep(30)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--dry-run",action="store_true")
    args=parser.parse_args()
    keep_awake(True)
    try:
        print("N0_ORCHESTRATOR_INIT",datetime.now(timezone.utc).isoformat(),flush=True)
        print("PRECHECK",json.dumps(preflight(),ensure_ascii=False),flush=True)
        if args.dry_run: return 0
        ensure_generation_finished()
        return run_train()
    except Exception as exc:
        save(status="orchestrator_blocked",error=type(exc).__name__+": "+str(exc)[:1300])
        print("ORCHESTRATOR_BLOCKED",str(exc),flush=True)
        return 2
    finally:
        keep_awake(False)

if __name__=="__main__":
    sys.exit(main())
