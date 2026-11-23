"""Fase 1 do plano: passos (10/12/16/32) x seeds x bateria (conjunto de AJUSTE). Isolado da produção.

  gerar   : gera WAVs (GPU, um processo, trava cooperativa, sem tocar em outros serviços) e grava registro/geracoes.jsonl
  avaliar : roda o portão (CPU) sobre os WAVs gerados e grava registro/avaliacoes.jsonl (append-only, chave gen_id)
Parâmetros de produção (production_voice.py): speed 0.88, guidance 2.0, position_temperature 5.0, class_temperature 0.0,
normalize_text True, postprocess_output True. Só varia num_step e seed.
"""
from __future__ import annotations
import argparse, os, subprocess, sys, time, uuid
from common import (ROOT, LAB, REG, REF, REF_SHA, REF_TEXT, MODEL, MODEL_SHA, load_bateria, bateria_hashes, append,
                    read_jsonl, sha256, sha_text, utc)

SAIDAS = LAB / "saidas/fase1"
GER = REG / "geracoes.jsonl"
AVA = REG / "avaliacoes.jsonl"
LOCK_DIR = ROOT / "data/experimentos/datasets/celia/piper-expressivo-v1-v2/auto-omni"  # mesma trava cooperativa dos outros experimentos
AMOSTRA = ["aj-pt-curto-01", "aj-pt-curto-02", "aj-pt-curto-03", "aj-pt-medio-01", "aj-pt-medio-02", "aj-pt-longo-01",
           "aj-pt-entonacao-01", "aj-pt-numeros-02", "aj-pt-risada-01", "aj-pt-misto-01"]  # EN fora: normalize_text=True exige WeTextProcessing (ausente neste ambiente); ver falhas.jsonl
PARAMS = {"speed": 0.88, "guidance_scale": 2.0, "t_shift": 0.1, "position_temperature": 5.0, "class_temperature": 0.0,
          "normalize_text": True, "postprocess_output": True}


def nvsmi():
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total,utilization.gpu", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=10).stdout.split(",")
        return int(r[0]), int(r[1]), int(r[2])
    except Exception:
        return None, None, None


