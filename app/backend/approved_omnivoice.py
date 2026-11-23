"""Production policy: 10-step OmniVoice, adaptive seeds, ECAPA gate before WAV publishing."""
from __future__ import annotations
import time
import uuid
from pathlib import Path

import numpy as np
import soundfile as sf

from seed_intelligence import SeedMap, SimilarityGate, THRESHOLD

gate = SimilarityGate()

def synthesize_approved(model, reference: Path, transcript: str, text: str, language: str,
                        speed: float, data_dir: Path, emotion: str | None = None,
                        voice_id: str = "celia-oficial-v2", fusion: dict | None = None):
    from omnivoice.utils.common import fix_random_seed
    import torch
    config = f"omnivoice-v2-10steps-ecapa-v1-speed-{speed:.2f}"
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
    candidates = policy.proposals(text)
    options = dict(speed=speed, num_step=10, guidance_scale=2.0,
                   normalize_text=True,postprocess_output=True,
                   position_temperature=5.0,class_temperature=0.0)
    results = []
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
        score = None
        biometric_ms = 0.0
        reason = "invalid_wav" if not valid else "below_similarity"
        if valid:
            start_gate = time.perf_counter()
            score = gate.evaluate(Path(reference),samples,24000)
            biometric_ms = (time.perf_counter()-start_gate)*1000
        approved = valid and score is not None and score >= THRESHOLD
        if approved: reason = "approved"
        policy.record(seed=seed,role=role,text=text,score=score,
                      approved=approved,reason=reason,steps=10,
                      generation_ms=generation_ms,biometric_ms=biometric_ms)
        results.append(dict(attempt=index,seed=seed,role=role,similarity=score,
                            approved=approved,reason=reason,
                            generation_ms=round(generation_ms,2),
                            biometric_ms=round(biometric_ms,2)))
        if approved:
            output = data_dir/"saidas"
            output.mkdir(parents=True,exist_ok=True)
            target = output/(uuid.uuid4().hex+".wav")
            sf.write(target,samples,24000,subtype="PCM_16")
            return dict(status="APPROVED",path=str(target),url="/api/saidas/"+target.name,
                        duration=samples.size/24000,engine="omnivoice",
                        reference=Path(reference).name,similarity_ecapa=score,
                        threshold=THRESHOLD,seed=seed,steps=10,attempts=index,
                        evaluations=results,voice_id=voice_id,
                         fusion_method="codebooks" if fusion else None,
                         fusion_alpha=fusion["alpha"] if fusion else None)
    return dict(status="NO_APPROVED_AUDIO",path=None,url=None,attempts=len(results),
                engine="omnivoice",threshold=THRESHOLD,steps=10,evaluations=results,
                detail="Nenhuma seed passou na biometria ECAPA em quatro tentativas")
