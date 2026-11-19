#!/usr/bin/env python3
"""Piper OHF-Voice VITS trainer Windows com torch CUDA e alignment numba.

Reutiliza Piper nativo com .pyd espeakbridge já instalado, injeta fallback
monotonic alinhamento em vez de exigir um build MSVC/Cython.
"""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "data/experimentos/benchmarks/celia-piper-expressivo-v1/20261118"
PIPER_SITE = LIB / "piper-env/Lib/site-packages"
TRAIN_DEPS = LIB / "train-deps"

for directory in [str(PIPER_SITE), str(TRAIN_DEPS)]:
    if directory not in sys.path:
        sys.path.insert(0, directory)

from piper_monotonic_win import register
register()
from piper.train.__main__ import main

if __name__=="__main__":
    main()
