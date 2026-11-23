#!/usr/bin/env python3
"""Curadoria Célia V2: interface local, decisões persistentes e gates de treino.

Não sintetiza, baixa modelos, inicia trainer, troca voz ou considera
o histórico V7B5/OFICIAL_V1 automaticamente elegível para treino.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import wave
from collections import Counter
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/experimentos/datasets/celia/piper-expressivo-v1-v2"
AUDIT = DATA / "auditoria-20261119"
BENCH = ROOT / "data/experimentos/benchmarks/celia-piper-expressivo-v1/20261118"
REF = ROOT / "data/referencias-voz/oficiais-xtts-migradas/celia-oficial-v2.wav"
REF_HASH = "578ff1ec7a7f26c60be866053e8c01d1e023d7e29b44a2c0dfbd5284b6a6b6ba"
UI = ROOT / "app/frontend/curadoria-celia-v2.html"
DECISIONS = DATA / "review/decisions.jsonl"
CANDIDATES = DATA / "candidates/manifest.jsonl"
RIGHTS = DATA / "review/rights-reviewed.json"
GATE_REPORT = DATA / "review/treino-preflight.json"
TRAIN_READY = DATA / "approved"
STAGES = {"N0", "N1", "E", "S"}
STATUS = {"pending", "approved", "review", "rejected", "regenerate"}
EMOTIONS = {"unknown", "neutral", "happy", "sad", "angry", "surprised",
            "confused", "question", "teasing", "tired", "dissatisfied"}
EVENTS = {"none", "unknown", "laugh", "sigh", "gasp", "groan", "throat_clear", "whisper"}
LOCK = threading.RLock()

def load_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    items = []
    with path.open("r", encoding="utf-8") as f:
        for i, line in enumerate(f, start=1):
            if line.strip():
                try:
                    obj = json.loads(line)
                except ValueError as e:
                    raise ValueError(f"Manifest invalido {path}:{i}: {e}") from e
                if not isinstance(obj, dict):
                    raise ValueError(f"Objeto esperado {path}:{i}")
                items.append(obj)
    return items

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def atomic_json(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".tmp")
    part.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(part, path)

def current_reviews() -> dict:
    reviews = {}
    for item in load_jsonl(DECISIONS):
        key = (item.get("kind"), item.get("id"))
        reviews[key] = item
    return reviews

def all_data() -> dict:
    scripts = load_jsonl(AUDIT / "roteiros-existentes.jsonl")
    benchmarks = load_jsonl(AUDIT / "benchmark-v2-qc.jsonl")
    candidates = load_jsonl(CANDIDATES)
    for b in benchmarks:
        b["uid"] = str(b["category"]) + ":" + str(b["id"])
    return {"script": scripts, "benchmark": benchmarks, "candidate": candidates}

def lookup(data: dict) -> dict:
    result = {}
    for kind, items in data.items():
        for obj in items:
            key = str(obj.get("uid") if kind == "benchmark" else obj.get("id"))
            if not key or (kind, key) in result:
                raise ValueError(f"ID duplicado/invalido: {kind}/{key}")
            result[(kind, key)] = obj
    return result

def validate_review(obj: dict, valid: dict) -> dict:
    kind, uid = obj.get("kind"), obj.get("id")
    if kind not in ("script", "benchmark", "candidate") or not isinstance(uid, str) or (kind, uid) not in valid:
        raise ValueError("Item desconhecido")
    status = obj.get("status")
    if status not in STATUS:
        raise ValueError("Status invalido")
    notes = obj.get("notes", "")
    if not isinstance(notes, str) or len(notes) > 900:
        raise ValueError("Observacoes invalidas")
    emotion = obj.get("emotion", "unknown")
    event = obj.get("event", "unknown")
    if emotion not in EMOTIONS or event not in EVENTS:
        raise ValueError("Emocao ou evento invalido")
    ratings = obj.get("ratings", {})
    if not isinstance(ratings, dict):
        raise ValueError("Avaliacoes invalidas")
    clean_ratings = {}
    for field in ("diction", "similarity", "emotion"):
        rating = ratings.get(field)
        if rating is None or rating == "":
            clean_ratings[field] = None
        elif type(rating) is int and 1 <= rating <= 5:
            clean_ratings[field] = rating
        else:
            raise ValueError("Notas devem ser inteiros de 1 a 5")
    if kind == "script" and status == "approved":
        # Aprovação de ROTEIRO não equivale a aprovação de áudio/treino.
        clean_ratings = dict.fromkeys(clean_ratings, None)
    return {"schema": "celia.v2.review.v1", "kind": kind, "id": uid,
            "status": status, "emotion": emotion, "event": event,
            "notes": notes.strip(), "ratings": clean_ratings,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "training_approved": False}

def save_review(obj: dict, valid: dict) -> dict:
    decision = validate_review(obj, valid)
    DECISIONS.parent.mkdir(parents=True, exist_ok=True)
    with LOCK:
        with DECISIONS.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(decision, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
    return decision

def stats(data: dict, reviews: dict) -> dict:
    result = {"counts": {k: len(v) for k, v in data.items()},
              "reviewed": {}, "audited_sources_only": True,
              "training_status": "BLOCKED"}
    for kind in data:
        result["reviewed"][kind] = dict(Counter(
            entry.get("status", "pending") for (k, _), entry in reviews.items() if k == kind
        ))
    return result

def candidates_verified(data: dict, reviews: dict) -> tuple[list[dict], list[str]]:
    verified = []
    reasons = []
    for item in data["candidate"]:
        uid = str(item.get("id"))
        decision = reviews.get(("candidate", uid))
        if not decision or decision.get("status") != "approved":
            continue
        if item.get("voice_id") != "celia_v2" or item.get("reference_sha256", "").lower() != REF_HASH:
            reasons.append(f"{uid}: identidade V2 ou referencia nao demonstrada")
            continue
        if item.get("source_rights") != "verified":
            reasons.append(f"{uid}: direitos do audio nao verificados")
            continue
        if not isinstance(item.get("transcript"), str) or not item["transcript"].strip():
            reasons.append(f"{uid}: transcricao nao confirmada")
            continue
        if any(x in item["transcript"] for x in ("|", "\n", "\r", "[laugh]", "[sigh]")):
            reasons.append(f"{uid}: transcricao deve conter apenas fala real")
            continue
        if decision["ratings"].get("similarity", 0) < 4 or decision["ratings"].get("diction", 0) < 4:
            reasons.append(f"{uid}: nota de locutor/diccao insuficiente ou ausente")
            continue
        src = Path(str(item.get("wav", "")))
        try:
            resolved = src.resolve(strict=True)
            if not resolved.is_relative_to((DATA / "candidates").resolve()):
                raise ValueError("Fora de candidates")
            if sha256(resolved) != item.get("sha256", "").lower():
                raise ValueError("Hash nao coincide")
            with wave.open(str(resolved), "rb") as wav:
                if wav.getnchannels() != 1 or wav.getframerate() < 16000 or wav.getnframes() < 16000:
                    raise ValueError("Formato/duracao invalido")
                duration = wav.getnframes() / wav.getframerate()
                if duration > 20:
                    raise ValueError("Audio longo demais para piloto")
        except Exception as err:
            reasons.append(f"{uid}: WAV invalido: {err}")
            continue
        verified.append({**item, "resolved_wav": str(resolved), "duration_s": duration})
    return verified, reasons

def preflight(stage: str = "N0", *, write_report: bool = True) -> dict:
    if stage not in STAGES:
        raise ValueError("Ciclo desconhecido")
    data = all_data()
    reviews = current_reviews()
    verified, failures = candidates_verified(data, reviews)
    reasons = list(failures)
    source_license = {}
    if RIGHTS.is_file():
        try:
            source_license = json.loads(RIGHTS.read_text(encoding="utf-8"))
        except ValueError:
            reasons.append("Documento de direitos invalido")
    if source_license.get("source_rights_verified") is not True:
        reasons.append("Licenca/direitos de fontes V2 nao comprovados")
    if source_license.get("commercial_use_verified") is not True:
        reasons.append("Direito de uso comercial e destilacao nao comprovado")
    if not source_license.get("verification_document") or not source_license.get("reviewer"):
        reasons.append("Faltam documentos de origem e revisor de direitos")
    if not REF.is_file() or sha256(REF) != REF_HASH:
        reasons.append("Referencia V2 diferente da versao canonica")
    source_count = len(verified)
    hours = sum(x["duration_s"] for x in verified) / 3600
    min_count = 300 if stage in ("N0", "N1") else 30
    min_hours = 0.5 if stage in ("N0", "N1") else 0.05
    if source_count < min_count or hours < min_hours:
        reasons.append(f"Corpus insuficiente: {source_count} clipes, {hours:.2f} h; minimo {min_count} e {min_hours:.2f} h")
    if stage in ("E", "S"):
        reasons.append("Estilo/eventos ainda sem pipeline de labels e phoneme IDs validado")
    if not (BENCH / "weights/epoch=3642-val_mel=0.3319.ckpt").is_file():
        reasons.append("Checkpoint treinavel Hi-Fi 92 nao localizado")
    if source_count:
        groups = [str(item.get("split_group") or item["id"]) for item in verified]
        if len(set(groups)) < 40:
            reasons.append("Grupos distintos insuficientes para train/val/test")
        for item in verified:
            if item.get("origin_kind") == "benchmark":
                reasons.append("Vazamento benchmark/holdout no corpus")
                break
    report = {"schema": "celia.v2.training.gate.v1", "time_utc": datetime.now(timezone.utc).isoformat(),
              "stage": stage, "allowed": not reasons,
              "verified_clips": source_count, "verified_hours": round(hours, 3),
              "blockers": reasons, "rejected_approved_candidates": len(failures),
              "warning": "Aprovacao humana e direitos sao necessarios; nunca usar o historico V7B5 diretamente."}
    if write_report:
        atomic_json(GATE_REPORT, report)
    return report

def export_dataset(stage: str = "N0") -> dict:
    gate = preflight(stage)
    if not gate["allowed"]:
        raise RuntimeError("Gate bloqueado: " + "; ".join(gate["blockers"][:8]))
    data = all_data()
    selected, _ = candidates_verified(data, current_reviews())
    # Usar grupos estaveis por texto/roteiro, evitando a mesma familia em splits distintos.
    roots = {}
    for item in selected:
        roots.setdefault(str(item.get("split_group") or item["id"]), []).append(item)
    groups = sorted(roots, key=lambda x: hashlib.sha256(("celia-v2-split:"+x).encode()).hexdigest())
    val_n = max(1, round(0.1 * len(groups)))
    test_n = max(1, round(0.1 * len(groups)))
    splits = {"val": set(groups[:val_n]), "test": set(groups[val_n:val_n+test_n])}
    dest = TRAIN_READY / stage
    temp_dir = TRAIN_READY / (stage + ".building")
    if dest.exists() or temp_dir.exists():
        raise FileExistsError("Exportacao ja existe; preservada sem sobrescrever")
    temp_dir.mkdir(parents=True)
    try:
        for split in ("train", "val", "test"):
            (temp_dir / split).mkdir()
        (temp_dir / "wav").mkdir()
        outputs = {"train": [], "val": [], "test": []}
        manifest = []
        for item in selected:
            group = str(item.get("split_group") or item["id"])
            split = ("val" if group in splits["val"] else
                     "test" if group in splits["test"] else "train")
            uid = str(item["id"])
            if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", uid):
                raise ValueError("ID inseguro no manifest")
            dst = temp_dir / "wav" / (uid + ".wav")
            # Usa FFmpeg com resampling de alta qualidade, sem alterar os masters.
            process = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
                                       "-i", item["resolved_wav"], "-ac", "1", "-ar", "22050",
                                       "-c:a", "pcm_s16le", str(dst)], capture_output=True, text=True, timeout=60)
            if process.returncode:
                raise RuntimeError(f"FFmpeg {uid}: {process.stderr[:300]}")
            with wave.open(str(dst), "rb") as wav:
                assert wav.getnchannels() == 1 and wav.getframerate() == 22050
            outputs[split].append(f"{uid}.wav|{item['transcript'].strip()}")
            manifest.append({"id": uid, "split": split, "sha256": sha256(dst),
                             "source_sha256": item["sha256"], "text": item["transcript"].strip(),
                             "group": group, "emotion": item.get("emotion")})
        for split, rows in outputs.items():
            (temp_dir / split / "metadata.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
        atomic_json(temp_dir / "export-manifest.json", {"stage": stage, "items": manifest,
                    "source_gate": gate, "audio_dir": str(dest / "wav")})
        os.replace(temp_dir, dest)
        return {"export": str(dest), "splits": {k: len(v) for k, v in outputs.items()}}
    except Exception:
        # Não apagar uma exportacao parcial sem revisao humana.
        raise

class ReviewHTTP(BaseHTTPRequestHandler):
    server_version = "CeliaReview/1.0"
    def log_message(self, fmt, *args):
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))
    def reply(self, value: dict, code=200):
        raw = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        route = parsed.path
        if route == "/":
            raw = UI.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if route == "/api/state":
            with LOCK:
                d = all_data()
                r = current_reviews()
                self.reply({"summary": stats(d, r), "preflight": preflight("N0", write_report=False),
                            "v2_reference": "/media/reference"})
            return
        if route == "/api/items":
            args = urllib.parse.parse_qs(parsed.query)
            kind = args.get("kind", ["script"])[0]
            if kind not in ("script", "benchmark", "candidate"):
                self.reply({"error": "kind invalido"}, 400)
                return
            try:
                offset = min(max(int(args.get("offset", ["0"])[0]), 0), 100000)
                limit = min(max(int(args.get("limit", ["25"])[0]), 1), 80)
            except ValueError:
                self.reply({"error": "pagina invalida"}, 400)
                return
            search = args.get("q", [""])[0].casefold()[:180]
            status = args.get("status", ["all"])[0]
            with LOCK:
                candidates = all_data()[kind]
                reviews = current_reviews()
                result = []
                for item in candidates:
                    uid = str(item.get("uid") if kind == "benchmark" else item.get("id"))
                    review = reviews.get((kind, uid))
                    current = review["status"] if review else "pending"
                    if status != "all" and status != current:
                        continue
                    visible_text = item.get("text_original") if kind == "script" else item.get("text") or item.get("transcript") or ""
                    if search and search not in str(visible_text).casefold() and search not in uid.casefold():
                        continue
                    result.append({"id": uid, "kind": kind, "text": visible_text,
                        "source_profiles": item.get("source_profiles", []),
                        "flags": item.get("provisional_flags", []),
                        "prosody": item.get("prosody_hint", item.get("category", "unknown")),
                        "asr_wer": item.get("wer"), "asr_cer": item.get("cer"),
                        "emotion_intended": item.get("emotion_intended"),
                        "review": review, "has_audio": kind in ("benchmark", "candidate"),
                        "audio_url": "/media/" + kind + "/" + urllib.parse.quote(uid) if kind != "script" else None,
                        "benchmark_reserved": kind == "benchmark"})
                self.reply({"kind": kind, "total": len(result), "offset": offset, "limit": limit,
                            "items": result[offset:offset+limit]})
            return
        if route.startswith("/media/"):
            parts = route.split("/")
            with LOCK:
                if route == "/media/reference":
                    file = REF
                elif len(parts) == 4:
                    kind, uid = parts[2], urllib.parse.unquote(parts[3])
                    obj = lookup(all_data()).get((kind, uid))
                    file = Path(obj.get("wav", "")) if obj and kind in ("benchmark", "candidate") else None
                    if file and kind == "candidate":
                        if not file.resolve().is_relative_to((DATA / "candidates").resolve()):
                            file = None
                else:
                    file = None
            if not file or not file.is_file() or file.suffix.lower() != ".wav":
                self.send_error(404, "Audio nao encontrado")
                return
            # Streaming limitado: arquivos curtos de WAV locais, sem path remoto arbitrario.
            raw = file.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Accept-Ranges", "none")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        self.send_error(404)
    def do_POST(self):
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path != "/api/review":
            self.send_error(404)
            return
        origin = self.headers.get("Origin", "")
        allowed_origin = {"http://127.0.0.1:" + str(self.server.server_port),
                          "http://localhost:" + str(self.server.server_port)}
        if origin and origin not in allowed_origin:
            self.reply({"error": "origin bloqueada"}, 403)
            return
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            self.reply({"error": "esperado JSON"}, 415)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 2 or length > 10000:
                raise ValueError("Corpo fora do limite")
            obj = json.loads(self.rfile.read(length))
            if not isinstance(obj, dict):
                raise ValueError("Corpo esperado objeto")
            with LOCK:
                item = save_review(obj, lookup(all_data()))
            self.reply({"ok": True, "decision": item})
        except (ValueError, KeyError, json.JSONDecodeError) as err:
            self.reply({"error": str(err)}, 400)

def serve(host="127.0.0.1", port=18766):
    if host != "127.0.0.1":
        raise ValueError("A interface deve ficar restrita a 127.0.0.1")
    if not UI.is_file() or not (AUDIT / "summary.json").is_file():
        raise FileNotFoundError("UI ou auditoria nao existe")
    with ThreadingHTTPServer((host, port), ReviewHTTP) as server:
        print(f"CELIA_V2_REVIEW http://{host}:{port}/", flush=True)
        server.serve_forever(poll_interval=0.5)

def main():
    p = argparse.ArgumentParser(description="Curadoria Célia V2")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=18766)
    f = sub.add_parser("preflight")
    f.add_argument("--stage", choices=sorted(STAGES), default="N0")
    e = sub.add_parser("export")
    e.add_argument("--stage", choices=sorted(STAGES), default="N0")
    sub.add_parser("status")
    args = p.parse_args()
    if args.command == "serve":
        serve(port=args.port)
    elif args.command == "preflight":
        result = preflight(args.stage)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(0 if result["allowed"] else 2)
    elif args.command == "export":
        print(json.dumps(export_dataset(args.stage), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(stats(all_data(), current_reviews()), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
