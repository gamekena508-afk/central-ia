"""Biometria ECAPA para fusão OmniVoice; mantém scores XTTS históricos intocados.

Uso:
  ambientes/celia-omni-win/Scripts/python.exe lab/replicando-fusao-omnivoice/score_ecapa.py --pair feminino --limit 3
  ambientes/celia-omni-win/Scripts/python.exe lab/replicando-fusao-omnivoice/score_ecapa.py --pair feminino --run
Sem --run, avalia mas NÃO altera os arquivos. Não homologa nenhuma voz automaticamente.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "app" / "backend"
RESULTS_ROOT = ROOT / "data" / "experimentos" / "benchmarks" / "replicando-fusao-omnivoice"
PUBLIC_ROOT = ROOT / "app" / "frontend" / "assets" / "benchmarks" / "replicando-fusao-omnivoice"
EVALUATOR = "wespeaker-ecapa512 cosine via speakeronnx/SimilarityGate"


def select_pending(rows, folder, limit=None, method=None):
    selected = []
    for row in rows:
        if method is not None and row.get("method") != method:
            continue
        metrics = row.get("metrics") or {}
        audio = row.get("audio")
        if row.get("status") != "ok" or not isinstance(audio, str):
            continue
        # Não permitir que valores de manifesto atravessem diretórios.
        if not audio.endswith(".wav") or Path(audio).name != audio or not (folder / audio).is_file():
            continue
        if all(isinstance(metrics.get(f"similarity_ecapa_{suffix}"), (int, float))
               for suffix in ("a", "b")):
            continue
        selected.append(row)
        if limit is not None and len(selected) >= limit:
            break
    return selected


def process(pair, run=False, limit=None, method=None):
    import numpy as np
    import soundfile as sf

    sys.path.insert(0, str(BACKEND))
    from seed_intelligence import SimilarityGate

    folder = RESULTS_ROOT / "pairs" / pair
    file = folder / "results.json"
    rows = json.loads(file.read_text(encoding="utf-8"))
    pending = select_pending(rows, folder, limit, method=method)
    print(f"ECAPA: {pair}, selecionados={len(pending)}, modo={'persistir' if run else 'sem gravar'}", flush=True)
    if not pending:
        return 0
    refs = [PUBLIC_ROOT / "pairs" / pair / f"reference_{letter}.wav" for letter in ("a", "b")]
    if not all(ref.is_file() for ref in refs):
        raise FileNotFoundError("Referências oficiais A/B ausentes")
    gate = SimilarityGate()
    changed = 0
    for row in pending:
        wav = folder / row["audio"]
        samples, rate = sf.read(wav, dtype="float32")
        if samples.ndim == 2:
            samples = samples.mean(axis=1)
        if not np.isfinite(samples).all():
            raise ValueError(f"Áudio não finito: {wav.name}")
        scores = [gate.evaluate(ref, samples, int(rate)) for ref in refs]
        if not all(math.isfinite(s) for s in scores):
            raise ValueError(f"Pontuação inválida: {wav.name}")
        # Métricas XTTS (similarity_a/b) permanecem inalteradas.
        print(f'{row["run_key"]}: ECAPA A={scores[0]:.4f} B={scores[1]:.4f}', flush=True)
        if run:
            metrics = row.setdefault("metrics", {})
            metrics["similarity_ecapa_a"] = scores[0]
            metrics["similarity_ecapa_b"] = scores[1]
            row["evaluator_ecapa"] = EVALUATOR
            # Não redefinir row['female_gate'], thresholds nem a seleção histórica.
            changed += 1
    if run and changed:
        file.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("ECAPA persistido em results.json; execute build_dashboard.py para publicar.", flush=True)
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair", choices=("feminino", "masculino"), required=True)
    parser.add_argument("--method", choices=("codebooks", "concat", "lerp", "slerp", "control_a", "control_b"), default="codebooks", help="Método a medir; padrão Codebooks")
    parser.add_argument("--run", action="store_true", help="Persistir scores ECAPA em novos campos")
    parser.add_argument("--limit", type=int, default=None, help="Número máximo de WAVs (amostragem)")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit deve ser positivo")
    process(args.pair, run=args.run, limit=args.limit, method=args.method)


if __name__ == "__main__":
    main()
