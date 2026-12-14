"""Central IA local web API (Python stdlib; model-free boot)."""
from __future__ import annotations
import datetime as dt
import hashlib
import http.server
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import shutil
import sys
import threading
import traceback
import time
import urllib.error
import urllib.request
import urllib.parse
import uuid
from pathlib import Path
from runtime import ROOT, DATA, FRONT, VOICE, OMNI, BENCHMARKS, EngineManager, telemetry

from production_profiles import CHANNEL_FAVORITES, reference

APP_PORT=int(os.environ.get("CENTRAL_IA_PORT","8877"))
HOST="127.0.0.1"
LOCAL_BENCHMARKS=DATA/"experimentos"/"benchmarks"
MANAGER=EngineManager()
TOKEN_FILE=DATA/"agent-token.local"
if not TOKEN_FILE.exists():
    TOKEN_FILE.write_text(secrets.token_urlsafe(40),encoding="utf-8")
TOKEN=TOKEN_FILE.read_text(encoding="utf-8").strip()
FORGE_REFS=DATA/"referencias-voz"/"oficiais-xtts-migradas"  # acervo independente do motor aposentado
FUSED=FORGE_REFS/"fused_embeddings"
FORGE_MIXES = FORGE_REFS / "fus�o"
LOCAL_REFS=DATA/"referencias-voz"
FAVORITES_FILE = DATA / "voice-favorites.json"
LOCAL_FUSIONS=DATA/"experimentos"/"fusoes"
DATASETS=DATA/"experimentos"/"datasets"
lock=threading.RLock()

def inside(path,root):
    try:return Path(path).resolve().is_relative_to(Path(root).resolve())
    except (OSError,ValueError):return False
def to_path(raw):
    if not isinstance(raw,str) or len(raw)>3000:raise ValueError("Caminho inválido")
    return Path(raw).resolve()
def current():
    return dt.datetime.now(dt.timezone.utc).isoformat()
def digest(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()
def slug(text):
    text=re.sub(r"[^a-zA-Z0-9_\-]+","-",str(text).strip()).strip("-_")
    if not text or len(text)>80:raise ValueError("Nome deve ter entre 1 e 80 caracteres válidos")
    return text
def safe_copy(src,dest):
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists():
        if digest(src)==digest(dest):return dest
        dest=dest.with_name(dest.stem+"-"+digest(src)[:8]+dest.suffix)
    shutil.copy2(src,dest)
    if digest(src)!=digest(dest):
        raise ValueError("Integridade da cópia não conferiu")
    return dest

def valid_ref(p):
    p = p.resolve() if isinstance(p,Path) else to_path(p)
    if p.suffix.lower() not in {".wav",".flac",".mp3",".ogg"} or not p.is_file():return False
    return inside(p,FORGE_REFS) or inside(p,OMNI/"references") or inside(p,LOCAL_REFS)

def saved_favorites():
    if not FAVORITES_FILE.exists():
        return set()
    return set(json.loads(FAVORITES_FILE.read_text(encoding="utf-8")))


def mark_favorite(path):
    p = to_path(path)
    if not valid_ref(p):
        raise ValueError("Escolha uma referência conhecida")
    with lock:
        favorites = saved_favorites()
        favorites.add(str(p).lower())
        temporary = FAVORITES_FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(sorted(favorites), ensure_ascii=False), encoding="utf-8")
        temporary.replace(FAVORITES_FILE)
    return {"path": str(p), "favorite": True}


def refs():
    out=[]
    saved = saved_favorites()
    profiles = {}
    for (channel, language), label in CHANNEL_FAVORITES.items():
        try:
            wav, _, _ = reference(channel, language)
            profiles.setdefault(str(wav.resolve()).lower(), []).append(label)
        except (ImportError, OSError, ValueError, sqlite3.Error) as error:
            print(f"Voz de produção indisponível ({label}): {error}", file=sys.stderr)
    folders=[(FORGE_REFS,"Voice Forge"),(OMNI/"references","OmniVoice"),(LOCAL_REFS,"Central"),(LOCAL_REFS/"favoritos","Favoritos")]
    seen=set()
    for folder,label in folders:
        if not folder.is_dir():continue
        for f in folder.glob("*"):
            if not f.is_file() or f.suffix.lower() not in {".wav",".flac",".mp3",".ogg"}:continue
            key=str(f.resolve()).lower()
            if key in seen:continue
            seen.add(key)
            out.append({"name":f.stem,"path":str(f.resolve()),"source":label,
                        "favorite":inside(f,LOCAL_REFS/"favoritos") or key in profiles or key in saved,
                        "profiles":profiles.get(key, []),
                        "size":f.stat().st_size})
    return sorted(out,key=lambda x:(not x["favorite"],x["name"].lower()))

