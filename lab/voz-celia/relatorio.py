"""Monta relatorio/index.html (UM relatório, padrão benchmark-unificado-voz) a partir dos JSONL/JSON medidos.
Idempotente. Só dados reais: sem medida = 'Não medido'. Caminhos dos áudios relativos ao HTML."""
from __future__ import annotations
import json, os, statistics as st
from common import LAB, REG, read_jsonl, utc

OUT = LAB / "relatorio"


def rel(p):
    return os.path.relpath(p, OUT).replace("\\", "/")


def mean(x):
    x = [v for v in x if v is not None]
    return round(st.mean(x), 4) if x else None


def main():
    ger = read_jsonl(REG / "geracoes.jsonl")
    ava = {r["gen_id"]: r for r in read_jsonl(REG / "avaliacoes.jsonl")}
    exe = read_jsonl(REG / "execucoes.jsonl")
    rows = []
    for g in ger:
        a = ava.get(g["gen_id"], {}).get("avaliacao")
        rows.append({
            "id": g["gen_id"][:8], "sid": g["text"]["id"], "text": g["text"]["text"], "lang": g["text"]["language"],
            "cat": g["text"]["category"], "steps": g["params"]["num_step"], "seed": g["params"]["seed"],
            "wav": rel(LAB / g["output"]["wav"]), "lat": g["perf"]["latency_s"], "dur": g["output"]["duration_s"],
            "rtf": g["perf"]["rtf"], "vram": g["perf"]["peak_vram_alloc_mb"], "sha": g["output"]["wav_sha256"][:12],
            "wer": a.get("asr", {}).get("wer") if a else None, "cer": a.get("asr", {}).get("cer") if a else None,
            "asr": a.get("asr", {}).get("text") if a else None,
            "xtts": a.get("xtts", {}).get("cosine") if a else None, "xok": a.get("xtts", {}).get("ok") if a else None,
            "res": a.get("resemblyzer", {}).get("cosine") if a else None, "rok": a.get("resemblyzer", {}).get("ok") if a else None,
            "gate": a["resultado"] if a else None, "motivos": a["motivos"] if a else None,
            "cal": a["limiares_calibrados_para_idioma"] if a else None})
    resumo = []
    for s in sorted({r["steps"] for r in rows}, reverse=True):
        rs = [r for r in rows if r["steps"] == s]
        pt = [r for r in rs if r["lang"] == "pt"]
        resumo.append({"steps": s, "n": len(rs), "lat": mean([r["lat"] for r in rs]), "rtf": mean([r["rtf"] for r in rs]),
                       "vram": max(r["vram"] for r in rs), "wer_pt": mean([r["wer"] for r in pt]),
                       "wer_all": mean([r["wer"] for r in rs]),
                       "xtts_mean": mean([r["xtts"] for r in rs]), "xtts_min": min([r["xtts"] for r in rs if r["xtts"] is not None], default=None),
                       "res_mean": mean([r["res"] for r in rs]), "res_min": min([r["res"] for r in rs if r["res"] is not None], default=None),
                       "gate_ok": sum(r["gate"] == "aceito" for r in rs), "gate_n": sum(r["gate"] is not None for r in rs),
                       "lat_sd": round(st.pstdev([r["lat"] for r in rs]), 3) if len(rs) > 1 else None})
    gt = []
    for r in read_jsonl(REG / "gate-teste.jsonl"):
        a = r["avaliacao"]
        gt.append({"id": r["id"], "grupo": r["grupo"], "rot": r["rotulo"], "text": r["text"], "wav": rel(r["wav"]),
                   "xtts": a.get("xtts", {}).get("cosine"), "xok": a.get("xtts", {}).get("ok"),
                   "res": a.get("resemblyzer", {}).get("cosine"), "rok": a.get("resemblyzer", {}).get("ok"),
                   "wer": a.get("asr", {}).get("wer"), "asr": a.get("asr", {}).get("text"), "aok": a.get("asr", {}).get("ok"),
                   "gate": a["resultado"], "motivos": a["motivos"]})
    resumo_gate = json.loads((REG / "gate-teste-resumo.json").read_text(encoding="utf-8")) if (REG / "gate-teste-resumo.json").is_file() else None
    data = {"gerado": utc(), "rows": rows, "resumo": resumo, "gate_teste": gt, "gate_resumo": resumo_gate,
            "exec": exe, "limiares": resumo_gate["limiares"] if resumo_gate else None}
    html = (LAB / "relatorio/template.html").read_text(encoding="utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False))
    (OUT / "index.html").write_text(html, encoding="utf-8")
    print("relatorio:", OUT / "index.html", len(rows), "geracoes", len(gt), "itens do teste do portao")


if __name__ == "__main__":
    main()
