"""Cliente local para a Central IA. Reutilizado pelos agentes e canais."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("CELIA_CENTRAL_IA_URL", "http://127.0.0.1:8877").rstrip("/")
if BASE not in {"http://127.0.0.1:8877", "http://127.0.0.1:8878", "http://localhost:8877", "http://localhost:8878"}:
    raise ValueError("Central IA deve usar loopback local nas portas de produção/teste")


def ensure_central():
    def ready():
        try:
            with urllib.request.urlopen(BASE + "/api/health", timeout=2) as res:
                return json.load(res).get("model_boot") == "disabled"
        except urllib.error.URLError:
            return False
    if ready():
        return
    logs = ROOT / "data/logs"
    logs.mkdir(parents=True, exist_ok=True)
    with (logs / "central-client-launch.log").open("ab") as log:
        subprocess.Popen([sys.executable, str(ROOT / "app/backend/server.py")], cwd=ROOT,
                         stdout=log, stderr=log, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    for _ in range(30):
        if ready():
            return
        time.sleep(0.2)
    raise RuntimeError("A Central não respondeu na porta 8877.")


def ensure_omni_ready(timeout=120):
    """Return verified new-worker health, or None for a legacy worker."""
    ensure_central()
    deadline = time.monotonic() + timeout
    requested = False
    while time.monotonic() < deadline:
        with urllib.request.urlopen(BASE + "/api/engines", timeout=5) as response:
            engine = next(e for e in json.load(response) if e["id"] == "omni")
        if engine["state"] == "Desligado" and not requested:
            req = urllib.request.Request(BASE + "/api/engines/omni/start", data=b"{}",
                headers={"Content-Type":"application/json","X-Central-UI":"1"}, method="POST")
            with urllib.request.urlopen(req,timeout=10) as response:
                json.load(response)
            requested = True
        elif engine.get("owner") == "externo":
            raise RuntimeError("OmniVoice não pertence à Central IA")
        else:
            health = engine.get("health") or {}
            if engine.get("state") == "Ligado" and not health.get("lifecycle_version"):
                return None
            if health.get("worker_state") == "ERROR":
                raise RuntimeError("OmniVoice falhou no aquecimento")
            if health.get("lifecycle_version") == "V04.3" and health.get("ready") is True and health.get("engine_loaded") is True:
                return health
        time.sleep(.5)
    raise RuntimeError("OmniVoice não confirmou aquecimento no prazo")


def generate(channel, language, text, **options):
    ensure_central()
    payload = {"channel": channel, "language": language, "text": text, **options}
    request = urllib.request.Request(BASE + "/api/speech", data=json.dumps(payload).encode(),
                                     headers={"Content-Type":"application/json","X-Central-UI":"1"})
    try:
        with urllib.request.urlopen(request, timeout=480) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(json.load(error).get("error","Falha na geração")) from error


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("canal")
    parser.add_argument("idioma", choices=("pt","en"))
    parser.add_argument("texto")
    args = parser.parse_args()
    print(json.dumps(generate(args.canal, args.idioma, args.texto), ensure_ascii=False))
