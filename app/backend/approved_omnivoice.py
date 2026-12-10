"""Production policy: OmniVoice (10 passos; Célia oficial = receita Shorts V1, 32 passos, seed 7319), adaptive seeds, ECAPA gate before WAV publishing."""
from __future__ import annotations
import time
import uuid
from pathlib import Path

import numpy as np
import soundfile as sf

from seed_intelligence import SeedMap, SimilarityGate, threshold_for

from voice_quality_v03 import mode_for, evaluate as acoustic_evaluate, observe as acoustic_observe, load as acoustic_load

gate = SimilarityGate()

def synthesize_approved(model, reference: Path, transcript: str, text: str, language: str,
                        speed: float, data_dir: Path, emotion: str | None = None,
                        voice_id: str = "celia-oficial-v1-shorts", fusion: dict | None = None,
                        generation_mode: str = "video"):
    from omnivoice.utils.common import fix_random_seed
    import torch
    if generation_mode not in {"live", "video"}:
        raise ValueError("unsupported_generation_mode")
    official = voice_id == "celia-oficial-v1-shorts"
    if generation_mode == "live" and not official:
        raise ValueError("live_profile_requires_official_celia_voice")
    shorts = official and generation_mode == "video"
    steps = 10
    recipe = None
    if official:
        import json
        config_path = Path(__file__).resolve().parents[2] / "config" / "voz-oficial-celia.json"
        recipe = json.loads(config_path.read_text(encoding="utf-8"))["producao_videos" if shorts else "ao_vivo"]
        steps = int(recipe["num_step"])
        speed = float(recipe["speed"])
    quality_mode = mode_for(voice_id)
    gate_id = "acoustic-v03-20261210.1" if quality_mode == "experimental" else "ecapa-v1"
    config = f"omnivoice-v2-{steps}steps-{gate_id}-speed-{speed:.2f}"
    merged_prompt = None
    if fusion:
        from fusion_codebooks import compose_prompt, fingerprint
        ref_b, transcript_b, alpha = fusion["ref_b"], fusion["transcript_b"], fusion["alpha"]
        source = model.create_voice_clone_prompt(str(reference), transcript)
        other = model.create_voice_clone_prompt(str(ref_b), transcript_b)
        merged_prompt = compose_prompt(model, source, other, alpha)
        config += "-codebooks-" + fingerprint(reference, ref_b, alpha)
    policy = SeedMap(data_dir/"omnivoice"/"seed-intelligence", Path(reference), voice_id,
                     config, "pt-br" if language == "pt" else language, emotion or "neutral")
    candidates = ([(int(recipe["seed"]) + int(recipe["retry_seed_step"]) * i, "receita-shorts") for i in range(4)] if shorts else policy.proposals(text))
    options = dict(speed=speed, num_step=steps, guidance_scale=float(recipe["guidance_scale"]) if recipe else 2.0,
                   normalize_text=True,postprocess_output=True,
                   position_temperature=5.0,class_temperature=0.0)
    results = []
    limit = float(acoustic_load()[3]) if quality_mode == "experimental" else threshold_for(voice_id)
    for index, (seed, role) in enumerate(candidates, 1):
        fix_random_seed(seed)
        started = time.perf_counter()
        with torch.inference_mode():
            if merged_prompt is not None:
                result = model.generate(text=text, language=language,
                                        voice_clone_prompt=merged_prompt, **options)[0]
            else:
                result = model.generate(text=text, language=language,ref_audio=str(reference),
                                        ref_text=transcript,**options)[0]
        generation_ms = (time.perf_counter() - started)*1000
        samples = np.asarray(result.detach().float().cpu() if hasattr(result,"detach") else result,
                             dtype=np.float32).squeeze()
        valid = (samples.ndim==1 and samples.size>=7200 and np.isfinite(samples).all()
                 and float(np.max(np.abs(samples)))>=.001 and
                 float(np.mean(np.abs(samples)>=.998))<.002)
        quality = None
        score = None
        biometric_ms = 0.0
        reason = "invalid_wav" if not valid else "below_similarity"
        if valid:
            start_gate = time.perf_counter()
            if quality_mode == "experimental":
                quality = acoustic_evaluate(samples,24000)
                score = quality["score"]
            else:
                score = gate.evaluate(Path(reference),samples,24000)
            biometric_ms = (time.perf_counter()-start_gate)*1000
            if quality is not None:
                acoustic_observe(data_dir,quality,mode=quality_mode,voice_id=voice_id,generation_mode=generation_mode,attempt=index,seed=seed)
        approved = valid and score is not None and score >= limit and (quality_mode != "experimental" or (quality is not None and quality["decision"]=="approve" and quality["integrity_passed"]))
        if quality_mode == "experimental" and not approved and valid: reason = "below_acoustic_quality"
        if approved: reason = "approved"
        if quality_mode=="experimental" and quality is None:
            quality={"method":"acoustic-v03","decision":"reject","integrity_passed":False,"score":None,"threshold":limit,"error":"invalid_wav"}
            acoustic_observe(data_dir,quality,mode=quality_mode,voice_id=voice_id,generation_mode=generation_mode,attempt=index,seed=seed)
        policy.record(seed=seed,role=role,text=text,score=score,
                      approved=approved,reason=reason,steps=steps,
                      generation_ms=generation_ms,biometric_ms=biometric_ms,quality=quality)
        results.append(dict(attempt=index,seed=seed,role=role,similarity=score if quality_mode!="experimental" else None,
                            approved=approved,reason=reason,quality=quality if quality_mode=="experimental" else None,
                            generation_ms=round(generation_ms,2),
                            biometric_ms=round(biometric_ms,2)))
        if approved:
            output = data_dir/"saidas"
            output.mkdir(parents=True,exist_ok=True)
            target = output/(uuid.uuid4().hex+".wav")
            sf.write(target,samples,24000,subtype="PCM_16")
            return dict(status="APPROVED",path=str(target),url="/api/saidas/"+target.name,
                        duration=samples.size/24000,engine="omnivoice",
                        reference=Path(reference).name,similarity_ecapa=score if quality_mode!="experimental" else None,
                        quality=quality if quality_mode=="experimental" else None,
                        threshold=limit,seed=seed,steps=steps,attempts=index,
                        evaluations=results,voice_id=voice_id,generation_mode=generation_mode,
                         fusion_method="codebooks" if fusion else None,
                         fusion_alpha=fusion["alpha"] if fusion else None)
    return dict(status="NO_APPROVED_AUDIO",path=None,url=None,attempts=len(results),
                engine="omnivoice",threshold=limit,steps=steps,evaluations=results,
                detail="Nenhuma seed passou no avaliador vocal selecionado")
