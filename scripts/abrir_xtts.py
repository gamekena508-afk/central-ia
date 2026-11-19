"""Open XTTS inside Central IA or start its managed service for API clients."""
import argparse
import json
import time
import urllib.request
import webbrowser

from gerar_audio import BASE, ensure_central


def start_xtts():
    with urllib.request.urlopen(BASE + "/api/engines", timeout=10) as result:
        engine = next(item for item in json.load(result) if item["id"] == "xtts")
    if engine["state"] == "Desligado":
        request = urllib.request.Request(
            BASE + "/api/engines/xtts/start", data=b"{}",
            headers={"Content-Type": "application/json", "X-Central-UI": "1"},
        )
        with urllib.request.urlopen(request, timeout=15) as result:
            engine = json.load(result)
    for _ in range(90):
        if engine["state"] == "Ligado":
            return
        if engine["state"] != "Iniciando":
            break
        time.sleep(1)
        with urllib.request.urlopen(BASE + "/api/engines", timeout=10) as result:
            engine = next(item for item in json.load(result) if item["id"] == "xtts")
    raise RuntimeError("XTTS indisponível. Consulte os logs em Configurações da Central.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    ensure_central()
    if args.no_browser:
        start_xtts()
    elif not webbrowser.open(BASE + "/#xtts"):
        raise RuntimeError("Abra http://127.0.0.1:8877/#xtts no navegador.")
