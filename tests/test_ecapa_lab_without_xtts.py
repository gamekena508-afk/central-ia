"""Smoke real do gate de laboratório sem qualquer modelo XTTS."""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lab" / "voz-celia"))
from gate import Gate, THRESHOLDS

files = sorted((ROOT / "data" / "saidas").glob("*.wav"), key=lambda x: x.stat().st_mtime)
assert files, "Nenhum WAV de produção disponível"
g = Gate()
result = g.evaluate(files[-1], "Oi, turma! Testando a fusão Codebooks na Célia V02.", usar_asr=False)
assert "ecapa" in result and "xtts" not in result
assert result["ecapa"]["encoder"] == "wespeaker-ecapa512"
assert isinstance(result["ecapa"]["cosine"], float), result
assert THRESHOLDS["ecapa_min"] == .60
g.close()
print("GATE_ECAPA_OK",result["ecapa"],result["resultado"])
