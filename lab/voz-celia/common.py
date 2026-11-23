"""Utilidades do laboratório de voz da Célia (fora da produção).

Nada aqui escreve em data/experimentos/datasets/ nem em motores/. Saídas ficam em lab/voz-celia/.
"""
from __future__ import annotations
import hashlib, json, sys
from datetime import datetime, timezone
from pathlib import Path

LAB = Path(__file__).resolve().parent
ROOT = LAB.parents[1]
REG = LAB / "registro"
REF = ROOT / "data/referencias-voz/oficiais-xtts-migradas/celia-oficial-v2.wav"
REF_SHA = "578ff1ec7a7f26c60be866053e8c01d1e023d7e29b44a2c0dfbd5284b6a6b6ba"
REF_TEXT = ("Eu percebi uma coisa curiosa enquanto estava observando aquilo. Todo mundo parecia preocupado com o mesmo "
            "problema, mas ninguém estava prestando atenção no que causou tudo isso. Às vezes a resposta está justamente no começo.")
MODEL = ROOT / "motores/omnivoicev2/models"
MODEL_SHA = "730839316de585f4c8298ec0e1712efc10fb19c6fa4e36eb741cb8d51ebcf6aa"  # production_voice.py (official-v1)
BENCH18 = ROOT / "data/experimentos/benchmarks/celia-piper-expressivo-v1/20261118"
ACCEL = ROOT / "app/frontend/assets/benchmarks/celia-voice-lab/omni-accel"
ACCEL_JSON = ROOT / "data/experimentos/benchmarks/celia-piper-expressivo-v1/20261122-omni-aceleracao/results.json"
sys.path.insert(0, str(ROOT / "scripts"))


def utc():
    return datetime.now(timezone.utc).isoformat()


def sha256(path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def sha_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def append(path: Path, obj: dict):
    """JSONL append-only (uma linha por registro)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n"
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(line)


def read_jsonl(path):
    if not Path(path).is_file():
        return []
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def load_bateria(oculto: bool = False, motivo: str = ""):
    """Ajuste sempre; o oculto só com oculto=True e motivo, e a abertura é registrada."""
    a = json.loads((LAB / "bateria.json").read_text(encoding="utf-8"))
    items = [dict(i, set="ajuste") for i in a["ajuste"]]
    if oculto:
        if not motivo:
            raise ValueError("Abrir o conjunto oculto exige um motivo")
        o = json.loads((LAB / "bateria-oculta.json").read_text(encoding="utf-8"))
        items += [dict(i, set="oculto") for i in o["oculto"]]
        append(REG / "aberturas-oculto.jsonl", {"ts": utc(), "motivo": motivo})
    return items


def bateria_hashes():
    return {n: sha256(LAB / n) for n in ("bateria.json", "bateria-oculta.json")}
