#!/usr/bin/env python3
"""Teste isolado de uma etapa Piper em CPU com corpus OmniVoice V2."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import smoke_piper_celia_v2 as smoke

smoke.DATA = ROOT / "data/experimentos/datasets/celia/piper-expressivo-v1-v2/auto-omni"
smoke.OUT = smoke.DATA / "smoke-piper-omni"

if __name__ == "__main__":
    smoke.main()
