"""Confere o acervo de referências fora do motor XTTS e escreve manifesto SHA-256."""
from __future__ import annotations
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "motores" / "coqui-tts-server" / "reference_voices"
TARGET = ROOT / "data" / "referencias-voz" / "oficiais-xtts-migradas"
MANIFEST = ROOT / "data" / "referencias-voz" / "migracao-xtts-referencias-20261122.json"

def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024*1024), b""):
            digest.update(block)
    return digest.hexdigest()

def main():
    if not SOURCE.is_dir() or not TARGET.is_dir():
        raise SystemExit("ERROR: referências de origem ou destino indisponíveis")
    records = []
    for source in sorted(path for path in SOURCE.rglob("*") if path.is_file()):
        relative = source.relative_to(SOURCE)
        dest = TARGET / relative
        if not dest.is_file() or source.stat().st_size != dest.stat().st_size:
            raise SystemExit("ERROR: tamanho ou arquivo divergente: " + str(relative))
        source_hash, dest_hash = sha256(source), sha256(dest)
        if source_hash != dest_hash:
            raise SystemExit("ERROR: hash divergente: " + str(relative))
        records.append({"path":str(relative).replace("\\","/"),"bytes":source.stat().st_size,
                        "sha256":dest_hash})
    dest_files = {str(p.relative_to(TARGET)).replace("\\","/") for p in TARGET.rglob("*") if p.is_file()}
    if len(records) != len(dest_files):
        raise SystemExit("ERROR: arquivos extras no acervo migrado")
    info = {"schema":1,"status":"references_verified_not_engine_quarantined",
            "verified_at":datetime.now(timezone.utc).isoformat(),
            "original":str(SOURCE), "canonical":str(TARGET),
            "count":len(records),"total_bytes":sum(row["bytes"] for row in records),
            "files":records}
    MANIFEST.write_text(json.dumps(info,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(f"REFERENCES_VERIFIED={len(records)} BYTES={info['total_bytes']} MANIFEST={MANIFEST}")

if __name__ == "__main__":
    main()
