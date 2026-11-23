"""Teste opt-in de fala real da Célia V02: executa GPU via Central IA em loopback.
Requer CELIA_CENTRAL_IA_URL=http://127.0.0.1:8878 em teste.
"""
import json
import os
import sys
from pathlib import Path

url = os.getenv("CELIA_CENTRAL_IA_URL", "")
if url not in {"http://127.0.0.1:8878", "http://127.0.0.1:8877"}:
    raise SystemExit("ABORT: usar somente Central IA local em 8877/8878")
celia = Path.home() / "Documents" / "Celia-v02"
sys.path.insert(0, str(celia / "src"))
from celia.tts.production_voice import MODEL_PATH, REFERENCE_PATH, REF_TEXT
from celia.tts.omnivoice_tts import TTSEngine

engine = TTSEngine(model_path=MODEL_PATH, ref_audio=REFERENCE_PATH, ref_text=REF_TEXT)
dest = Path(engine.generate_audio("Oi, turma! Testando a fusão Codebooks na Célia V02."))
status = engine._last_voice_quality
assert dest.is_file() and dest.stat().st_size > 2000, dest
assert status["status"] == "APPROVED", status
assert status["steps"] == 10, status
assert status["fusion_method"] == "codebooks", status
assert status["fusion_alpha"] == 0.75, status
assert status["similarity_ecapa"] >= 0.60, status
assert status["attempts"] <= 4, status
print(json.dumps({"status": status["status"], "steps":status["steps"],
                  "attempts":status["attempts"],"seed":status["seed"],
                  "similarity_ecapa":status["similarity_ecapa"],
                  "fusion_method":status["fusion_method"],"wav":str(dest)},ensure_ascii=False))
