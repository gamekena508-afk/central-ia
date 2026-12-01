"""Single candidate on existing worker; validate float and encoded WAV."""
import hashlib,time,sys,os
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy import signal
from contextual_voice_router import THRESHOLD,ROOT
from seed_intelligence import SimilarityGate
from fusion_codebooks import resolve_pair,compose_prompt
gate=SimilarityGate()
_prompts={}
def executor(model,reference,transcript,speed):
 import torch
 from omnivoice.utils.common import fix_random_seed
 ref=Path(reference)
 a,b=resolve_pair(ROOT,"celia-blondie")
 if a.resolve()!=ref.resolve():raise ValueError("unexpected official reference")
 bt=(ROOT/"lab/replicando-fusao-omnivoice/referencia-blondie.txt").read_text(encoding="utf8").strip()
 def prompt(g):
  key=(id(model),g,hashlib.sha256(a.read_bytes()).hexdigest(),hashlib.sha256(b.read_bytes()).hexdigest())
  if key not in _prompts:
   with torch.inference_mode():
    pa=model.create_voice_clone_prompt(str(a),transcript)
    _prompts[key]=pa if g=="A" else compose_prompt(model,pa,model.create_voice_clone_prompt(str(b),bt),.875 if g=="D" else .75)
  return _prompts[key]
 def generate(action,text,deadline,target):
  t=time.monotonic();fail=[];m={"eligible":False,"failures":fail,"score":0.,"float_score":0.}
  if t>=deadline:fail.append("deadline");return m
  fix_random_seed(action.seed)
  with torch.inference_mode():
   y=model.generate(text=text,language="pt",voice_clone_prompt=prompt(action.group),speed=speed,num_step=action.steps,guidance_scale=2.,normalize_text=True,postprocess_output=True,position_temperature=5.,class_temperature=0.)[0]
  m["synthesis_ms"]=(time.monotonic()-t)*1000
  x=np.asarray(y.detach().float().cpu() if hasattr(y,"detach") else y,dtype=np.float32).squeeze()
  if x.ndim!=1 or len(x)<7200 or not np.isfinite(x).all() or max(abs(x))<.001:
   fail.append("invalid");return m
  sf.write(target,x,24000,subtype="PCM_16")
  # fsync WAV before recording its hash in ledger.
  with target.open("r+b") as f:f.flush();os.fsync(f.fileno())
  w,sr=sf.read(target,dtype="float32")
  f,p=signal.welch(w,sr,nperseg=min(len(w),8192),detrend=False)
  m.update(duration=len(w)/sr,sub20=float(100*p[f<20].sum()/max(float(p.sum()),1e-20)),dc=float(w.mean()),clipping=float(np.mean(abs(w)>=.998)))
  if m["sub20"]>=10:fail.append("sub20")
  if abs(m["dc"])>=.02:fail.append("DC")
  if m["clipping"]>=.002:fail.append("clipping")
  m["float_score"]=float(gate.evaluate(ref,x,24000));m["score"]=float(gate.evaluate(ref,w,sr))
  if not np.isfinite([m["float_score"],m["score"]]).all() or min(m["score"],m["float_score"])<THRESHOLD:fail.append("ECAPA")
  # Fail closed if ASR is unavailable. No extra inference after deadline.
  if time.monotonic()<deadline:
   sys.path.insert(0,str(ROOT/"lab/replicando-fusao-omnivoice"))
   from asr_score import transcribe,DEFAULT_URL,error_rates
   try:
    m["transcript"]=transcribe(target,DEFAULT_URL,"tagarela-q2-int8")
    m["wer"]=error_rates(text,m["transcript"])[0]
    if m["wer"]!=0:fail.append("ASR")
   except Exception:fail.append("ASR_unavailable")
  else:fail.append("deadline")
  m["eligible"]=not fail;m["elapsed_ms"]=(time.monotonic()-t)*1000
  return m
 return generate
