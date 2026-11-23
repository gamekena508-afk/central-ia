"""Análise somente de metadados das referências do laboratório."""
from pathlib import Path
import soundfile as sf

ROOT=Path(__file__).resolve().parents[2]
dir=ROOT/"data/referencias-voz/oficiais-xtts-migradas"
names=["celia-oficial-v2.wav","voice_preview_blondie - intense woman.wav",
"voice_preview_lucas - engaging, captivating and kind_converted.wav",
"voice_preview_paulo becker - strong and sentimental_converted.wav",
"julian-pessoal.wav","kenanime.wav","andrea.wav","narradora.wav"]
import sys
from asr_score import transcribe
for name in names:
    try:
        info=sf.info(str(dir/name))
        print(f"{name}: {info.duration:.2f}s, {info.samplerate}Hz",flush=True)
        if "--asr" in sys.argv:
            print(" ASR:", transcribe(dir/name,"http://127.0.0.1:8011/v1/audio/transcriptions","tagarela-q2-int8"),flush=True)
    except Exception as exc:
        print(f"{name}: {exc}",flush=True)