def gerar(a):
    import numpy as np, soundfile as sf, torch
    from celia_omni_gpu_slot import gpu_slot
    from omnivoice import OmniVoice
    from omnivoice.utils.common import fix_random_seed
    sents = {s["id"]: s for s in load_bateria()}
    plan = [sents[i] for i in (a.frases or AMOSTRA)]
    done = {(r["run_id"], r["text"]["id"], r["params"]["num_step"], r["params"]["seed"]) for r in read_jsonl(GER)}
    SAIDAS.mkdir(parents=True, exist_ok=True)
    used0, total, util0 = nvsmi()
    print("GPU antes:", used0, "MiB usados de", total, "util", util0, "%", flush=True)
    if sha256(REF) != REF_SHA or sha256(MODEL / "model.safetensors") != MODEL_SHA:
        raise RuntimeError("Referência ou pesos divergem do perfil de produção; abortando.")
    with gpu_slot(LOCK_DIR, wait_seconds=60):
        free = torch.cuda.mem_get_info()[0]
        if free < 3_600_000_000:
            raise RuntimeError(f"VRAM livre insuficiente ({free/1e9:.1f} GB); nada será encerrado.")
        t0 = time.perf_counter()
        model = OmniVoice.from_pretrained(str(MODEL), device_map="cuda:0", dtype=torch.float16)
        torch.cuda.synchronize()
        load_s = time.perf_counter() - t0
        prompt = model.create_voice_clone_prompt(ref_audio=str(REF), ref_text=REF_TEXT)
        vram_modelo = torch.cuda.memory_allocated() / 2**20
        print(f"modelo carregado em {load_s:.1f}s; VRAM alocada {vram_modelo:.0f} MiB", flush=True)

        def gen(text, lang, steps, seed):
            fix_random_seed(seed)
            torch.cuda.reset_peak_memory_stats()
            with torch.inference_mode():
                torch.cuda.synchronize(); t = time.perf_counter()
                audio = model.generate(text=text, language=lang, voice_clone_prompt=prompt, num_step=steps, **PARAMS)
                torch.cuda.synchronize(); el = time.perf_counter() - t
            return np.asarray(audio[0], dtype=np.float32).reshape(-1), el, torch.cuda.max_memory_allocated() / 2**20

        for st in a.steps:  # aquecimento (não registrado)
            gen(plan[0]["text"], plan[0]["lang"], st, 1)
        print("aquecido", flush=True)
        n = 0
        for st in a.steps:
            for seed in a.seeds:
                for s in plan:
                    if (a.run_id, s["id"], st, seed) in done:
                        continue
                    try:
                        pcm, el, peak = gen(s["text"], s["lang"], st, seed)
                    except Exception as e:  # registra e segue; nunca derruba serviço
                        append(REG / "falhas.jsonl", {"ts": utc(), "run_id": a.run_id, "text_id": s["id"], "steps": st, "seed": seed, "erro": f"{type(e).__name__}: {str(e)[:200]}"})
                        print("FALHA", s["id"], type(e).__name__, flush=True)
                        continue
                    name = f"{a.run_id}-s{st}-seed{seed}-{s['id']}.wav"
                    sf.write(str(SAIDAS / name), pcm, 24000, subtype="PCM_16")
                    u, _, util = nvsmi()
                    append(GER, {
                        "schema_version": 1, "gen_id": uuid.uuid4().hex, "timestamp_utc": utc(), "run_id": a.run_id,
                        "hypothesis_id": "H-F1-passos", "origin": "experimento",
                        "text": {"id": s["id"], "set": s["set"], "language": s["lang"], "category": s["cat"],
                                 "text_sha256": sha_text(s["text"]), "text": s["text"],
                                 "asr_expected": s.get("asr_text_esperado", s["text"])},
                        "reference": {"profile": "celia-oficial-v2", "path": str(REF), "sha256": REF_SHA},
                        "model": {"variant": "k2-fsa/OmniVoice", "weights_sha256": MODEL_SHA, "dtype": "float16",
                                  "torch": torch.__version__, "device": torch.cuda.get_device_name(0)},
                        "params": {**PARAMS, "num_step": st, "seed": seed},
                        "output": {"wav": f"saidas/fase1/{name}", "wav_sha256": sha256(SAIDAS / name),
                                   "duration_s": round(len(pcm) / 24000, 3), "sample_rate": 24000},
                        "perf": {"latency_s": round(el, 4), "rtf": round(el / (len(pcm) / 24000), 4),
                                 "peak_vram_alloc_mb": round(peak, 1), "model_vram_alloc_mb": round(vram_modelo, 1),
                                 "gpu_mem_used_mib_nvsmi": u, "gpu_util_pct_after": util, "gpu_util_pct_before_run": util0,
                                 "gpu_mem_used_mib_before_run": used0, "profile_cache": True},
                        "quarantine": {"usable_for": ["escuta", "pesquisa"], "forbidden_for": ["treino_piper", "treino_omnivoice"]},
                        "bateria_hashes": bateria_hashes()})
                    n += 1
                    print("OK", st, seed, s["id"], round(el, 3), round(peak), flush=True)
        append(REG / "execucoes.jsonl", {"ts": utc(), "run_id": a.run_id, "model_load_s": round(load_s, 2),
                                         "vram_modelo_mib": round(vram_modelo, 1), "geracoes": n, "gpu_used_before_mib": used0})
        print("FASE1_GERAR_DONE", n, flush=True)


def avaliar(a):
    from gate import Gate
    ger = [r for r in read_jsonl(GER) if r["run_id"] == a.run_id]
    feitos = {r["gen_id"] for r in read_jsonl(AVA)}
    gate = Gate()
    try:
        for r in ger:
            if r["gen_id"] in feitos:
                continue
            t = r["text"]
            ev = gate.evaluate(LAB / r["output"]["wav"], t["text"], t["language"], expected=t["asr_expected"])
            append(AVA, {"ts": utc(), "gen_id": r["gen_id"], "run_id": a.run_id, "gate_version": "gate-v1-provisorio",
                         "avaliacao": ev, "human": {"verdict": None}})
            print("AV", r["params"]["num_step"], r["params"]["seed"], t["id"], ev["resultado"], ev["motivos"], flush=True)
    finally:
        gate.close()
    print("FASE1_AVALIAR_DONE", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["gerar", "avaliar"])
    ap.add_argument("--run-id", default="fase1-piloto-20261122")
    ap.add_argument("--steps", type=int, nargs="*", default=[32, 16, 12, 10])
    ap.add_argument("--seeds", type=int, nargs="*", default=[7319, 101, 202])
    ap.add_argument("--frases", nargs="*")
    a = ap.parse_args()
    {"gerar": gerar, "avaliar": avaliar}[a.cmd](a)
