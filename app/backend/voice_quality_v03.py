"""Local CPU-only acoustic preference gate. Experimental, not biometric identity."""
from pathlib import Path
import hashlib, json, time, functools, logging, math
import numpy as np
from voice_quality_v03_features import features
ROOT=Path(__file__).resolve().parents[2]
MODEL=ROOT/'config/voice-quality-v03.model.json'
CONFIG=ROOT/'config/voice-quality-v03.policy.json'
VERSION='v03-20261210.1'
EXPECTED_SHA='24ec521835e19514a533e6beb8507a48139a296aff79e4213e275cb9a9b2479f'
log=logging.getLogger(__name__)
def mode_for(voice_id):
    if voice_id!='celia-oficial-v1-shorts': return 'legacy'
    p=json.loads(CONFIG.read_text(encoding='utf8'))
    if p.get('mode')!='experimental' or p.get('explicit_experimental_authorization') is not True:
        raise ValueError('celia_v03_policy_missing_or_invalid')
    return 'experimental'
@functools.lru_cache(maxsize=1)
def load():
    raw=MODEL.read_bytes(); digest=hashlib.sha256(raw).hexdigest()
    if digest!=EXPECTED_SHA:raise ValueError('artifact_sha256_mismatch')
    d=json.loads(raw)
    if d['method']!='acoustic-v03' or d['version']!=VERSION or d['qualification']!='experimental':raise ValueError('invalid_artifact')
    mu,sd,c=(np.asarray(d[k],dtype=float) for k in ('mean','scale','coef'))
    threshold=float(d['threshold'])
    if mu.shape!=(66,) or sd.shape!=(66,) or c.shape!=(67,) or not np.isfinite(np.r_[mu,sd,c,threshold]).all() or np.any(sd<=0):raise ValueError('invalid_coefficients')
    return mu,sd,c,threshold
def evaluate(samples,sr=24000):
    start=time.perf_counter(); quality={'method':'acoustic-v03','model_version':VERSION,'artifact_sha256':EXPECTED_SHA,'qualification':'experimental','decision':'reject','integrity_passed':False,'score':None,'threshold':None}
    try:
        x=np.asarray(samples,dtype=np.float32)
        if x.ndim!=1 or sr<=0 or len(x)<sr*.3 or not np.isfinite(x).all() or np.max(abs(x))<.001 or np.mean(abs(x)>=.998)>=.002 or abs(float(x.mean()))>=.02:raise ValueError('invalid_audio')
        # Match soundfile PCM16 write/read used for benchmark.
        x=(np.clip(np.floor(x.astype(np.float64)*32768),-32768,32767)/32768).astype(np.float32)
        mu,sd,c,cut=load(); a=features(x,sr)
        score=float(c[0]+((a-mu)/sd)@c[1:])
        if not math.isfinite(score):raise ValueError('invalid_score')
        quality.update(score=score,threshold=cut,integrity_passed=True,decision='approve' if score>=cut else 'reject')
    except Exception as exc:
        quality['error']=type(exc).__name__+':'+str(exc)
    quality['elapsed_ms']=round((time.perf_counter()-start)*1000,4)
    return quality
def observe(data_dir,quality,**context):
    """Separate append-only diagnostics; no SeedMap or human label changes."""
    try:
        p=Path(data_dir)/'logs'/'voice-quality-v03-attempts.jsonl';p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('a',encoding='utf8') as f:f.write(json.dumps(dict(time_unix=time.time(),quality=quality,**context),ensure_ascii=False,allow_nan=False)+'\n')
    except Exception:log.exception('V03 shadow log failure')
