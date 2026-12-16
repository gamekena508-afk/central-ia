"""Private local Célia Reverb INT8 worker. No acoustic approval, retry or seed ranking."""
from __future__ import annotations
import hashlib, io, json, os, secrets, threading, time, uuid, wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
PORT=18873
ENGINE="reverb_int8"
VOICE="celia-oficial-v1-shorts"
# Use cached released weights only; do not contact remote services at runtime.
os.environ.setdefault("HF_HUB_OFFLINE","1")
os.environ.setdefault("TRANSFORMERS_OFFLINE","1")
os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN","1")
class ReverbEngine:
    def __init__(self):
        import numpy as np
        import torch
        from reverb_tts import TTS
        self.np,self.torch=np,torch
        self.lock=threading.Lock()
        self.requests=0
        self.errors=0
        self.load_count=1
        self.condition_count=1
        self.boot_id=uuid.uuid4().hex
        self.started=time.perf_counter()
        cfg=json.loads((ROOT/"config/voz-oficial-celia.json").read_text(encoding="utf-8"))
        ref=ROOT/cfg["referencia"]
        if hashlib.sha256(ref.read_bytes()).hexdigest()!=cfg["sha256"]:raise RuntimeError("reference hash mismatch")
        if not torch.cuda.is_available():raise RuntimeError("CUDA required")
        self.tts=TTS.from_pretrained(variant="int8",device="cuda:0",dtype=torch.float16)
        self.voice=self.tts.voice(str(ref),cfg["ref_text"],language="pt")
        self.rate=int(self.tts.sample_rate)
        if self.rate!=24000:raise RuntimeError("unexpected sample rate")
        self._synthesize("Teste de aquecimento.",991)
        self.startup_ms=(time.perf_counter()-self.started)*1000
    def _synthesize(self,text,seed):
        t=self.torch
        with t.inference_mode():
            t.cuda.reset_peak_memory_stats()
            t.cuda.synchronize()
            start=time.perf_counter()
            samples=self.np.asarray(self.tts.generate(text,self.voice,language="pt",seed=seed,steps=8),dtype=self.np.float32).squeeze()
            t.cuda.synchronize()
            generation_ms=(time.perf_counter()-start)*1000
        if samples.ndim!=1 or not samples.size or not self.np.isfinite(samples).all() or self.np.max(self.np.abs(samples))<1e-5:
            raise ValueError("invalid_pcm")
        # No acoustic evaluation. PCM integrity and conversion only.
        buf=io.BytesIO()
        pcm=(self.np.clip(samples,-1.0,1.0)*32767).astype("<i2")
        with wave.open(buf,"wb") as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(self.rate);w.writeframes(pcm.tobytes())
        return buf.getvalue(),generation_ms,t.cuda.max_memory_allocated()/1048576
    def health(self):
        return dict(engine=ENGINE,voice_id=VOICE,ready=True,load_count=self.load_count,conditioning_count=self.condition_count,boot_id=self.boot_id,steps=8,rate=self.rate,requests=self.requests,errors=self.errors,startup_ms=self.startup_ms,acoustic_gate=False,max_attempts=1,weights_license="CC-BY-NC-4.0")
    def generate(self,text):
        start=time.perf_counter()
        with self.lock:
            queue_ms=(time.perf_counter()-start)*1000
            self.requests+=1
            try:
                # Seed is simply the sampler input. No selection, retry, rank or history.
                wav,ms,vram=self._synthesize(text,42)
            except Exception:
                self.errors+=1
                raise
        return wav,dict(generation_ms=round(ms,3),queue_ms=round(queue_ms,3),peak_vram_mib=round(vram,3),attempts=1,acoustic_gate=False)
class Handler(BaseHTTPRequestHandler):
    def log_message(self,fmt,*args):pass
    def reply(self,status,data,mime="application/json",headers=None):
        if isinstance(data,dict):data=json.dumps(data).encode()
        self.send_response(status);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(data)));self.send_header("Cache-Control","no-store")
        for k,v in (headers or {}).items():self.send_header(k,str(v))
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.path=="/health":self.reply(200,self.server.engine.health())
        else:self.reply(404,{"error":"not_found"})
    def do_POST(self):
        if self.path!="/generate":return self.reply(404,{"error":"not_found"})
        # No browser CORS requests and no external interfaces.
        if self.headers.get("Origin") is not None or self.headers.get("X-Celia-Reverb")!="1":
            return self.reply(403,{"error":"local_client_required"})
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=16384 or self.headers.get_content_type()!="application/json":raise ValueError("bad_request")
            data=json.loads(self.rfile.read(size));text=data.get("text")
            if not isinstance(text,str) or not text.strip() or len(text)>1500:raise ValueError("bad_text")
        except (ValueError,TypeError,AttributeError):return self.reply(400,{"error":"invalid_request"})
        try:
            wav,timing=self.server.engine.generate(text.strip())
            self.reply(200,wav,"audio/wav",{"X-Reverb-Timing":json.dumps(timing,separators=(",",":")),"X-Reverb-Engine":ENGINE})
        except (BrokenPipeError,ConnectionResetError):return
        except Exception as e:
            print("generation_error",type(e).__name__,flush=True)
            self.reply(500,{"error":"generation_failed","attempts":1})
def main():
    # Bind before loading: an accidental second launch cannot load a second GPU model.
    server=ThreadingHTTPServer(("127.0.0.1",PORT),Handler)
    server.daemon_threads=True
    server.engine=ReverbEngine()
    print(json.dumps(server.engine.health()),flush=True)
    server.serve_forever()
if __name__=="__main__":main()
