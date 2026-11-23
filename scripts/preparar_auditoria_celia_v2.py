#!/usr/bin/env python3
"""Auditoria local sem sintetizar, treinar ou tocar a producao."""
import array
import collections
import datetime
import hashlib
import html
import json
import math
import os
import re
import unicodedata
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(r"C:\Users\nasci\Documents\Projetos\celia-resgate-20261122\memoria-e-treino\Celia-var\training-assets\tts")
BENCH = ROOT / "data/experimentos/benchmarks/celia-piper-expressivo-v1/20261118"
REF = ROOT / "data/referencias-voz/oficiais-xtts-migradas/celia-oficial-v2.wav"
OUT = ROOT / "data/experimentos/datasets/celia/piper-expressivo-v1-v2/auditoria-20261119"
REF_HASH = "578ff1ec7a7f26c60be866053e8c01d1e023d7e29b44a2c0dfbd5284b6a6b6ba"
PRIVATE = re.compile(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}|\b(?:\+55\s*)?\(?\d{2}\)?\s*9?\d{4}[-\s]?\d{4}\b")

def sha(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()

def norm(s):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", s).casefold()).strip()

def wav_info(p, expected=None):
    d = {"exists": p.is_file()}
    if not d["exists"]:
        return {**d, "error": "missing"}
    try:
        with wave.open(str(p), "rb") as w:
            frames, sr, ch, width = w.getnframes(), w.getframerate(), w.getnchannels(), w.getsampwidth()
            samples = w.readframes(frames)
        d.update(seconds=round(frames / max(1, sr), 3), sample_rate=sr, channels=ch, sample_width=width)
        if width == 2 and samples:
            v = array.array("h")
            v.frombytes(samples)
            d["clipped_fraction"] = round(sum(abs(a) >= 32760 for a in v) / len(v), 6)
            d["peak"] = round(max(abs(a) for a in v) / 32768, 5)
            d["rms"] = round(math.sqrt(sum(a * a for a in v) / len(v)) / 32768, 5)
        if expected:
            d["hash_ok"] = sha(p) == expected.lower()
    except Exception as ex:
        d["error"] = str(ex)[:180]
    return d

def export_json(p, data):
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def export_jsonl(p, items):
    with p.open("w", encoding="utf-8", newline="\n") as f:
        for item in items:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

def main():
    if not SOURCE.is_dir() or not REF.is_file():
        raise RuntimeError("Fonte TTS ou referencia V2 ausente")
    if sha(REF) != REF_HASH:
        raise RuntimeError("Hash da referencia V2 diverge; interrompido")
    data = json.loads((BENCH / "results.json").read_text(encoding="utf-8"))
    asr = json.loads((BENCH / "asr_summary.json").read_text(encoding="utf-8"))
    profiles = collections.Counter()
    flags = collections.Counter()
    catalog = {}
    records = []
    sources = sorted(SOURCE.rglob("*.dataset.json"))
    for i, p in enumerate(sources):
        d = json.loads(p.read_text(encoding="utf-8"))
        text = d.get("text") or ""
        meta = (d.get("run_metadata") or {}).get("parameters") or {}
        profile = meta.get("voice_profile_id") or meta.get("preset") or "UNKNOWN"
        profiles[profile] += 1
        n = norm(text)
        text_hash = hashlib.sha256(n.encode("utf-8")).hexdigest()
        labels = []
        if len(n) < 12:
            labels.append("very_short")
        if n.startswith(("...", ". .", " e ", " ou ", ",", "?")) or n.endswith(("...", "…", ",")):
            labels.append("possible_fragment")
        if PRIVATE.search(text):
            labels.append("private_data_review")
        if "\ufffd" in text or "Ã©" in text:
            labels.append("encoding_review")
        if "?" in text:
            prosody = "question"
        elif "!" in text:
            prosody = "exclamation"
        else:
            prosody = "unverified_neutral"
        for label in labels:
            flags[label] += 1
        if text_hash not in catalog:
            catalog[text_hash] = {
                "id": text_hash[:16], "text_original": text,
                "text_sha256": text_hash, "prosody_hint": prosody,
                "provisional_flags": labels, "source_manifests": [],
                "source_profiles": [], "source_count": 0,
                "emotion_intended": None, "emotion_audible": None,
                "curation_status": "PENDING", "rights_status": "NOT_VERIFIED",
                "approved_for_training": False, "split": None,
            }
        row = catalog[text_hash]
        row["source_count"] += 1
        row["source_manifests"].append(str(p))
        if profile not in row["source_profiles"]:
            row["source_profiles"].append(profile)
        wav = p.with_name(p.name.replace(".dataset.json", ".wav"))
        qc = wav_info(wav, d.get("asset_sha256"))
        records.append({
            "source_manifest": str(p), "wav_path": str(wav), "source_profile": profile,
            "text_sha256": text_hash, "technical": qc,
            "v2_voice_confirmed": False, "allowed_for_training": False
        })
        if not qc.get("exists"):
            flags["missing_source_wav"] += 1
        if qc.get("hash_ok") is False:
            flags["source_hash_mismatch"] += 1
        if qc.get("error"):
            flags["source_wav_error"] += 1
        if qc.get("clipped_fraction", 0) > 0.002:
            flags["source_clipping_review"] += 1
        if i % 100 == 0:
            print("AUDIT", i, "/", len(sources), flush=True)

    v2 = []
    for row in data.get("records", []):
        if row.get("engine") != "omni" or row.get("status") != "ok":
            continue
        if row.get("condition") not in ("plain", "inline_tag"):
            continue
        p = BENCH / (row.get("wav") or "")
        v2.append({
            "category": row.get("condition"), "id": row.get("id"),
            "text": row.get("text"), "wav": str(p),
            "qc": wav_info(p, row.get("sha256")),
            "wer": row.get("wer"), "cer": row.get("cer"),
            "speaker_similarity": None,
            "speaker_similarity_status": "NOT_MEASURED",
            "audible_emotion_status": "PENDING_HUMAN",
            "approved_for_training": False, "benchmark_holdout": True
        })
    if len(v2) < 10:
        raise RuntimeError("Benchmark V2 incompleto")

    current_asr = asr.get("metrics", {}).get("omni", {})
    report = {
        "schema": "celia.v2.safe_preflight.v1",
        "at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "state": "AUDITED_TRAINING_BLOCKED",
        "scripts_records": len(records), "scripts_unique": len(catalog),
        "scripts_repeated": len(records) - len(catalog),
        "profiles": dict(profiles), "flags": dict(flags),
        "benchmark_v2": len(v2),
        "benchmark_neutral": sum(x["category"] == "plain" for x in v2),
        "benchmark_emotion_tags": sum(x["category"] == "inline_tag" for x in v2),
        "reference_hash_verified": True,
        "baseline_asr": current_asr,
        "speaker_similarity_measurement": "NOT_MEASURED_NO_CALIBRATED_MODEL",
        "trainer_ready": False, "training_allowed": False,
        "human_review": "PENDING",
        "commercial_distillation_rights": "NOT_VERIFIED",
        "blocking_gates": [
            "Dataset V2 KEEP nao existe em escala aprovada",
            "Direito de destilacao OmniVoice para uso pretendido nao verificado",
            "Escuta de timbre/emocao pendente",
            "Speaker embedding comparativo nao calibrado",
        ],
        "source_mutation": False,
        "training_started": False,
    }

    OUT.mkdir(parents=True, exist_ok=True)
    export_jsonl(OUT / "roteiros-existentes.jsonl", sorted(catalog.values(), key=lambda x: x["id"]))
    export_jsonl(OUT / "historico-wav-qc.jsonl", records)
    export_jsonl(OUT / "benchmark-v2-qc.jsonl", v2)
    export_json(OUT / "summary.json", report)
    export_json(OUT / "gate-treinamento.json", {
        "allowed": False, "reason": report["blocking_gates"],
        "note": "Nunca iniciar treino usando este manifest de auditoria diretamente."
    })
    md = [
        "# Auditoria de dataset Célia V2 — Pré-voo",
        "",
        "**Status: AUDITORIA FEITA, TREINO BLOQUEADO POR GATES.**",
        "",
        "## Fontes",
        f"- {len(records)} WAV/JSON historicos catalogados; {len(catalog)} textos distintos; {len(records)-len(catalog)} repeticoes.",
        f"- Vozes historicas por perfil: {dict(profiles)}.",
        f"- Alertas automaticos: {dict(flags)}.",
        f"- Benchmark V2: {len(v2)} WAVs, incluindo {report['benchmark_emotion_tags']} testes de tags.",
        "",
        "## Diccao: avaliacao observada no benchmark",
        f"- WER ponderado (Tagarela) = {current_asr.get('WER_weighted', 'NA')}; CER ponderado = {current_asr.get('CER_weighted', 'NA')}.",
        "- WER/CER medem reconhecimento e nao medem semelhanca de voz.",
        "- Por ciclo futuro medir omissoes, nomes proprios, sotaque PT-BR, cortes e inteligibilidade cega.",
        "",
        "## Similaridade com Célia V2",
        "- NAO MEDIDA nesta auditoria: precisa de avaliador independente de embedding de speaker,",
        "  calibrado com WAVs V2 humanos aprovados e com outras vozes; registrar cosseno e dispersao.",
        "- Complementar com comparacao auditiva A/B cega. Nao inventar porcentagem de similaridade.",
        "",
        "## Emoções",
        "- Intencao por texto ≠ emocao acustica. Tags do benchmark ≠ eventos comprovados.",
        "- Avaliar risadas, suspiros, perguntas, surpresa e insatisfacao com ouvido humano.",
        "- Roteiros historicos conservam indicacoes de entonacao, mesmo sem campo emotion.",
        "",
        "## Ciclos do primeiro treinamento",
        "| Ciclo | Entrada | Testes e gate de avanco |",
        "|---|---|---|",
        "| P0 | Metadados e licencas | IDs, SHA-256, fonte, rights, KEEP humano |",
        "| N0 | Neutro V2 curado | WER/CER holdout, diccao e embedding V2 + escuta |",
        "| N1 | Neutro expandido | Mesmo timbre em variacoes curtas/longas, sem regressao |",
        "| E | Emocoes/eventos V2 audiveis | Taxa sucesso por evento + taxa de eventos indevidos neutros |",
        "| S | Estilos continuos/sussurro | Frases inteiras, identidade V2, estilo natural |",
        "| B | Benchmark/decisao | A/B cego, WER/CER, speaker similarity, RTF, VRAM |",
        "",
        "## Bloqueios de treino",
        *("- " + x for x in report["blocking_gates"]),
        "",
        "Nenhum lote OmniVoice foi gerado, nenhum .ckpt alterado e nenhuma rota de producao tocada.",
        "O dataset original de 291,6 h Hi-Fi nao precisa ser convertido.",
    ]
    (OUT / "RELATORIO-AUDITORIA.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    cards = []
    for item in v2:
        src = Path(os.path.relpath(item["wav"], OUT)).as_posix()
        title = "Tag " + str(item["id"]) if item["category"] == "inline_tag" else "Frase " + str(item["id"])
        metric = ("WER " + str(item["wer"]) + ", CER " + str(item["cer"])) if item["wer"] is not None else "ASR nao medido"
        cards.append("<article><strong>" + html.escape(title) + "</strong><p>" +
                     html.escape(str(item.get("text") or "")) +
                     "</p><audio controls preload='none' src='" + html.escape(src, quote=True) +
                     "'></audio><small>" + html.escape(metric) +
                     " · Similaridade V2: nao medida · Emocao: pendente</small></article>")
    ref_src = Path(os.path.relpath(REF, OUT)).as_posix()
    page = """<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Central IA · Auditoria Célia V2</title>
<style>body{font:15px Segoe UI,Arial,sans-serif;color:#101828;background:#f5f7fb;max-width:1280px;margin:auto;padding:28px}
header,article{background:#fff;border:1px solid #dde3eb;border-radius:14px;padding:20px}
h1{font-size:27px}p,small{color:#475467;line-height:1.5}strong{color:#12233d}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,330px),1fr));gap:14px;margin-top:20px}
audio{width:100%;max-width:100%;display:block;margin:12px 0}small{display:block}
.notice{font-weight:bold;color:#92400e}</style></head><body>
<header><strong>CENTRAL IA / AUDITORIA TTS</strong><h1>Célia V2: dicção e emoções</h1>
<p class="notice">Auditoria automática concluída. Treinamento bloqueado: curadoria humana e direitos pendentes.</p>
<p>__TOTAL__ manifests · __UNIQUE__ roteiros distintos · __V2__ WAVs V2 em benchmark · WER __WER__%.</p>
<p>Referência V2</p><audio controls src="__REF__"></audio>
<p>Similaridade de locutor não medida. ASR não prova timbre ou emoção.</p></header>
<h2>Comparação de amostras V2</h2><div class="grid">__CARDS__</div></body></html>"""
    page = (page.replace("__TOTAL__", str(len(records))).replace("__UNIQUE__", str(len(catalog)))
            .replace("__V2__", str(len(v2))).replace("__WER__", str(round(current_asr.get("WER_weighted",0)*100,2)))
            .replace("__REF__", html.escape(ref_src,quote=True)).replace("__CARDS__", "\n".join(cards)))
    (OUT / "comparador-auditoria.html").write_text(page, encoding="utf-8")
    print("AUDIT_FINISHED", json.dumps({
        "location": str(OUT), "source_records": len(records),
        "unique_scripts": len(catalog), "v2_benchmark": len(v2),
        "training_started": False, "training_allowed": False}, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()
