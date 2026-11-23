"""Roda o portão em áudios JÁ EXISTENTES: positivos (OmniVoice com a referência V2) e negativos (outras vozes).

Rótulos são da PROVENIÊNCIA, não de aprovação humana: positivo = gerado pelo OmniVoice com celia-oficial-v2.wav;
negativo = Piper Amy / Hi-Fi 92 (outra voz). Itens de outros motores ficam 'sem_rotulo' e não entram nas taxas.
Saída: registro/gate-teste.jsonl (append-only) e registro/gate-teste-resumo.json.
"""
from __future__ import annotations
import json, sys
from common import BENCH18, ACCEL, ACCEL_JSON, REG, append, read_jsonl, utc, sha256
from gate import Gate, THRESHOLDS


def inventario():
    old = json.loads((BENCH18 / "results.json").read_text(encoding="utf-8"))["records"]
    items = []
    for r in old:
        if r["condition"] != "plain":
            continue
        lab = {"omni": "positivo", "piper-amy": "negativo", "hifi92": "negativo"}.get(r["engine"], "sem_rotulo")
        items.append({"id": f"{r['engine']}-{r['id']}", "grupo": f"18/11 {r['engine']}", "rotulo": lab,
                      "path": BENCH18 / r["wav"], "text": r["text"], "lang": "pt"})
    for r in json.loads(ACCEL_JSON.read_text(encoding="utf-8"))["records"]:
        items.append({"id": f"accel-s{r['steps']}-{r['id']}", "grupo": f"22/11 omni {r['steps']} passos", "rotulo": "positivo",
                      "path": ACCEL / r["wav"], "text": r["text"], "lang": "pt"})
    return items


def auc(pos, neg):
    if not pos or not neg:
        return None
    w = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return round(w / (len(pos) * len(neg)), 4)


def main():
    out = REG / "gate-teste.jsonl"
    done = {r["id"] for r in read_jsonl(out)}
    items = [i for i in inventario() if i["path"].is_file()]
    gate = Gate()
    print("ECAPA", THRESHOLDS["ecapa_min"], flush=True)
    try:
        for n, it in enumerate(items, 1):
            if it["id"] in done:
                continue
            ev = gate.evaluate(it["path"], it["text"], it["lang"])
            append(out, {"ts": utc(), "id": it["id"], "grupo": it["grupo"], "rotulo": it["rotulo"], "wav": str(it["path"]),
                         "wav_sha256": sha256(it["path"]), "text": it["text"], "avaliacao": ev, "gate_limiares": THRESHOLDS})
            print(n, len(items), it["id"], ev["resultado"], ev["motivos"], flush=True)
    finally:
        gate.close()
    rows = read_jsonl(out)
    resumo = {"gerado": utc(), "limiares": THRESHOLDS, "n": len(rows), "por_avaliador": {}}
    pos = [r for r in rows if r["rotulo"] == "positivo"]
    neg = [r for r in rows if r["rotulo"] == "negativo"]
    resumo["n_positivos"], resumo["n_negativos"] = len(pos), len(neg)
    for k, campo in (("ecapa", "cosine"), ("asr", "wer"), ("resultado", None)):
        if campo:
            ps = [r["avaliacao"][k][campo] for r in pos if r["avaliacao"].get(k, {}).get(campo) is not None]
            ns = [r["avaliacao"][k][campo] for r in neg if r["avaliacao"].get(k, {}).get(campo) is not None]
        okf = (lambda r, k=k: r["avaliacao"]["resultado"] == "aceito") if k == "resultado" else (lambda r, k=k: r["avaliacao"].get(k, {}).get("ok"))
        fn = [r["id"] for r in pos if not okf(r)]
        fp = [r["id"] for r in neg if okf(r)]
        e = {"falsos_negativos": len(fn), "taxa_fn": round(len(fn) / max(1, len(pos)), 4), "ids_fn": fn,
             "falsos_positivos": len(fp), "taxa_fp": round(len(fp) / max(1, len(neg)), 4), "ids_fp": fp}
        if campo:
            e["positivos_min_med_max"] = [round(min(ps), 4), round(sorted(ps)[len(ps) // 2], 4), round(max(ps), 4)] if ps else None
            e["negativos_min_med_max"] = [round(min(ns), 4), round(sorted(ns)[len(ns) // 2], 4), round(max(ns), 4)] if ns else None
            if k != "asr":
                e["auc_pos_maior_que_neg"] = auc(ps, ns)
        resumo["por_avaliador"][k] = e
    (REG / "gate-teste-resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: {x: v[x] for x in ("falsos_negativos", "falsos_positivos")} for k, v in resumo["por_avaliador"].items()}))


if __name__ == "__main__":
    main()