def ref_copy(path,favorite=False):
    p=to_path(path)
    if not valid_ref(p):
        raise ValueError("Origem não autorizada; escolha uma referência conhecida")
    target=LOCAL_REFS/("favoritos" if favorite else "")/p.name
    with lock: result=safe_copy(p,target)
    return {"path":str(result),"favorite":favorite,"verified":True}

def fusion_path(path):
    p=to_path(path)
    if not p.is_file() or p.suffix.lower() not in {".pkl",".wav",".mp3",".flac"}:return False
    return any(inside(p,root) for root in (FUSED,FORGE_MIXES,LOCAL_FUSIONS))

def fusions():
    out=[]
    for folder,label in [(FUSED,"Voice Forge"),(FORGE_MIXES,"Fusões salvas"),(LOCAL_FUSIONS,"")]:
        if not folder.is_dir():continue
        paths=folder.glob("*") if label else folder.rglob("*")
        for p in paths:
            if not p.is_file() or not fusion_path(str(p)):continue
            batch=label if label else (p.relative_to(folder).parts[0] if len(p.relative_to(folder).parts)>1 else "Sem lote")
            out.append({"name":p.stem,"path":str(p.resolve()),"batch":batch,
                        "kind":p.suffix.lower().lstrip("."),"size":p.stat().st_size})
    return sorted(out,key=lambda x:(x["batch"],x["name"]))

def quarantine_fusions(paths,confirmation):
    if confirmation!="APAGAR":raise ValueError("Confirmação explícita necessária")
    if MANAGER.status("xtts")["state"]=="Ligado":
        raise ValueError("Desligue o XTTS antes de arquivar fusões em uso")
    if not isinstance(paths,list) or not paths or len(paths)>2000:raise ValueError("Seleção inválida")
    unique=list(dict.fromkeys(paths))
    candidates=[]
    for raw in unique:
        p=to_path(raw)
        if not fusion_path(str(p)):raise ValueError("Arquivo não autorizado: "+str(p))
        candidates.append(p)
    folder=DATA/"quarentena"/"fusoes"/(dt.datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:6])
    folder.mkdir(parents=True,exist_ok=False)
    moved=[]
    with lock:
        for p in candidates:
            target=folder/(f"{len(moved):04d}-"+p.name)
            try:
                oldhash=digest(p)
                shutil.move(str(p),str(target))
                if digest(target)!=oldhash:raise RuntimeError("Falha na verificação do arquivo arquivado")
                moved.append({"from":str(p),"to":str(target),"sha256":oldhash})
            except Exception as exc:
                (folder/"MANIFESTO.json").write_text(json.dumps({"items":moved,"error":str(exc)},ensure_ascii=False,indent=2),encoding="utf-8")
                raise
        (folder/"MANIFESTO.json").write_text(json.dumps({"at":current(),"action":"quarentena reversivel","items":moved},ensure_ascii=False,indent=2),encoding="utf-8")
    return {"moved":len(moved),"quarantine":str(folder),"restorable":True}

def datasets():
    out=[]
    if not DATASETS.exists():return out
    for meta in DATASETS.glob("*/*/dataset.json"):
        try:
            d=json.loads(meta.read_text(encoding="utf-8"))
            d["path"]=str(meta.parent)
            d["files"]=len([x for x in meta.parent.iterdir() if x.suffix.lower() in {".wav",".flac",".mp3",".ogg"}])
            out.append(d)
        except Exception:continue
    return sorted(out,key=lambda d:d.get("created_at",""),reverse=True)

