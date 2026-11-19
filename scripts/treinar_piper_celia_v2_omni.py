#!/usr/bin/env python3
"""Coordenador exclusivo: OmniVoice oficial V2 -> dataset isolado -> Piper N0.

Não importa o dataset Qwen, não altera voz de produção, não publica modelo.
Etapa E de emoções requer curadoria separada; este processo treina N0 PT-BR.
"""
from __future__ import annotations
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import treinar_piper_celia_v2_automatico as pipeline

DATA = ROOT/"data/experimentos/datasets/celia/piper-expressivo-v1-v2/auto-omni"
REF_HASH = pipeline.REF_HASH
AUDIT = ROOT/"data/experimentos/datasets/celia/piper-expressivo-v1-v2/auditoria-20261119/roteiros-existentes.jsonl"

# Isola os caminhos do treinador existente sem copiar seus componentes CUDA.
pipeline.DATA = DATA
pipeline.GEN = DATA/"generation.jsonl"
pipeline.GEN_STATE = DATA/"state.json"
pipeline.WORK = DATA/"n0-experimental"
pipeline.STATUS = DATA/"auto-training-state.json"
pipeline.CALIB = ROOT/"data/experimentos/datasets/celia/piper-expressivo-v1-v2/auto-qwen/celiaspeaker-calibration.json"

def eligible_omni():
    scripts = {s["id"]:s for s in pipeline.rows(AUDIT)}
    calibration = pipeline.load(pipeline.CALIB)
    threshold = calibration.get("threshold_calibrated")
    if not isinstance(threshold,(float,int)):
        raise RuntimeError("Comparador de locutor não calibrado")
    latest = {}
    for rec in pipeline.rows(pipeline.GEN):
        latest[rec.get("id")] = rec
    allowed = []
    invalid = {}
    for rec in latest.values():
        if rec.get("status")!="qa_pass":
            continue
        sid = rec.get("source_script_id")
        if sid not in scripts or rec.get("text")!=scripts[sid]["text_original"]:
            invalid["original_script_mismatch"] = invalid.get("original_script_mismatch",0)+1
            continue
        if rec.get("text_sha256")!=scripts[sid]["text_sha256"]:
            invalid["text_hash_mismatch"] = invalid.get("text_hash_mismatch",0)+1
            continue
        if rec.get("reference_hash")!=REF_HASH or rec.get("voice_profile")!="CELIA_VOICE_OFICIAL_V2":
            invalid["wrong_voice"] = invalid.get("wrong_voice",0)+1
            continue
        if rec.get("engine_profile")!="k2-fsa/OmniVoice" or rec.get("license_use")!="PRIVATE_NONCOMMERCIAL_EXPERIMENT":
            invalid["wrong_engine_or_intent"] = invalid.get("wrong_engine_or_intent",0)+1
            continue
        if rec.get("speaker_cosine",0)<threshold or rec.get("wer",1)>0.15:
            invalid["speaker_or_wer"] = invalid.get("speaker_or_wer",0)+1
            continue
        if not 1.0<=rec.get("duration_s",0)<=20 or rec.get("clipped_fraction",1)>=0.002:
            invalid["acoustic_flags"] = invalid.get("acoustic_flags",0)+1
            continue
        path = Path(rec.get("wav") or "-")
        if not path.is_file() or not path.resolve().is_relative_to((DATA/"wav").resolve()):
            invalid["wav_missing_or_wrong_directory"]= invalid.get("wav_missing_or_wrong_directory",0)+1
            continue
        if pipeline.sha(path)!=rec.get("wav_sha256"):
            invalid["wav_sha_mismatch"] = invalid.get("wav_sha_mismatch",0)+1
            continue
        allowed.append({**rec, "sha256":rec["wav_sha256"],
                        "reference_sha256":REF_HASH,
                        "engine_license":"CC-BY-NC-4.0/private-experiment",
                        "split_group":rec["text_sha256"]})
    unique = {}
    for item in allowed:
        unique.setdefault(item["text_sha256"],item)
    selected = sorted(unique.values(),key=lambda v:hashlib.sha256(
        ("split-n0-20261119-"+v["text_sha256"]).encode()).hexdigest())
    return selected,invalid

def extend_if_needed():
    cmd = [str(pipeline.PYTHON),"-X","utf8","-u",
           str(ROOT/"scripts/gerar_dataset_celia_v2_omni.py"),
           "--limit","850","--target","300"]
    log = DATA/"extra-generation.log"
    pipeline.save(status="extending_with_existing_scripts",log=str(log))
    with log.open("ab") as stream:
        code = subprocess.call(cmd,cwd=str(ROOT),stdout=stream,stderr=subprocess.STDOUT)
    if code != 0:
        raise RuntimeError("Geração adicional OmniVoice falhou; ver "+str(log))

def wait_for_omni():
    expanded = False
    while True:
        state = pipeline.load(pipeline.GEN_STATE)
        gate = pipeline.preflight()
        pipeline.save(status="waiting_for_omni_data",
                      dataset_progress=gate, generator_state=state.get("status"))
        status = state.get("status")
        if status == "generation_complete":
            if gate["ready"]:
                print("OMNI_DATA_READY",json.dumps(gate,ensure_ascii=False),flush=True)
                return
            if not expanded:
                expanded = True
                print("OMNI_EXTEND",json.dumps(gate,ensure_ascii=False),flush=True)
                extend_if_needed()
                continue
            raise RuntimeError("Corpus OmniVoice esgotado antes do mínimo: "+str(gate))
        if status in ("blocked","blocked_errors"):
            raise RuntimeError("Gerador OmniVoice falhou: "+str(state.get("error") or state.get("last_error")))
        if status is None:
            raise RuntimeError("Gerador OmniVoice não iniciou; iniciar --limit 450 --target 300")
        if status == "pilot_done":
            raise RuntimeError("Gerador ainda em piloto: iniciar lote completo antes do treino")
        stamp = state.get("last_update_utc")
        if stamp:
            try:
                age=(dt.datetime.now(dt.timezone.utc)-
                     dt.datetime.fromisoformat(stamp)).total_seconds()
                if age>1200:
                    raise TimeoutError("Gerador sem progresso há mais de 20 minutos; não fingir treino ativo")
            except ValueError:
                pass
        time.sleep(30)

pipeline.eligible = eligible_omni
pipeline.ensure_generation_finished = wait_for_omni

if __name__=="__main__":
    sys.exit(pipeline.main())
