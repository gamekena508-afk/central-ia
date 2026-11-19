#!/usr/bin/env python3
"""JIT numba for Piper's monotonic VITS alignment on native Windows.

Matches the bundled Cython core.pyx without a Visual C++ build.
Use ONLY within an isolated Piper training process, never the TTS server.
"""
from __future__ import annotations

import sys
import types
import numpy as np
import torch
from numba import njit

@njit(cache=True)
def _align(paths, values, lens_y, lens_x):
    batch = paths.shape[0]
    for i in range(batch):
        ty = int(lens_y[i])
        tx = int(lens_x[i])
        if ty <= 0 or tx <= 0 or ty < tx:
            continue
        for y in range(ty):
            low = max(0, tx + y - ty)
            high = min(tx, y + 1)
            for x in range(low, high):
                if x == y or y == 0:
                    vcur = -1.0e9
                else:
                    vcur = values[i, y - 1, x]
                if x == 0:
                    vprev = 0.0 if y == 0 else -1.0e9
                else:
                    vprev = values[i, y - 1, x - 1]
                values[i, y, x] += max(vprev, vcur)
        index = tx - 1
        for y in range(ty - 1, -1, -1):
            paths[i, y, index] = 1
            if y > 0 and index != 0:
                if index == y or values[i, y - 1, index] < values[i, y - 1, index - 1]:
                    index -= 1

def maximum_path(neg_cent: torch.Tensor, mask: torch.Tensor):
    device, dtype = neg_cent.device, neg_cent.dtype
    values = neg_cent.detach().cpu().numpy().astype(np.float32)
    paths = np.zeros(values.shape, dtype=np.int32)
    ylen = mask.sum(1)[:, 0].detach().cpu().numpy().astype(np.int32)
    xlen = mask.sum(2)[:, 0].detach().cpu().numpy().astype(np.int32)
    _align(paths, values, ylen, xlen)
    return torch.from_numpy(paths).to(device=device, dtype=dtype)

def register():
    module = types.ModuleType("piper.train.vits.monotonic_align")
    module.maximum_path = maximum_path
    sys.modules[module.__name__] = module
    return module

if __name__ == "__main__":
    register()
    arr = torch.tensor([[[3., 0., 0.],[4., 0., 0.],[1., 2., 0.],[0., 4., 1.],[0., 0., 5.]]])
    mask = torch.ones_like(arr)
    out = maximum_path(arr, mask)
    assert torch.all(out.sum(2) == 1)
    assert torch.all(out.sum(1) > 0)
    print("MONOTONIC_ALIGN_FALLBACK_OK", out.tolist())
