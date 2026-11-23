"""Motor manager for Central IA: no model loads at application startup."""
from __future__ import annotations
import ctypes
import datetime as dt
import json
import os
import shutil
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
FRONT = ROOT / "app" / "frontend"
HOME = Path.home()
VOICE = ROOT / "motores" / "coqui-tts-server"
OMNI = ROOT / "motores" / "omnivoicev2"
CELIA = HOME / "Documents" / "Celia" / "Codigo" / "Celia"
BENCHMARKS = HOME / "Documents" / "Benchmarks" / "benchmarks-julian"
LLAMA_EXE = BENCHMARKS / "novos-candidatos-2026-11" / "runtime_prism" / "bin" / "llama-server.exe"
CONFIG_FILE = DATA / "engines.local.json"
for folder in ["referencias-voz/favoritos", "experimentos/fusoes",
               "experimentos/datasets", "experimentos/treinamentos",
               "logs", "quarentena/fusoes"]:
    (DATA / folder).mkdir(parents=True, exist_ok=True)

def default_engines():
    return [
      {"id":"xtts","name":"XTTS (APOSENTADO — quarentena raiz)","type":"LEGADO","kind":"retired",
       "port":8000,"cwd":str(VOICE),"executable":str(VOICE/".venv-win"/"Scripts"/"python.exe"),
       "model":"","health_path":"/health","note":"Motor aposentado e arquivado em Documents/_QUARENTENA. Inicialização bloqueada."},
      {"id":"omni","name":"OmniVoice","type":"TTS","kind":"omni",
       "port":8002,"cwd":str(Path(__file__).parent),"executable":str(ROOT/"ambientes"/"celia-omni-win"/"Scripts"/"python.exe"),"model":str(OMNI/"models"),"health_path":"/health",
       "note":"Síntese local por canal. O modelo carrega na primeira fala."},
      {"id":"tagarela","name":"Tagarela","type":"ASR","kind":"unconfigured",
       "port":8003,"cwd":str(CELIA),"executable":"","model":"",
       "health_path":"/health","note":"Modelo ASR localizado, mas adaptador de serviço pendente."},
      {"id":"whisper","name":"Whisper","type":"ASR","kind":"unconfigured",
       "port":8004,"cwd":"","executable":"","model":"","health_path":"/health",
       "note":"Ambiente de transcrição identificado; adaptador de API pendente."},
      {"id":"gemma4-e2b","name":"Gemma 4 E2B (Célia)","type":"LLM","kind":"unconfigured",
       "port":8031,"cwd":"","executable":"",
       "model":str(HOME/"Documents"/"IA"/"Modelos"/"gemma4-e2b"/"gemma-4-E2B-it-Q4_0.gguf"),
       "health_path":"/health","note":"Servidor llama.cpp da Célia. A Central monitora na porta 8031."},
      {"id":"llama","name":"Llama Server","type":"LLM","kind":"llama",
       "port":8080,"cwd":str(LLAMA_EXE.parent),"executable":str(LLAMA_EXE),"model":"",
       "health_path":"/health","note":"Escolha um arquivo GGUF para habilitar a inicialização."}
    ]

def load_engines():
    originals={e["id"]:e for e in default_engines()}
    if CONFIG_FILE.exists():
        try:
            overrides=json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            for id, cfg in overrides.items():
                if id in originals and isinstance(cfg,dict):
                    for key in ("port","executable","model","cwd"):
                        if key in cfg: originals[id][key]=cfg[key]
        except Exception: pass
    return originals

def save_config(engines):
    safe={id:{k:e.get(k) for k in ("port","executable","model","cwd")} for id,e in engines.items()}
    temp=CONFIG_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(safe,ensure_ascii=False,indent=2),encoding="utf-8")
    temp.replace(CONFIG_FILE)

def port_listening(port):
    try:
        with socket.create_connection(("127.0.0.1",int(port)),timeout=0.12): return True
    except (OSError,ValueError): return False

def get_health(port,path):
    try:
        u=f"http://127.0.0.1:{int(port)}{path}"
        with urllib.request.urlopen(u,timeout=0.5) as r:
            if r.status!=200:return None
            content=r.read(16000)
            try: return json.loads(content)
            except Exception: return {"status":"ok"}
    except Exception: return None

def _time():
    return dt.datetime.now(dt.timezone.utc).isoformat()

