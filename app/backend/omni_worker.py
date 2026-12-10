"""Synthesis with the installed OmniVoice runtime and the production voice catalog."""
import os
import sys
import threading
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from runtime import DATA
CELIA = Path.home() / "Documents" / "Celia-v02"

sys.path.insert(0, str(CELIA / "src"))
from production_profiles import reference
from catalogar_vozes_sql import record
from approved_omnivoice import synthesize_approved

app = FastAPI(docs_url=None, redoc_url=None)
lock = threading.Lock()
model = None
# SimilarityGate is owned and cached by approved_omnivoice.


class Speech(BaseModel):
    channel: str
    language: str
    speed: float | None = Field(default=None, ge=0.5, le=2.0)
    seed: int | None = Field(default=None, ge=0, le=2147483647)  # legacy clients only; ignored by the V3 gate
    num_step: int = Field(default=10, ge=1, le=64)  # production policy forces 10
    guidance_scale: float = Field(default=2.0, ge=0, le=5)
    text: str = Field(min_length=1, max_length=1500)
    emotion: str | None = Field(default=None, max_length=60)
    fusion_pair: str | None = Field(default=None, max_length=40)
    fusion_alpha: float = Field(default=0.75)
    voice_policy: str | None = Field(default=None,max_length=40)
    session_id: str | None = Field(default=None,max_length=128)
    utterance_id: str | None = Field(default=None,max_length=128)
    speech_mode: str = Field(default="literal",max_length=16)
    generation_mode: str = Field(default="video", max_length=16)


@app.get("/health")
def health():
    from voice_quality_v03 import mode_for, VERSION
    return {"status": "ok", "engine": "omnivoice", "engine_loaded": model is not None, "voice_v4_available": True,"celia_quality_mode":mode_for("celia-oficial-v1-shorts"),"celia_quality_version":VERSION}




@app.post("/speech")
def speech(job: Speech, x_worker_key: str = Header(default="")):
    import secrets
    if not secrets.compare_digest(x_worker_key, os.environ["CENTRAL_WORKER_KEY"]):
        raise HTTPException(403)
    if not lock.acquire(timeout=150):
        raise HTTPException(409, "OmniVoice ocupado. Aguarde a geração atual.")
    try:
        import numpy as np
        import soundfile as sf
        import torch
        from omnivoice import OmniVoice
        from omnivoice.utils.common import fix_random_seed

        global model
        wav, transcript, speed = reference(job.channel, job.language)
        if not job.text.strip() or not transcript:
            raise ValueError("Texto vazio.")
        if model is None:
            model = OmniVoice.from_pretrained(os.environ["CENTRAL_OMNI_MODEL"], device_map="cuda:0", dtype=torch.float16)
        if job.channel in {"celia", "celia-serie"}:
            from celia.tts.production_voice import MODEL_PATH
            if Path(MODEL_PATH).resolve() != Path(os.environ["CENTRAL_OMNI_MODEL"]).resolve():
                raise ValueError("O modelo configurado diverge do perfil oficial da Célia.")
        if job.voice_policy is not None:
            if job.voice_policy != "celia-v4.1" or job.channel != "celia" or job.language != "pt":
                raise ValueError("unsupported_voice_policy")
            from voice_quality_v03 import mode_for
            mode_for("celia-oficial-v1-shorts")
            from contextual_voice_router import run
            from voice_v4_executor import executor
            if job.speech_mode != "literal":
                raise ValueError("free reformulation requires an explicit validated text contract")
            return run(job.text.strip(), job.session_id, job.utterance_id, "literal", None, executor(model,wav,transcript,0.88))
        fusion = None
        if job.fusion_pair is not None:
            from fusion_codebooks import resolve_pair, ALLOWED_ALPHA
            from runtime import ROOT
            if job.fusion_pair != "celia-blondie" or job.channel not in {"celia", "celia-serie"}:
                raise ValueError("fusion_pair_not_authorized_for_channel")
            if job.fusion_alpha not in ALLOWED_ALPHA:
                raise ValueError("fusion_alpha_not_approved")
            a, b = resolve_pair(ROOT, job.fusion_pair)
            raise ValueError("fusion_celia_blondie_legado: fora do caminho oficial desde 09/12/2026 (voz oficial = receita Shorts V1)")
            blondie_text = ROOT / "lab" / "replicando-fusao-omnivoice" / "referencia-blondie.txt"
            fusion = {"ref_b":b, "transcript_b":blondie_text.read_text(encoding="utf-8").strip(),
                      "alpha":job.fusion_alpha}
            wav = a
        voice_id = ("celia-oficial-v1-shorts" if job.channel in {"celia", "celia-serie"}
                    else job.channel + "-" + job.language)
        result = synthesize_approved(model, Path(wav), transcript, job.text.strip(),
                                     job.language, job.speed or speed, DATA, job.emotion,
                                     voice_id=voice_id, fusion=fusion, generation_mode=job.generation_mode)
        if result["status"] == "APPROVED" and job.channel in {"mapfall", "synthetic-frontier", "loreomaly"}:
            record("central-ia", job.channel, job.language, Path(result["path"]),
                   "OmniVoice / ECAPA aprovado")
        return result
    except Exception as error:
        raise HTTPException(400, str(error)) from error
    finally:
        lock.release()
