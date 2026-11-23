"""Curadoria da fusão feminina: speaker XTTS + WER + registro F0, sem alegar validar timbre.

Não substitui validação auditiva humana; apenas elimina candidatas objetivamente inadequadas.
"""
from __future__ import annotations
from collections import defaultdict
from pathlib import Path
import argparse
import json
import math
from voice_pitch import estimate

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "data/experimentos/benchmarks/replicando-fusao-omnivoice/pairs/feminino"
REF = ROOT / "data/referencias-voz/oficiais-xtts-migradas/celia-oficial-v2.wav"
MIN_SIM_A = .69
MAX_WER = .10
MIN_REGISTER_RATIO = .80
MAX_REGISTER_RATIO = 1.50
METHODS = {"control_a", "concat", "lerp", "slerp", "codebooks"}
ALPHAS = {.25, .5, .75, 1.0}


def f0_acceptable(info, reference):
    if not info.get("valid"):
        return False
    hz = info.get("f0_median", 0)
    return MIN_REGISTER_RATIO * reference <= hz <= MAX_REGISTER_RATIO * reference


def gate(row, ref_hz):
    """Retorna decisão, razões legíveis; não equipara F0 a gênero."""
    sim = row.get("metrics", {}).get("similarity_a")
    wer = row.get("metrics", {}).get("wer")
    reasons = []
    if row.get("status") != "ok":
        reasons.append("arquivo inválido ou geração com erro")
    if not isinstance(sim, (int, float)) or sim < MIN_SIM_A:
        reasons.append(f"similaridade Célia abaixo de {MIN_SIM_A:.2f}")
    if not isinstance(wer, (int, float)) or wer > MAX_WER:
        reasons.append(f"WER acima de {MAX_WER:.2f}")
    info = row.get("pitch", {})
    if not f0_acceptable(info, ref_hz):
        reasons.append("registro F0 afastado da referência Célia ou não mensurável")
    return ("apto_para_escuta" if not reasons else "reprovado", reasons)


def rank(row, f0):
    metrics = row["metrics"]
    pitch = row["pitch"]["f0_median"]
    # Speaker A pesa mais que inclinação ao speaker B. Não prova nova voz.
    return (metrics["similarity_a"] - .40 * metrics["wer"]
            - .065 * abs(math.log2(pitch / f0))
            + .02 * metrics.get("similarity_b", 0))


def curate():
    rows_path = FOLDER / "results.json"
    rows = json.loads(rows_path.read_text(encoding="utf-8"))
    ref_pitch = estimate(REF)
    if not ref_pitch["valid"]:
        raise ValueError("F0 da referência Célia não detectável")
    ref_f0 = ref_pitch["f0_median"]
    initial = 0
    pitched = 0
    for row in rows:
        if row.get("method") not in METHODS:
            continue
        wav = FOLDER / row.get("audio", "")
        metrics = row.get("metrics", {})
        if (row.get("status") == "ok" and wav.is_file()
            and isinstance(metrics.get("similarity_a"), (float, int))
            and metrics["similarity_a"] >= MIN_SIM_A
            and isinstance(metrics.get("wer"), (int, float))
            and metrics["wer"] <= MAX_WER):
            initial += 1
            if not row.get("pitch"):
                row["pitch"] = estimate(wav)
                pitched += 1
        decision, reasons = gate(row, ref_f0)
        row["female_gate"] = {
            "status": decision, "reasons": reasons,
            "reference_f0_hz": ref_f0,
            "review_required": True,
            "note": "F0 não classifica sexo/gênero. Escuta humana obrigatória."
        }
    # Garante que o relatório guarda a triagem por arquivo, incluindo reprovados.
    rows_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    eligible = defaultdict(list)
    for row in rows:
        if row.get("female_gate", {}).get("status") != "apto_para_escuta":
            continue
        eligible[(row["method"], float(row["alpha"]))].append(row)
    selections = {}
    stats = {}
    for (method, alpha), choices in eligible.items():
        key = f"{method}|{alpha:.2f}"
        by_seed = defaultdict(list)
        for row in choices:
            by_seed[int(row["seed"])].append(row)
        # Selecionar seed estável: primeiro a contagem de frases aprovadas; depois desempenho.
        seed_ranking = sorted(by_seed.items(), key=lambda item:
                              (-len({r["audio_index"] for r in item[1]}),
                               -sum(rank(r, ref_f0) for r in item[1]) / len(item[1]),
                               item[0]))
        preferred = seed_ranking[0][0]
        selections[key] = {}
        for phrase in range(1, 11):
            candidates = [r for r in choices if r["audio_index"] == phrase]
            if not candidates:
                continue
            candidates.sort(key=lambda r: (r["seed"] != preferred, -rank(r, ref_f0)))
            winner = candidates[0]
            selections[key][str(phrase)] = {
                "run_key": winner["run_key"],
                "seed": winner["seed"],
                "score": round(rank(winner, ref_f0), 4),
                "needs_human_review": True
            }
        stats[key] = {
            "preferred_seed": preferred,
            "preferred_seed_passed": len(by_seed[preferred]),
            "approved_phrases": len(selections[key]),
            "candidates_passed": len(choices),
            "tested": sum(1 for r in rows if r["method"] == method and float(r["alpha"]) == alpha)
        }
    summary = {
        "criteria": {
            "speaker_encoder": "XTTS v2 ResNetSpeakerEncoder cosine",
            "min_similarity_a": MIN_SIM_A,
            "max_wer": MAX_WER,
            "reference_f0_hz": ref_f0,
            "min_f0_hz": round(ref_f0 * MIN_REGISTER_RATIO, 1),
            "max_f0_hz": round(ref_f0 * MAX_REGISTER_RATIO, 1),
            "no_human_validation": True,
        },
        "scope": "Somente feminino: Célia V2 × Blondie",
        "status": "triagem_automatica_não_é_validação_auditiva",
        "selections": selections,
        "stats": stats,
        "total": len(rows),
        "prequalified_before_pitch": initial,
        "pitch_evaluated_now": pitched,
        "approved_candidates": sum(r.get("female_gate", {}).get("status") == "apto_para_escuta" for r in rows),
    }
    (FOLDER / "approved-selections.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Referência Célia F0={ref_f0} Hz; {pitched} pitches novos;"
          f" {summary['approved_candidates']} candidatas aptas de {len(rows)}", flush=True)
    for key, entry in sorted(stats.items()):
        print(f"{key}: {entry['approved_phrases']}/10 frases; seed="
              f"{entry['preferred_seed']}; {entry['candidates_passed']}/{entry['tested']} candidatas", flush=True)
    return summary


if __name__ == "__main__":
    curate()