class EngineManager:
    def __init__(self):
        self.engines=load_engines()
        self.owned={}
        self.worker_key=secrets.token_urlsafe(32)
        self.started={}
        self.errors={}
        self.lock=threading.RLock()
    def list(self):
        with self.lock:
            return [self.status(id) for id, engine in self.engines.items() if engine["kind"] != "retired"]
    def status(self,id):
        e=self.engines.get(id)
        if not e: raise KeyError("Motor desconhecido")
        p=self.owned.get(id)
        alive=p is not None and p.poll() is None
        health=get_health(e["port"],e["health_path"]) if (alive or port_listening(e["port"])) else None
        if alive:
            state="Ligado" if health else "Iniciando"
            owner="central"
        elif health:
            state="Ligado"
            owner="externo"
        elif port_listening(e["port"]):
            state="Conflito de porta"
            owner="externo"
        else:
            state="Desligado"
            owner=None
        configured=e["kind"] not in {"unconfigured","retired"} and bool(e["executable"]) and Path(e["executable"]).exists()
        if e["kind"]=="llama": configured=configured and bool(e["model"]) and Path(e["model"]).is_file()
        loaded=bool(health.get("engine_loaded",True)) if health and isinstance(health,dict) else False
        return {**e,"state":state,"owner":owner,"configured":configured,
                "loaded":loaded,"pid":p.pid if alive else None,
                "error":self.errors.get(id),"health":health,"started_at":self.started.get(id)}
    def update(self,id,updates):
        with self.lock:
            e=self.engines.get(id)
            if e is None:raise KeyError("Motor desconhecido")
            if e["kind"]=="retired":raise ValueError("Motor aposentado: configuração bloqueada")
            p=self.owned.get(id)
            if p and p.poll() is None:raise ValueError("Desligue este processo antes de alterar configurações")
            clean={}
            for k in ("port","executable","model","cwd"):
                if k in updates:
                    val=updates[k]
                    if k=="port":
                        try:val=int(val)
                        except Exception:raise ValueError("Porta inválida")
                        if not 1024<=val<=65535:raise ValueError("Use porta entre 1024 e 65535")
                        if val==8877:raise ValueError("Porta reservada para a Central")
                    else:
                        if not isinstance(val,str) or len(val)>2000:raise ValueError("Caminho inválido")
                    clean[k]=val
            e.update(clean)
            save_config(self.engines)
            return self.status(id)
    def start(self,id):
        with self.lock:
            e=self.engines.get(id)
            if not e:raise KeyError("Motor desconhecido")
            if e["kind"]=="retired":raise ValueError("Motor aposentado: somente OmniVoice pode iniciar. XTTS na quarentena raiz.")
            if e["kind"]=="unconfigured":raise ValueError("Adaptador ainda não configurado: "+e["note"])
            p=self.owned.get(id)
            if p and p.poll() is None:return self.status(id)
            if port_listening(e["port"]):
                if get_health(e["port"],e["health_path"]):
                    raise ValueError("Já existe serviço nessa porta; detectado como externo. A Central não assumirá controle dele.")
                raise ValueError("Porta ocupada por outro processo. Escolha uma porta livre.")
            exe=Path(e["executable"])
            if not exe.is_file():raise ValueError("Executável não encontrado: "+str(exe))
            cwd=Path(e["cwd"])
            if not cwd.is_dir():raise ValueError("Diretório de trabalho inexistente")
            port=str(e["port"])
            env=os.environ.copy()
            env["PYTHONUNBUFFERED"]="1"
            if e["kind"]=="retired":
                raise ValueError("Motor aposentado")
            if e["kind"]=="xtts":
                args=[str(exe),"-m","uvicorn","server:app","--host","127.0.0.1","--port",port]
                env["COQUI_TOS_AGREED"]="1"
            elif e["kind"]=="omni":
                env["CENTRAL_WORKER_KEY"]=self.worker_key
                env["CENTRAL_OMNI_MODEL"]=e["model"]
                env["HF_HUB_OFFLINE"]="1"
                omni_source=str(OMNI/"source")
                env["PYTHONPATH"]=omni_source+os.pathsep+env.get("PYTHONPATH","")
                args=[str(exe),"-m","uvicorn","omni_worker:app","--host","127.0.0.1","--port",port]
            elif e["kind"]=="llama":
                model=Path(e["model"])
                if not model.is_file():raise ValueError("Selecione um arquivo GGUF existente nas configurações")
                args=[str(exe),"--model",str(model),"--host","127.0.0.1","--port",port]
            else:raise ValueError("Motor sem adaptador de execução")
            logpath=DATA/"logs"/f"{id}.log"
            logfile=open(logpath,"ab")
            flags=getattr(subprocess,"CREATE_NO_WINDOW",0)
            try:
                proc=subprocess.Popen(args,cwd=str(cwd),env=env,stdout=logfile,stderr=subprocess.STDOUT,creationflags=flags)
                self.owned[id]=proc
                self.started[id]=_time()
                self.errors.pop(id,None)
            except Exception as err:
                self.errors[id]=str(err)
                raise ValueError("Falha ao inicializar: "+str(err))
            finally:logfile.close()
            return self.status(id)
    def stop(self,id):
        with self.lock:
            if id not in self.engines:raise KeyError("Motor desconhecido")
            p=self.owned.get(id)
            if not p or p.poll() is not None:
                if self.status(id)["owner"]=="externo":
                    raise ValueError("Servidor externo detectado; a Central não o desligará")
                return self.status(id)
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], check=True,
                               stdout=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                p.terminate()
            try:p.wait(timeout=2)
            except subprocess.TimeoutExpired:pass
            return self.status(id)
    def logs(self,id):
        if id not in self.engines:raise KeyError("Motor desconhecido")
        path=DATA/"logs"/f"{id}.log"
        if not path.exists():return ""
        with path.open("rb") as f:
            f.seek(max(0,path.stat().st_size-14000))
            return f.read().decode("utf-8","replace")