def new_dataset(payload):
    subject=slug(payload.get("subject",""))
    batch=slug(payload.get("batch",""))
    folder=DATASETS/subject/batch
    if folder.exists():raise ValueError("Já existe um dataset com esse nome; escolha outro lote")
    with lock:
        folder.mkdir(parents=True,exist_ok=False)
        data={"id":subject+"/"+batch,"subject":subject,"batch":batch,
              "purpose":str(payload.get("purpose",""))[:200],"created_at":current(),
              "status":"Aguardando arquivos e validação"}
        (folder/"dataset.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    return data

def add_dataset_audio(payload):
    identifier=str(payload.get("id",""))
    if "/" not in identifier:raise ValueError("Dataset inválido")
    sub,batch=identifier.split("/",1)
    if slug(sub)!=sub or slug(batch)!=batch:raise ValueError("Identificador inválido")
    folder=DATASETS/sub/batch
    if not (folder/"dataset.json").is_file():raise ValueError("Dataset não encontrado")
    p=to_path(payload.get("source",""))
    if not valid_ref(p):raise ValueError("Importe uma referência conhecida (não arquivos arbitrários)")
    if p.stat().st_size>200*1024*1024:raise ValueError("Arquivo maior que 200 MiB: faça pré-processamento antes")
    result=safe_copy(p,folder/p.name)
    return {"path":str(result),"sha256":digest(result),"verified":True}

def training_status():
    source=OMNI/"source"
    train=source/"omnivoice"/"cli"/"train.py"
    venvs=[OMNI/".venv"/"Scripts"/"python.exe",source/".venv"/"Scripts"/"python.exe"]
    env=next((str(x) for x in venvs if x.is_file()),None)
    return {"tts_urgent":True,"omni_training_source":train.is_file(),"training_docs":(source/"docs"/"training.md").is_file(),
            "python_environment":env,"ready":bool(env and train.is_file()),
            "state":"Preparação: treinamento não foi iniciado",
            "note":"Scripts encontrados. Antes de treinar, validar instalação, dataset alinhado, LoRA, GPU e checkpoints."}

def prepare_training(payload):
    if payload.get("engine") not in ("omni",):raise ValueError("Nesta fase só OmniVoice possui receitas de treino mapeadas")
    identifier=str(payload.get("dataset",""))
    allowed={d["id"]:d for d in datasets()}
    if identifier not in allowed:raise ValueError("Dataset não cadastrado")
    if allowed[identifier]["files"]==0:raise ValueError("Adicione áudios ao dataset antes de preparar treinamento")
    jobid=uuid.uuid4().hex[:12]
    folder=DATA/"experimentos"/"treinamentos"/jobid
    folder.mkdir(parents=True,exist_ok=False)
    recipe={"id":jobid,"engine":"omni","dataset":identifier,"created_at":current(),
            "status":"Preparado, não iniciado","training_status":training_status(),
            "dataset_path":allowed[identifier]["path"],"needs":["transcrições alinhadas","data_config JSON compatível","ambiente accelerate","revisão parâmetros","teste de VRAM"]}
    (folder/"job.json").write_text(json.dumps(recipe,ensure_ascii=False,indent=2),encoding="utf-8")
    return recipe

def training_jobs():
    jobs=[]
    for f in (DATA/"experimentos"/"treinamentos").glob("*/job.json"):
        try:jobs.append(json.loads(f.read_text(encoding="utf-8")))
        except Exception:pass
    return sorted(jobs,key=lambda j:j.get("created_at",""),reverse=True)

def benchmarks():
    found=[]
    if not BENCHMARKS.exists():return found
    for root,dirs,names in os.walk(BENCHMARKS):
        dirs[:]=[d for d in dirs if d not in {".git",".venv","__pycache__","node_modules",".backups","_quarantine"}]
        for name in names:
            if not name.lower().endswith(".html"):continue
            p=Path(root)/name
            if p.stat().st_size>5*1024*1024:continue
            category="TTS" if "tts" in str(p).lower() or "voz" in str(p).lower() else ("ASR" if "asr" in str(p).lower() else "LLM")
            found.append({"name":p.stem.replace("-"," "),"category":category,"path":str(p.resolve()),
                          "date":dt.datetime.fromtimestamp(p.stat().st_mtime).strftime("%d/%m/%Y"),"size":p.stat().st_size,"modified_at":p.stat().st_mtime})
    # Also index reports generated within Central IA, not only the external archive.
    current=LOCAL_BENCHMARKS/"celia-piper-expressivo-v1"/"20261118"/"comparacao.html"
    if current.is_file():
        found.append({"name":"Célia Piper Expressivo V1 — comparação atualizada 5K e 10K",
                      "category":"TTS","path":str(current.resolve()),
                      "url":"/api/benchmarks/local/celia-piper-expressivo-v1/20261118/comparacao.html",
                      "date":dt.datetime.fromtimestamp(current.stat().st_mtime).strftime("%d/%m/%Y"),
                      "size":current.stat().st_size,"modified_at":current.stat().st_mtime})
    return sorted(found,key=lambda f:(-f["modified_at"],f["name"].casefold()))[:400]

def celia_dataset_progress():
    """Read-only snapshot of the active Célia 2,000-clip corpus build."""
    path=(DATA/"experimentos"/"datasets"/"celia"/"piper-expressivo-v1-v2"/
          "auto-omni"/"corpus-2000-duplo-wer"/"estado.json")
    if not path.is_file():
        return {"available":False,"message":"Estado do lote ainda não encontrado."}
    try:
        state=json.loads(path.read_text(encoding="utf-8"))
        return {"available":True,"target":state.get("target",2000),
                "attempted":state.get("attempted",0),"selected":state.get("selected",0),
                "qualified_total":state.get("qualified_total",0),
                "status":state.get("status","unknown"),
                "detail":state.get("detail"),"updated_at":state.get("updated_at"),
                "by_class":state.get("by_class",{}),
                "quotas":state.get("quotas",{}),
                "wer_tagarela":state.get("wer_tagarela"),
                "wer_whisper":state.get("wer_whisper"),
                "wer_cross":state.get("wer_cross"),
                "xtts_minimum_exclusive":state.get("xtts_minimum_exclusive")}
    except (OSError,json.JSONDecodeError):
        return {"available":False,"message":"Não foi possível ler o estado do lote."}

def latest_backup():
    folder=Path.home()/"Downloads"/"BACKUP-CENTRAL-IA-PRE-MIGRACAO"
    if not folder.exists():return None
    candidates=sorted(folder.glob("*/MANIFESTO-BACKUP.json"),reverse=True)
    if not candidates:return None
    try:
        d=json.loads(candidates[0].read_text(encoding="utf-8"))
        return {"created_at":d["created_at"],"destination":d["destination"],
                "verified_files":d["verified_files"],"source_files":d["source_files"],
                "bytes":d["bytes"],"errors":len(d["errors"]),
                "celia_v2_confirmed":False}
    except Exception:return None

def synthesize(body):
    body = dict(body)
    if body.get('channel') in {'celia', 'celia-serie'}:
        # 09/12/2026: voz oficial = receita Shorts V1 (sem fusão blondie; ver config/voz-oficial-celia.json)
        body.pop('fusion_pair', None); body.pop('fusion_alpha', None)
        body.pop('seed', None)
    text = body.get("text")
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 1500:
        raise ValueError("Informe uma fala de até 1500 caracteres.")
    with MANAGER.lock:
        status = MANAGER.status("omni")
        if status["state"] == "Desligado":
            status = MANAGER.start("omni")
        if status["owner"] != "central":
            raise ValueError("A porta do OmniVoice está ocupada por um serviço externo.")
    for attempt in range(90):
        health = status.get("health") or {}
        if health.get("worker_state") == "ERROR":
            raise ValueError("OmniVoice falhou no aquecimento; consulte o estado do motor.")
        if status["state"] == "Ligado" and (not health.get("lifecycle_version") or health.get("ready") is True):
            break
        if status["state"] not in {"Iniciando", "Ligado"}:
            raise ValueError("O OmniVoice parou. Consulte o log em Configurações.")
        time.sleep(1)
        status = MANAGER.status("omni")
    else:
        raise ValueError("O OmniVoice não respondeu durante a inicialização.")
    req = urllib.request.Request(f"http://127.0.0.1:{status['port']}/speech",
        data=json.dumps(body).encode(), headers={"Content-Type":"application/json","X-Worker-Key":MANAGER.worker_key})
    try:
        with urllib.request.urlopen(req,timeout=360) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise ValueError(str(json.load(error).get("detail","Falha de síntese"))) from error

TOOLS=[
 {"name":"generate_speech","description":"Gerar WAV local com OmniVoice e perfil do canal","inputSchema":{"type":"object","properties":{"channel":{"type":"string"},"language":{"type":"string"},"text":{"type":"string","maxLength":1500}},"required":["channel","language","text"]}},
 {"name":"list_engines","description":"Listar motores, portas e estado real","inputSchema":{"type":"object","properties":{}}},
 {"name":"get_status","description":"Consultar estado de um motor","inputSchema":{"type":"object","properties":{"engine":{"type":"string"}},"required":["engine"]}},
 {"name":"start_engine","description":"Iniciar motor configurado e devolver estado/porta","inputSchema":{"type":"object","properties":{"engine":{"type":"string"}},"required":["engine"]}},
 {"name":"stop_engine","description":"Desligar apenas motor iniciado pela Central","inputSchema":{"type":"object","properties":{"engine":{"type":"string"}},"required":["engine"]}},
 {"name":"get_endpoint","description":"URL de um serviço registrado","inputSchema":{"type":"object","properties":{"engine":{"type":"string"}},"required":["engine"]}},
 {"name":"list_references","description":"Listar referências de voz","inputSchema":{"type":"object","properties":{}}},
 {"name":"list_datasets","description":"Listar datasets por IA/pessoa e lote","inputSchema":{"type":"object","properties":{}}},
]
def call_tool(name,args):
    if name=="generate_speech":return synthesize(args)
    eid=args.get("engine")
    if name=="list_engines":return MANAGER.list()
    if name=="get_status":return MANAGER.status(eid)
    if name=="start_engine":return MANAGER.start(eid)
    if name=="stop_engine":return MANAGER.stop(eid)
    if name=="get_endpoint":
        st=MANAGER.status(eid)
        return {"url":f"http://127.0.0.1:{st['port']}","ready":st["state"]=="Ligado","owner":st["owner"]}
    if name=="list_references":return refs()
    if name=="list_datasets":return datasets()
    raise ValueError("Ferramenta não cadastrada")
def rpc(body):
    method=body.get("method")
    request_id=body.get("id")
    if method=="notifications/initialized":return None
    if method=="initialize":
        val={"protocolVersion":"2025-03-26","capabilities":{"tools":{"listChanged":False}},
             "serverInfo":{"name":"central-ia","version":"0.1.0"}}
    elif method=="ping":val={}
    elif method=="tools/list":val={"tools":TOOLS}
    elif method=="tools/call":
        params=body.get("params") or {}
        try:
            result=call_tool(params.get("name"),params.get("arguments") or {})
            val={"content":[{"type":"text","text":json.dumps(result,ensure_ascii=False,default=str)}],"isError":False}
        except Exception as exc:val={"content":[{"type":"text","text":str(exc)}],"isError":True}
    else:
        return {"jsonrpc":"2.0","id":request_id,"error":{"code":-32601,"message":"Método não suportado"}}
    return {"jsonrpc":"2.0","id":request_id,"result":val}

class Handler(http.server.BaseHTTPRequestHandler):
    server_version="CentralIA/0.1"
    def log_message(self,fmt,*args):
        print("[%s] %s"%(self.log_date_time_string(),fmt%args))
    def ok_host(self):
        host=self.headers.get("Host","").split(":")[0].lower()
        return host in {"localhost","127.0.0.1"}
    def check_auth(self):
        auth=self.headers.get("Authorization","")
        if secrets.compare_digest(auth,"Bearer "+TOKEN):return True
        origin=self.headers.get("Origin","")
        expect=f"http://{self.headers.get('Host','')}"
        if origin and origin!=expect:return False
        return self.headers.get("X-Central-UI")=="1" and self.ok_host()
    def response(self,obj,status=200):
        raw=json.dumps(obj,ensure_ascii=False,default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Length",str(len(raw)))
        self.end_headers();self.wfile.write(raw)
    def payload(self):
        if not self.headers.get("Content-Type","").lower().startswith("application/json"):
            raise ValueError("Envie JSON (Content-Type: application/json)")
        size=int(self.headers.get("Content-Length","0"))
        if size<1 or size>65536:raise ValueError("Payload vazio ou grande demais")
        body=json.loads(self.rfile.read(size))
        if not isinstance(body,dict):raise ValueError("JSON objeto esperado")
        return body
    def file(self,p,ctype=None,sandbox=False):
        p=Path(p)
        if not p.is_file():return self.response({"error":"Arquivo não encontrado"},404)
        blob=p.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type",ctype or mimetypes.guess_type(p.name)[0] or "application/octet-stream")
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        if sandbox:self.send_header("Content-Security-Policy","sandbox allow-scripts; default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data: blob:; media-src 'self' data: blob:; font-src data:;")
        self.send_header("Content-Length",str(len(blob)));self.end_headers();self.wfile.write(blob)
    def audio_file(self, path):
        if not path.is_file():
            return self.response({"error":"Áudio não encontrado"},404)
        with path.open("rb") as source:
            size = os.fstat(source.fileno()).st_size
            start, end = 0, size-1
            header = self.headers.get("Range")
            if header:
                match = re.fullmatch(r"bytes=(\d*)-(\d*)", header)
                if match and any(match.groups()):
                    first, last = match.groups()
                    if first:
                        start = int(first)
                        end = min(int(last),end) if last else end
                    else:
                        start = max(0,size-int(last))
                else:
                    start = size
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range",f"bytes */{size}")
                    self.end_headers()
                    return
            self.send_response(206 if header else 200)
            if header:
                self.send_header("Content-Range",f"bytes {start}-{end}/{size}")
            self.send_header("Accept-Ranges","bytes")
            self.send_header("Content-Type",mimetypes.guess_type(path.name)[0] or "audio/wav")
            self.send_header("Content-Length",str(end-start+1))
            self.end_headers()
            source.seek(start)
            remaining = end-start+1
            try:
                while remaining:
                    chunk = source.read(min(remaining,65536))
                    if not chunk:
                        return
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
                return

    def do_GET(self):
        if not self.ok_host():return self.response({"error":"Host não permitido"},403)
        uri=urllib.parse.urlsplit(self.path)
        path=uri.path
        query=urllib.parse.parse_qs(uri.query)
        try:
            audio=re.fullmatch(r"/api/saidas/([a-f0-9]{32}\.wav)",path)
            if audio:return self.audio_file(DATA/"saidas"/audio.group(1))
            if path=="/api/health":return self.response({"status":"ok","version":"0.1.0","model_boot":"disabled"})
            if path=="/api/telemetry":return self.response(telemetry(MANAGER))
            if path=="/api/engines":return self.response(MANAGER.list())
            m=re.fullmatch(r"/api/engines/([a-z0-9-]+)/logs",path)
            if m:return self.response({"log":MANAGER.logs(m.group(1))})
            if path=="/api/voices":return self.response(refs())
            if path=="/api/fusions":return self.response(fusions())
            if path=="/api/datasets":return self.response(datasets())
            if path=="/api/training":return self.response({"status":training_status(),"jobs":training_jobs()})
            if path=="/api/benchmarks":return self.response(benchmarks())
            if path=="/api/celia-dataset-progress":return self.response(celia_dataset_progress())
            if path=="/api/backup":return self.response(latest_backup())
            if path=="/api/access":
                if not self.check_auth():return self.response({"error":"Não autorizado"},403)
                return self.response({"token":TOKEN,"mcp":f"http://127.0.0.1:{APP_PORT}/mcp"})
            if path=="/api/audio":
                raw=query.get("path",[""])[0];p=to_path(raw)
                if not valid_ref(p) and not (p.suffix.lower() in {".wav",".mp3",".flac"} and fusion_path(raw)):
                    return self.response({"error":"Áudio não autorizado"},403)
                return self.audio_file(p)
            if path=="/api/benchmarks/view":
                p=to_path(query.get("path",[""])[0])
                if not inside(p,BENCHMARKS) or p.suffix.lower()!=".html":return self.response({"error":"Relatório não autorizado"},403)
                return self.file(p,"text/html; charset=utf-8",sandbox=True)
            # Read-only benchmark resources served within the Central IA interface.
            # Relative audio/JSON URLs in the report resolve under this prefix.
            if path.startswith("/api/benchmarks/local/"):
                relative=urllib.parse.unquote(path[len("/api/benchmarks/local/"):])
                p=(LOCAL_BENCHMARKS/relative).resolve()
                allowed={".html",".wav",".mp3",".flac",".json",".css",".png",".svg"}
                if not inside(p,LOCAL_BENCHMARKS) or p.suffix.lower() not in allowed:
                    return self.response({"error":"Arquivo de benchmark não autorizado"},403)
                return self.file(p,sandbox=p.suffix.lower()==".html")
            if path=="/" or path=="/index.html":return self.file(FRONT/"index.html","text/html; charset=utf-8")
            if path.startswith("/assets/"):
                p=(FRONT/path.lstrip("/")).resolve()
                if not inside(p,FRONT/"assets"):return self.response({"error":"Rota inválida"},403)
                return self.file(p)
            return self.response({"error":"Rota não encontrada"},404)
        except (KeyError,ValueError) as e:return self.response({"error":str(e)},400)
        except Exception as e:return self.response({"error":str(e)},500)
    def do_POST(self):
        if not self.ok_host():return self.response({"error":"Host não permitido"},403)
        if not self.check_auth():return self.response({"error":"Não autorizado"},403)
        path=urllib.parse.urlsplit(self.path).path
        try:
            body=self.payload()
            if path=="/api/speech":return self.response(synthesize(body),201)
            if path=="/mcp":
                result=rpc(body)
                if result is None:
                    self.send_response(202);self.send_header("Content-Length","0");self.end_headers();return
                return self.response(result)
            m=re.fullmatch(r"/api/engines/([a-z0-9-]+)/(start|stop|config)",path)
            if m:
                id,op=m.groups()
                if op=="start":result=MANAGER.start(id)
                elif op=="stop":result=MANAGER.stop(id)
                else:result=MANAGER.update(id,body)
                return self.response(result)
            if path=="/api/voices/favorite":return self.response(mark_favorite(body.get("path")))
            if path=="/api/voices/copy":return self.response(ref_copy(body.get("path"),bool(body.get("favorite"))),201)
            if path=="/api/fusions/remove":return self.response(quarantine_fusions(body.get("paths"),body.get("confirm")))
            if path=="/api/fusions/approve":
                p=to_path(body.get("path"))
                if not fusion_path(str(p)):raise ValueError("Fusão inválida")
                if p.suffix.lower()!=".wav":raise ValueError("O embedding .pkl não é uma referência WAV. Gere/exporte áudio antes da aprovação.")
                target=LOCAL_REFS/("favoritos" if body.get("favorite") else "")/p.name
                return self.response({"path":str(safe_copy(p,target)),"verified":True},201)
            if path=="/api/datasets":return self.response(new_dataset(body),201)
            if path=="/api/datasets/import":return self.response(add_dataset_audio(body),201)
            if path=="/api/training/prepare":return self.response(prepare_training(body),201)
            return self.response({"error":"Rota não encontrada"},404)
        except (KeyError,ValueError) as e:return self.response({"error":str(e)},400)
        except Exception as e:
            traceback.print_exc()
            return self.response({"error":str(e)},500)

def main():
    http.server.ThreadingHTTPServer.allow_reuse_address=True
    server=http.server.ThreadingHTTPServer((HOST,APP_PORT),Handler)
    print(f"Central IA v0.1.0: http://{HOST}:{APP_PORT} (nenhum modelo carregado)",flush=True)
    try:server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=="__main__":main()
