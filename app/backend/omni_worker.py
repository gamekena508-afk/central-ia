"""Synthesis with the installed OmniVoice runtime and the production voice catalog."""
import os
import sys
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from runtime import CELIA, DATA

sys.path.insert(0, str(CELIA / "src"))
from production_profiles import reference
from catalogar_vozes_sql import record

app = FastAPI(docs_url=None, redoc_url=None)
lock = threading.Lock()
model = None


class Speech(BaseModel):
    channel: str
    language: str
    speed: float | None = Field(default=None, ge=0.5, le=2.0)
    seed: int = Field(default=7319, ge=0, le=2147483647)
    num_step: int = Field(default=32, ge=1, le=64)
    guidance_scale: float = Field(default=2.0, ge=0, le=5)
    text: str = Field(min_length=1, max_length=1500)


@app.get("/health")
def health():
    return {"status": "ok", "engine": "omnivoice", "engine_loaded": model is not None}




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
            model = OmniVoice.from_pretrained(os.environ["CENTRAL_OMNI_MODEL"], device_map="cuda:0", torch_dtype=torch.float16)
        options = {"speed": job.speed or speed, "num_step": job.num_step, "guidance_scale": job.guidance_scale}
        if job.channel in {"celia", "celia-serie"}:
            from celia.tts.production_voice import GENERATION_OPTIONS, MODEL_PATH
            if Path(MODEL_PATH).resolve() != Path(os.environ["CENTRAL_OMNI_MODEL"]).resolve():
                raise ValueError("O modelo configurado diverge do perfil da Célia.")
            options = {**GENERATION_OPTIONS, **options}
        fix_random_seed(job.seed)
        with torch.inference_mode():
            audio = model.generate(text=job.text.strip(), language=job.language, ref_audio=str(wav),
                                   ref_text=transcript, **options)[0]
        samples = np.asarray(audio.detach().float().cpu() if hasattr(audio, "detach") else audio).squeeze()
        if samples.ndim != 1 or len(samples) < 7200 or not np.isfinite(samples).all() or np.max(np.abs(samples)) < 0.001:
            raise ValueError("O motor não produziu uma fala válida.")
        folder = DATA / "saidas"
        folder.mkdir(exist_ok=True)
        target = folder / (uuid.uuid4().hex + ".wav")
        sf.write(target, samples, 24000)
        if job.channel in {"mapfall", "synthetic-frontier", "loreomaly"}:
            record("central-ia", job.channel, job.language, target, "OmniVoice / catálogo oficial")
        return {"path": str(target), "url": "/api/saidas/" + target.name, "duration": len(samples)/24000,
                "reference": wav.name, "engine": "omnivoice"}
    except Exception as error:
        raise HTTPException(400, str(error)) from error
    finally:
        lock.release()
