"""Avaliação WER/CER via serviço local Tagarela (somente PT-BR)."""
import argparse
import importlib.util
import json
import re
import unicodedata
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "experimentos" / "benchmarks" / "replicando-fusao-omnivoice"
DEFAULT_URL = "http://127.0.0.1:8011/v1/audio/transcriptions"


def normalize(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def distance(a, b):
    prev = list(range(len(b)+1))
    for i, x in enumerate(a, 1):
        row = [i]
        for j, y in enumerate(b, 1):
            row.append(min(row[-1]+1, prev[j]+1, prev[j-1]+(x != y)))
        prev = row
    return prev[-1]


def error_rates(expected, actual):
    a, b = normalize(expected), normalize(actual)
    words = a.split()
    wer = distance(words, b.split()) / max(1, len(words))
    cer = distance(list(a), list(b)) / max(1, len(a))
    return round(wer, 5), round(cer, 5)


def transcribe(path, url, model):
    boundary = "OmniBench" + uuid.uuid4().hex
    parts = []
    for name, value in (("model", model), ("language", "pt")):
        parts.append(("--"+boundary+"\r\nContent-Disposition: form-data; name=\""+name+"\"\r\n\r\n"+value+"\r\n").encode())
    parts.append(("--"+boundary+"\r\nContent-Disposition: form-data; name=\"file\"; filename=\"sample.wav\"\r\nContent-Type: audio/wav\r\n\r\n").encode())
    body = b"".join(parts) + path.read_bytes() + b"\r\n--"+boundary.encode()+b"--\r\n"
    req = urllib.request.Request(url, data=body,
        headers={"Content-Type": "multipart/form-data; boundary="+boundary}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        result = json.loads(resp.read())
    if not isinstance(result.get("text"), str):
        raise ValueError("Transcrição não retornou texto")
    return result["text"]


def persist(rows):
    path = OUT / "results.json"
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    spec = importlib.util.spec_from_file_location("fusion_runner", Path(__file__).with_name("runner.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.OUT = OUT
    mod.persist(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--model", default="tagarela-q2-int8")
    parser.add_argument("--limit", type=int, default=0, help="0 = todos")
    parser.add_argument("--pair", choices=("feminino", "masculino"))
    args = parser.parse_args()
    global OUT
    if args.pair:
        OUT = OUT / "pairs" / args.pair
    if not args.url.startswith("http://127.0.0.1:"):
        parser.error("Somente endpoint local 127.0.0.1 autorizado")
    rows = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
    count = 0
    for row in rows:
        if row.get("status") != "ok" or row.get("metrics", {}).get("wer") is not None:
            continue
        path = OUT / row.get("audio", "")
        if not path.is_file() or not path.stat().st_size > 44:
            continue
        try:
            actual = transcribe(path, args.url, args.model)
            wer, cer = error_rates(row["text"], actual)
            row.setdefault("metrics", {}).update(wer=wer, cer=cer)
            row["transcription"] = actual
            row["asr_model"] = args.model
            print(row["run_key"], "WER", wer, "CER", cer, flush=True)
        except Exception as exc:
            row["asr_error"] = str(exc)
            print(row["run_key"], "ASR_ERROR", exc, flush=True)
        count += 1
        if count % 10 == 0:
            persist(rows)
        if args.limit and count >= args.limit:
            break
    persist(rows)
    print("ASR inspected:", count)


if __name__ == "__main__":
    main()