CPU_LAST=None
def _cpu_percent():
    global CPU_LAST
    if sys.platform!="win32":return None
    class FT(ctypes.Structure):
        _fields_=[("lo",ctypes.c_ulong),("hi",ctypes.c_ulong)]
        def val(self):return (self.hi<<32)|self.lo
    idle,kern,user=FT(),FT(),FT()
    try:
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle),ctypes.byref(kern),ctypes.byref(user)):return None
        current=(idle.val(),kern.val(),user.val())
        previous=CPU_LAST
        CPU_LAST=current
        if previous:
            di=current[0]-previous[0];total=(current[1]-previous[1])+(current[2]-previous[2])
            return round(max(0,min(100,100*(1-di/total))),1) if total>0 else None
    except Exception:pass
    return None

def _ram():
    if sys.platform!="win32":return {"used_mb":None,"total_mb":None}
    class Mem(ctypes.Structure):
        _fields_=[("length",ctypes.c_ulong),("load",ctypes.c_ulong),
                  ("total",ctypes.c_ulonglong),("free",ctypes.c_ulonglong),
                  ("page_total",ctypes.c_ulonglong),("page_free",ctypes.c_ulonglong),
                  ("virt_total",ctypes.c_ulonglong),("virt_free",ctypes.c_ulonglong),
                  ("extended_free",ctypes.c_ulonglong)]
    m=Mem();m.length=ctypes.sizeof(Mem)
    try:
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return {"used_mb":round((m.total-m.free)/1048576),"total_mb":round(m.total/1048576)}
    except Exception:return {"used_mb":None,"total_mb":None}

def _gpu():
    exe=shutil.which("nvidia-smi")
    if not exe:
        p=Path(os.environ.get("ProgramFiles","C:/Program Files"))/"NVIDIA Corporation"/"NVSMI"/"nvidia-smi.exe"
        if p.exists():exe=str(p)
    if not exe:return None
    try:
        s=subprocess.check_output([exe,"--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu","--format=csv,noheader,nounits"],timeout=2,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)).decode("utf-8","replace").splitlines()[0]
        a=[x.strip() for x in s.split(",")]
        return {"name":a[0],"utilization":int(a[1]),"used_mb":int(a[2]),"total_mb":int(a[3]),"temperature":int(a[4])}
    except Exception:return None

def telemetry(manager):
    statuses=manager.list()
    return {"version":"0.1.0","cpu_percent":_cpu_percent(),"ram":_ram(),"gpu":_gpu(),
            "active":[{"id":e["id"],"name":e["name"],"type":e["type"],"port":e["port"],
                       "loaded":e["loaded"],"state":e["state"],"owner":e["owner"]}
                      for e in statuses if e["state"]=="Ligado"],
            "engines_on":sum(e["state"]=="Ligado" for e in statuses),
            "models_loaded":sum(e["state"]=="Ligado" and e["loaded"] for e in statuses)}
