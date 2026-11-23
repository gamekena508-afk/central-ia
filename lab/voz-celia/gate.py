"""Gate de laboratório Célia: ECAPA-TDNN + integridade + Tagarela; sem XTTS."""
from __future__ import annotations
import importlib.util
import json
import sys
import uuid
import urllib.request
from pathlib import Path
import numpy as np
import soundfile as sf
from common import ROOT, REF

sys.path.insert(0, str(ROOT / "app" / "backend"))
from seed_intelligence import SimilarityGate, THRESHOLD

THRESHOLDS = {"ecapa_min": THRESHOLD, "wer_max": 0.15, "clipping_max": 0.002,
              "dur_max_s": 20.0, "dur_min_s": 0.4, "chars_per_s_range": [5.0, 25.0]}
ASR_URL = "http://127.0.0.1:8011/v1/audio/transcriptions"
LANGS_CALIBRADOS = {"pt"}

def _avaliar_wer():
    source = Path.home() / ".claude/skills/benchmark-unificado-voz/assets/avaliar_wer.py"
    spec = importlib.util.spec_from_file_location("avaliar_wer", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

class Gate:
    def __init__(self, **legacy_options):
        if legacy_options.get("xtts"):
            raise ValueError("XTTS aposentado; usar ECAPA")
        self.aw = _avaliar_wer()
        self.bio = SimilarityGate()

    def asr(self, path, lang, expected):
        boundary = "g" + uuid.uuid4().hex
        payload = (f'--{boundary}\r\nContent-Disposition: form-data; name="model"\r\n\r\ntagarela-q2-int8\r\n'
                   f'--{boundary}\r\nContent-Disposition: form-data; name="language"\r\n\r\n{lang}\r\n'
                   f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n'
                   f'Content-Type: audio/wav\r\n\r\n').encode()
        payload += Path(path).read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(ASR_URL, data=payload, method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        try:
            with urllib.request.urlopen(req, timeout=150) as response:
                transcript = json.load(response).get("text", "")
        except Exception as exc:
            return {"erro": str(exc)[:120]}
        wer, cer = self.aw.score(expected, transcript)
        return {"model":"tagarela-q2-int8","text":transcript,
                "wer":round(wer,4),"cer":round(cer,4)}

    def integridade(self, path):
        pcm, rate = sf.read(str(path),dtype="float32",always_2d=True)
        mono=pcm.mean(axis=1)
        peak=float(np.max(np.abs(mono))) if mono.size else 0.
        ok=bool(mono.size>=7200 and np.isfinite(mono).all() and peak>=.001)
        clip=float(np.mean(np.abs(pcm)>=.999)) if pcm.size else 1.
        return {"ok":ok,"duration_s":round(len(mono)/rate,3),"sample_rate":rate,
                "peak":round(peak,4),"clipping_ratio":round(clip,5)}

    def evaluate(self,path,text,lang="pt",expected=None,usar_asr=True):
        t=THRESHOLDS
        out={"integridade":self.integridade(path)}
        i=out["integridade"]
        cps=len(text)/i["duration_s"] if i["duration_s"] else 0.
        out["duracao"]={"chars_por_s":round(cps,2),
                        "ok":t["dur_min_s"]<=i["duration_s"]<=t["dur_max_s"] and
                        (lang!="pt" or t["chars_per_s_range"][0]<=cps<=t["chars_per_s_range"][1])}
        checks={"integridade":i["ok"] and i["clipping_ratio"]<=t["clipping_max"],
                "duracao":out["duracao"]["ok"]}
        if usar_asr:
            a=out["asr"]=self.asr(path,lang,expected or text)
            a["ok"]="wer" in a and a["wer"]<=t["wer_max"]
            checks["asr"]=a["ok"]
        try:
            pcm,rate=sf.read(str(path),dtype="float32",always_2d=True)
            score=self.bio.evaluate(REF,pcm.mean(axis=1),int(rate))
            out["ecapa"]={"cosine":round(score,5),"ok":score>=t["ecapa_min"],
                          "encoder":"wespeaker-ecapa512"}
        except Exception as exc:
            out["ecapa"]={"cosine":None,"ok":False,"error":str(exc)[:160],
                          "encoder":"wespeaker-ecapa512"}
        checks["ecapa"]=out["ecapa"]["ok"]
        out["checks"]=checks
        out["limiares_calibrados_para_idioma"]=lang in LANGS_CALIBRADOS
        out["resultado"]="aceito" if all(checks.values()) else "reprovado"
        out["motivos"]=[key for key,passed in checks.items() if not passed]
        return out

    def close(self):
        pass
