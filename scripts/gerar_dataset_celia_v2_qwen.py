#!/usr/bin/env python3
"""Geração autocurável Qwen3-TTS da Célia V2 (PT-BR) para PILOTO PRIVADO.

Somente roteiros historicos; faz ASR/speaker QA e enfileira registros
sem fingir aprovação humana ou direitos comerciais.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
import random
import re
import sys
import time
import traceback
import unicodedata
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ambientes/qwen3-tts-addon"))
import numpy as np
import soundfile as sf
import torch
from resemblyzer import VoiceEncoder, preprocess_wav
from qwen_tts import Qwen3TTSModel

DATA = ROOT / "data/experimentos/datasets/celia/piper-expressivo-v1-v2"
SOURCE = DATA / "auditoria-20261119/roteiros-existentes.jsonl"
OUT = DATA / "auto-qwen"
MASTER = DATA / "candidates/qwen3_0p6/raw"
MANIFEST = DATA / "candidates/manifest.jsonl"
REF = ROOT / "data/referencias-voz/oficiais-xtts-migradas/celia-oficial-v2.wav"
REF_HASH = "578ff1ec7a7f26c60be866053e8c01d1e023d7e29b44a2c0dfbd5284b6a6b6ba"
REF_TEXT = ("Eu percebi uma coisa curiosa enquanto estava observando aquilo. "
            "Todo mundo parecia preocupado com o mesmo problema, mas ninguém estava prestando "
            "atenção no que causou tudo isso. Às vezes a resposta está justamente no começo.")
MODEL = ROOT / "motores/qwen3-tts-0p6b-base"
CALIBRATION = OUT / "celiaspeaker-calibration.json"
ASR_URL = "http://127.0.0.1:8011/v1/audio/transcriptions"
NORM = re.compile(r"[^a-zà-ÿ0-9]+", re.IGNORECASE)

def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1<<20), b""):
            h.update(chunk)
    return h.hexdigest()

def jsonl(path):
    if not path.is_file(): return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

def append(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a",encoding="utf-8",newline="\n") as out:
        out.write(json.dumps(obj,ensure_ascii=False)+"\n")
        out.flush()
        os.fsync(out.fileno())

def save_state(**kwargs):
    p = OUT / "state.json"
    previous = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    previous.update(kwargs)
    previous["updated_utc"] = datetime.now(timezone.utc).isoformat()
    p.parent.mkdir(parents=True,exist_ok=True)
    temp = p.with_suffix(".tmp")
    temp.write_text(json.dumps(previous,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    os.replace(temp,p)

def tokens(s):
    s = unicodedata.normalize("NFKC",s).casefold()
    return NORM.sub(" ",s).split()

def edit_distance(a,b):
    row = list(range(len(b)+1))
    for i,x in enumerate(a):
        new=[i+1]
        for j,y in enumerate(b):
            new.append(min(new[-1]+1,row[j+1]+1,row[j]+int(x!=y)))
        row=new
    return row[-1]

def asr(path):
    boundary="celia"+uuid.uuid4().hex
    a=(f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\ntagarela-q2-int8\r\n"
       f"--{boundary}\r\nContent-Disposition: form-data; name=\"language\"\r\n\r\npt\r\n"
       f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{path.name}\"\r\n"
       "Content-Type: audio/wav\r\n\r\n").encode("utf-8")
    b=f"\r\n--{boundary}--\r\n".encode("utf-8")
    request=urllib.request.Request(ASR_URL,data=a+path.read_bytes()+b,method="POST",
           headers={"Content-Type":f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(request,timeout=150) as response:
        result=json.load(response)
    text=result.get("text")
    if not isinstance(text,str) or not text.strip():
        raise RuntimeError("ASR sem texto")
    return text.strip()

def select_scripts(max_items):
    scripts=jsonl(SOURCE)
    known=set()
    chosen=[]
    for row in scripts:
        text=row.get("text_original","").strip()
        norm=" ".join(tokens(text))
        if not norm or norm in known or row.get("provisional_flags"):
            continue
        if not (28<=len(text)<=175) or "|" in text or "\n" in text:
            continue
        if text.startswith(("...", "…", '" ou')):
            continue
        if len(tokens(text))<5:
            continue
        known.add(norm)
        chosen.append(row)
    chosen.sort(key=lambda item: hashlib.sha256(("celia-v2-20261119:"+item["text_sha256"]).encode()).hexdigest())
    return chosen[:max_items]

def get_free_gpu_bytes():
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA RTX 3060 nao disponivel")
    return torch.cuda.mem_get_info()[0]

def prepare():
    if not REF.is_file() or sha(REF)!=REF_HASH:
        raise RuntimeError("Arquivo de referencia V2 mudou")
    needed=[MODEL/"config.json",MODEL/"model.safetensors",MODEL/"speech_tokenizer/model.safetensors"]
    if not all(p.is_file() and p.stat().st_size>1000 for p in needed):
        raise RuntimeError("Download do Qwen3-TTS incompleto")
    if not CALIBRATION.is_file():
        raise RuntimeError("Speaker calibration precisa rodar antes do Qwen")
    cal=json.loads(CALIBRATION.read_text(encoding="utf-8"))
    if not cal.get("usable_auto_speaker_gate"):
        print("SPEAKER_GATE_NOT_CALIBRATED: WAVs serao gerados, mas nunca aprovados automaticamente",flush=True)
    return cal

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--limit",type=int,default=450,help="tamanho maximo da fila de roteiros existentes")
    ap.add_argument("--target-approved",type=int,default=300)
    ap.add_argument("--pilot",action="store_true",help="gera no maximo 1 clipe, teste de pipeline")
    args=ap.parse_args()
    torch.set_num_threads(4)
    cal=prepare()
    chosen=select_scripts(args.limit)
    if not chosen: raise RuntimeError("Nenhum roteiro valido")
    OUT.mkdir(parents=True,exist_ok=True)
    MASTER.mkdir(parents=True,exist_ok=True)
    history=jsonl(OUT/"generation.jsonl")
    done={r["id"] for r in history if r.get("status")!="error"}
    accepted={r["id"] for r in history if r.get("status")=="auto_approved"}
    queue=[r for r in chosen if "qwen_"+r["id"] not in done]
    if args.pilot: queue=queue[:1]
    save_state(status="loading",teacher="Qwen/Qwen3-TTS-12Hz-0.6B-Base",
               license="Apache-2.0",reference_sha256=REF_HASH,
               queue_total=len(chosen),completed=len(done),auto_approved=len(accepted),
               private_experiment=True, commercial_use="REVIEW_REFERENCE_RIGHTS")
    waited=0
    while get_free_gpu_bytes() < 3_400_000_000 and waited<900:
        print("GPU_BUSY_WAIT free",get_free_gpu_bytes(),flush=True)
        time.sleep(20);waited+=20
    if get_free_gpu_bytes() < 3_400_000_000: raise RuntimeError("VRAM insuficiente; nao matar outros processos")
    print("LOADING_QWEN",len(queue),"reference",REF_HASH,flush=True)
    model=Qwen3TTSModel.from_pretrained(str(MODEL),device_map="cuda:0",
                                      dtype=torch.bfloat16,attn_implementation="sdpa")
    prompt=model.create_voice_clone_prompt(ref_audio=str(REF),ref_text=REF_TEXT,x_vector_only_mode=False)
    print("MODEL_READY GPU",torch.cuda.get_device_name(0),flush=True)
    speaker=VoiceEncoder(device="cpu")
    target=speaker.embed_utterance(preprocess_wav(REF))
    threshold=cal.get("threshold_calibrated")
    consecutive_errors=0
    save_state(status="generating")
    for idx,row in enumerate(queue):
        if len(accepted)>=args.target_approved:
            break
        sid="qwen_"+row["id"]
        text=row["text_original"].strip()
        wav=MASTER/(sid+".wav")
        rec={"id":sid,"text":text,"text_sha256":row["text_sha256"],
             "source_script_id":row["id"],"reference_sha256":REF_HASH,
             "engine":"Qwen3-TTS-12Hz-0.6B-Base","engine_license":"Apache-2.0",
             "voice_id":"celia_v2","origin_kind":"qwen_voice_clone",
             "split_group":row["text_sha256"],"created_utc":datetime.now(timezone.utc).isoformat(),
             "emotion_intended":row.get("prosody_hint"),"emotion_audible":"NOT_VERIFIED",
             "source_rights":"PENDING_REFERENCE_RIGHTS", "status":"generating"}
        start=time.perf_counter()
        try:
            seed=7319+idx
            torch.manual_seed(seed)
            with torch.inference_mode():
                audio,sr=model.generate_voice_clone(text=text,language="Portuguese",voice_clone_prompt=prompt)
            arr=np.asarray(audio[0],dtype=np.float32).reshape(-1)
            if len(arr)<int(sr*0.7):
                raise ValueError("Audio vazio/curto")
            sf.write(wav,arr,sr,subtype="PCM_16")
            duration=len(arr)/sr
            peak=float(np.max(np.abs(arr)))
            clipping=float(np.mean(np.abs(arr)>=0.998))
            rec.update(wav=str(wav),sha256=sha(wav),sample_rate=int(sr),
                       duration_s=round(duration,2),peak=round(peak,4),
                       clipped_fraction=round(clipping,5),seed=seed)
            asr_text=asr(wav)
            wer=edit_distance(tokens(text),tokens(asr_text))/max(1,len(tokens(text)))
            emb=speaker.embed_utterance(preprocess_wav(wav))
            cosine=float(np.dot(target,emb))
            rec.update(asr=asr_text,wer=round(wer,4),speaker_cosine=round(cosine,4),
                       calibration_threshold=threshold)
            # Regras conservadoras de QA automático; não equivalem a aprovação humana.
            good=(threshold is not None and cosine>=threshold and wer<=0.15 and
                  1.0<=duration<=18.0 and clipping<0.002)
            rec["status"]="auto_approved" if good else "needs_review"
            rec["training_candidate_private"]=bool(good)
            if good: accepted.add(sid)
            manifest={"id":sid,"wav":str(wav),"sha256":rec["sha256"],
                      "text":text,"transcript":text,"voice_id":"celia_v2",
                      "reference_sha256":REF_HASH,"source_rights":"pending",
                      "text_sha256":row["text_sha256"],"split_group":row["text_sha256"],
                      "origin_kind":"qwen_voice_clone","generated_by":"Qwen3-TTS-0.6B-Base",
                      "licence":"Apache-2.0","automated_qa":rec["status"],"wer":rec["wer"],
                      "speaker_cosine":rec["speaker_cosine"],"emotion":rec["emotion_intended"]}
            append(MANIFEST,manifest)
            consecutive_errors=0
        except Exception as exc:
            rec.update(status="error",error_type=type(exc).__name__,error=str(exc)[:900],traceback=traceback.format_exc()[-5000:])
            consecutive_errors+=1
        rec["elapsed_s"]=round(time.perf_counter()-start,2)
        append(OUT/"generation.jsonl",rec)
        save_state(status="generating" if consecutive_errors<3 else "blocked_generation_error",
                   completed=len(done)+idx+1,auto_approved=len(accepted),last_sample=sid,
                   last_status=rec["status"],last_error=rec.get("error"))
        print("SAMPLE",json.dumps({k:rec.get(k) for k in
                     ["id","status","wer","speaker_cosine","duration_s","elapsed_s","error"]},
                    ensure_ascii=False),flush=True)
        if consecutive_errors>=3:
            raise RuntimeError("Tres falhas seguidas: abortar para evitar repeticao")
        time.sleep(1)
    total=jsonl(OUT/"generation.jsonl")
    approved=[r for r in total if r["status"]=="auto_approved" and Path(r["wav"]).exists()]
    save_state(status="pilot_done" if args.pilot else "generation_complete",
               completed=len(total),auto_approved=len(approved),
               approved_seconds=round(sum(r["duration_s"] for r in approved),2),
               total_queue=len(chosen))
    print("GENERATION_DONE",len(total),"AUTO_APPROVED",len(approved),flush=True)

if __name__=="__main__":
    main()
