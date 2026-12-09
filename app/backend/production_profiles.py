"""Voice selection shared by the production worker and the reference library."""
import hashlib
import sys
from pathlib import Path

from runtime import OMNI, VOICE
CELIA = Path.home() / "Documents" / "Celia-v02"

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "data" / "referencias-voz" / "oficiais-xtts-migradas"))

PROFILES = {"synthetic-frontier": {"pt"}, "mapfall": {"en"}, "loreomaly": {"pt", "en"},
            "celia": {"pt"}, "celia-serie": {"pt"}, "kena": {"pt"}}

CHANNEL_FAVORITES = {
    ("celia", "pt"): "Célia Oficial — receita Shorts V1",
    ("synthetic-frontier", "pt"): "Fronteira Sintética · PT-BR",
    ("mapfall", "en"): "Mapfal · EN",
    ("loreomaly", "pt"): "Loreomaly · PT-BR",
    ("loreomaly", "en"): "Loreomaly · EN",
    ("kena", "pt"): "Kena · PT-BR",
}

def reference(channel, language):
    if language not in PROFILES.get(channel, set()):
        raise ValueError("Canal ou idioma sem perfil de produção.")
    if channel in {"celia", "celia-serie"}:
        import json
        cfg = json.loads((Path(__file__).resolve().parents[2] / "config" / "voz-oficial-celia.json").read_text(encoding="utf-8"))
        wav = Path(__file__).resolve().parents[2] / cfg["referencia"]
        if hashlib.sha256(wav.read_bytes()).hexdigest() != cfg["sha256"]:
            raise ValueError("O WAV da Célia diverge do perfil oficial (config/voz-oficial-celia.json).")
        return wav, cfg["ref_text"], cfg["producao_videos"]["speed"]
    if channel == "kena":
        base = OMNI / "references"
        return base / "ref_kena.wav", (base / "ref_kena.txt").read_text(encoding="utf-8").strip(), 1.0
    from catalogar_vozes_sql import verified_voice

    voice = verified_voice(channel, language)
    return Path(voice["ref_audio"]), Path(voice["ref_text"]).read_text(encoding="utf-8").strip(), 1.0
