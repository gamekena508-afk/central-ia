#!/usr/bin/env python3
"""Gera corpus Célia V2 com OmniVoice oficial e roteiros HISTÓRICOS.

Experimento local sem modificação do motor em produção. WAVs/JSONL preservados
por id, resultados de ASR e Resemblyzer não substituem escuta humana.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import traceback
import unicodedata
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

ROOT = Path(__file__).resolve().parents[1]
# Apenas Resemblyzer vem do addon. NÃO antecipar transformers do Qwen ao OmniVoice.
sys.path.append(str(ROOT / "ambientes/qwen3-tts-addon"))
from resemblyzer import VoiceEncoder, preprocess_wav
from celia_omni_gpu_slot import SlotBusy, gpu_slot

DATA = ROOT / "data/experimentos/datasets/celia/piper-expressivo-v1-v2"
AUDIT = DATA / "auditoria-20261119/roteiros-existentes.jsonl"
OUT = DATA / "auto-omni"
WAV_DIR = OUT / "wav"
MODEL = ROOT / "motores/omnivoicev2/models"
REF = ROOT / "data/referencias-voz/oficiais-xtts-migradas/celia-oficial-v2.wav"
REF_HASH = "578ff1ec7a7f26c60be866053e8c01d1e023d7e29b44a2c0dfbd5284b6a6b6ba"
REF_TEXT = ("Eu percebi uma coisa curiosa enquanto estava observando aquilo. "
            "Todo mundo parecia preocupado com o mesmo problema, mas ninguém estava prestando "
            "atenção no que causou tudo isso. Às vezes a resposta está justamente no começo.")
CALIBRATION = DATA / "auto-qwen/celiaspeaker-calibration.json"
ASR = "http://127.0.0.1:8011/v1/audio/transcriptions"
REGEX = re.compile(r"[^a-zà-ÿ0-9]+", re.IGNORECASE)

def utc():
    return datetime.now(timezone.utc).isoformat()

def hash_file(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def load_rows(path):
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

def write_record(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(row, ensure_ascii=False) + "\n")
        out.flush()
        os.fsync(out.fileno())

def save_state(**fields):
    path = OUT / "state.json"
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    previous.update(fields, last_update_utc=utc())
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(previous, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    os.replace(tmp, path)

def tokens(s):
    return REGEX.sub(" ", unicodedata.normalize("NFKC", s).casefold()).split()

def distance(a, b):
    prev = list(range(len(b)+1))
    for i, x in enumerate(a, 1):
        nxt = [i]
        for j, y in enumerate(b, 1):
            nxt.append(min(nxt[-1]+1, prev[j]+1, prev[j-1]+int(x!=y)))
        prev = nxt
    return prev[-1]

def transcribe(path):
    boundary = "omni"+uuid.uuid4().hex
    payload = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\ntagarela-q2-int8\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"language\"\r\n\r\npt\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{path.name}\"\r\n"
        "Content-Type: audio/wav\r\n\r\n"
    ).encode("utf-8") + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(ASR, data=payload, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=150) as resp:
        result = json.load(resp)
    text = result.get("text", "")
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError("Tagarela nao devolveu transcricao")
    return text.strip()

def script_queue(limit):
    scripts = load_rows(AUDIT)
    benchmark = {tuple(tokens(re.sub(r"\[[^\]]+\]", "", row["text"])))
                 for row in load_rows(AUDIT.with_name("benchmark-v2-qc.jsonl"))}
    seen, result = set(), []
    for row in scripts:
        text = str(row.get("text_original") or "").strip()
        tid = row.get("id")
        ntext = " ".join(tokens(text))
        if not tid or not ntext or ntext in seen or tuple(ntext.split()) in benchmark or row.get("provisional_flags"):
            continue
        if not 28 <= len(text) <= 175 or len(tokens(text)) < 5 or "|" in text or "\n" in text:
            continue
        seen.add(ntext)
        result.append(row)
    result.sort(key=lambda row: hashlib.sha256(
        ("celia-v2-20261119:"+row["text_sha256"]).encode()).hexdigest())
    return result[:limit]

def check():
    if not REF.is_file() or hash_file(REF) != REF_HASH:
        raise RuntimeError("A referencia Célia V2 nao corresponde ao hash fixo")
    for name in ("model.safetensors", "audio_tokenizer/model.safetensors", "config.json"):
        if not (MODEL/name).is_file():
            raise RuntimeError("Peso OmniVoice ausente: "+name)
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA RTX 3060 indisponivel")
    calibration = json.loads(CALIBRATION.read_text(encoding="utf-8"))
    threshold = calibration.get("threshold_calibrated")
    if not isinstance(threshold, (float,int)) or not 0.6 < threshold < 0.95:
        raise RuntimeError("Sem calibração suficiente do avaliador de locutor")
    # Tagarela precisa estar no ar ANTES de carregar o modelo na GPU.
    with urllib.request.urlopen("http://127.0.0.1:8011/health", timeout=8) as response:
        if response.status != 200:
            raise RuntimeError("Tagarela nao pronto")
    return threshold

def run(args):
    from omnivoice import OmniVoice

    torch.set_num_threads(4)
    threshold = check()
    selected = script_queue(args.limit)
    if not selected:
        raise RuntimeError("Acervo de roteiros historicos nao localizado")
    previous = load_rows(OUT / "generation.jsonl")
    latest = {r["id"]: r for r in previous}
    good = {r["id"] for r in latest.values() if r.get("status") == "qa_pass" and
            Path(r.get("wav") or "-").is_file() and hash_file(Path(r["wav"])) == r.get("wav_sha256")}
    todo = [r for r in selected if "omni_"+r["id"] not in good and
            latest.get("omni_"+r["id"],{}).get("status") != "qa_review"]
    if args.pilot:
        todo = todo[:1]
    WAV_DIR.mkdir(parents=True, exist_ok=True)
    generation_id = uuid.uuid4().hex
    yield_request = OUT / "yield-to-piper"
    yielded = False
    save_state(status="loading_omnivoice", teacher="k2-fsa/OmniVoice", reference_hash=REF_HASH,
               generation_id=generation_id,
               intent="private_noncommercial_experiment", scripts_total=len(selected),
               qa_pass_count=len(good), previous_attempts=len(previous), target=args.target)
    wait = 0
    while torch.cuda.mem_get_info()[0] < 3_600_000_000 and wait < 900:
        print("GPU_WAIT",torch.cuda.mem_get_info()[0],flush=True)
        time.sleep(20);wait+=20
    if torch.cuda.mem_get_info()[0] < 3_600_000_000:
        raise RuntimeError("VRAM insuficiente sem encerrar processos de terceiros")

    print("OMNI_LOADING",len(todo), "GPU",torch.cuda.get_device_name(0), flush=True)
    model = OmniVoice.from_pretrained(str(MODEL), device_map="cuda:0",dtype=torch.float16)
    prompt = model.create_voice_clone_prompt(ref_audio=str(REF),ref_text=REF_TEXT)
    print("OMNI_READY",flush=True)
    encoder = VoiceEncoder(device="cpu")
    v2 = encoder.embed_utterance(preprocess_wav(REF))
    save_state(status="generating")
    faults = 0
    attempted = 0
    for idx,row in enumerate(todo):
        if yield_request.exists() and yield_request.read_text(encoding="utf-8") == generation_id:
            yielded = True
            break
        if len(good) >= args.target:
            break
        sid = "omni_"+row["id"]
        wav = WAV_DIR/(sid+".wav")
        if wav.exists():
            wav = WAV_DIR / f"{sid}-{uuid.uuid4().hex[:12]}.wav"
        raw = row["text_original"].strip()
        record = {"id":sid,"source_script_id":row["id"],"text":raw,
                  "text_sha256":row["text_sha256"],"engine":"OmniVoice official-v1",
                  "engine_profile":"k2-fsa/OmniVoice",
                  "reference_hash":REF_HASH,"voice_profile":"CELIA_VOICE_OFICIAL_V2",
                  "speaker_cosine":None,"wer":None,
                  "prosody_hint":row.get("prosody_hint"),"emotion_audible":"NOT_VERIFIED",
                  "created_utc":utc(),"license_use":"PRIVATE_NONCOMMERCIAL_EXPERIMENT",
                  "status":"generating"}
        start = time.perf_counter()
        try:
            torch.manual_seed(7319+idx)
            with torch.inference_mode():
                audio = model.generate(text=raw, language="pt", voice_clone_prompt=prompt,
                                       speed=0.88, normalize_text=True, num_step=32,
                                       guidance_scale=2.0,postprocess_output=True,
                                       position_temperature=5.0,class_temperature=0.0)
            pcm = np.asarray(audio[0],dtype=np.float32).reshape(-1)
            sr = 24000
            if pcm.size < sr or not np.isfinite(pcm).all() or np.max(np.abs(pcm)) < 0.001:
                raise ValueError("WAV curto/vazio")
            temporary = wav.with_suffix(".part.wav")
            sf.write(str(temporary),pcm,sr,subtype="PCM_16")
            os.replace(temporary, wav)
            duration = len(pcm)/sr
            clipping = float(np.mean(np.abs(pcm)>=0.998))
            record.update(wav=str(wav),wav_sha256=hash_file(wav),
                          duration_s=round(duration,3),sample_rate=sr,
                          clipped_fraction=round(clipping,6))
            heard = transcribe(wav)
            wer = distance(tokens(raw),tokens(heard))/max(1,len(tokens(raw)))
            vec = encoder.embed_utterance(preprocess_wav(wav))
            cosine = float(np.dot(v2,vec))
            valid = cosine>=threshold and wer<=0.15 and duration<=20.0 and clipping<0.002
            expected_chars, heard_chars = "".join(tokens(raw)), "".join(tokens(heard))
            cer = distance(expected_chars, heard_chars) / max(1, len(expected_chars))
            record.update(asr=heard, wer=round(wer,5), cer=round(cer,5), speaker_cosine=round(cosine,5),
                          speaker_threshold=threshold,
                          status="qa_pass" if valid else "qa_review",
                          human_review="PENDING")
            if valid:
                good.add(sid)
            faults=0
        except Exception as err:
            record.update(status="error",error=str(err)[:900],
                          traceback=traceback.format_exc()[-3500:])
            faults+=1
        record["elapsed_s"] = round(time.perf_counter()-start,2)
        write_record(OUT/"generation.jsonl",record)
        attempted+=1
        save_state(status="generating" if faults<3 else "blocked_errors",
                   qa_pass_count=len(good),last_id=sid,last_result=record["status"],
                   last_error=record.get("error"),attempted_in_process=attempted)
        print("SAMPLE",json.dumps({k:record.get(k) for k in
                    ["id","status","wer","speaker_cosine","duration_s","elapsed_s","error"]},
                    ensure_ascii=False),flush=True)
        if faults>=3:
            raise RuntimeError("Tres erros seguidos, parar para preservar GPU e dados")
        time.sleep(0.5)
    latest=load_rows(OUT/"generation.jsonl")
    final={r["id"]:r for r in latest}
    passed=[r for r in final.values() if r.get("status")=="qa_pass" and Path(r.get("wav") or "-").is_file()]
    status = "generation_paused_for_training" if yielded else "generation_complete"
    save_state(status="pilot_done" if args.pilot else status,
               qa_pass_count=len(passed),attempted_total=len(latest),
               passed_seconds=round(sum(r.get("duration_s",0) for r in passed),2),
               scripts_total=len(selected))
    print("OMNI_DONE",len(latest),"QA_PASS",len(passed),flush=True)
    return 0

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--limit",type=int,default=450)
    parser.add_argument("--target",type=int,default=300)
    parser.add_argument("--pilot",action="store_true")
    args=parser.parse_args()
    try:
        with gpu_slot(OUT):
            sys.exit(run(args))
    except SlotBusy as exc:
        print(str(exc), flush=True)
        sys.exit(2)
    except Exception as exc:
        save_state(status="blocked",error=str(exc)[:900])
        print("OMNI_BLOCKED",str(exc),flush=True)
        raise
