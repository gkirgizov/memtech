"""The few integer-array ops the index needs, over torch (default; CPU now, CUDA later) or numpy.

`docs/graph-backends.md`: torch is the one library that runs on every target and will host the
scorer; the array API lacks top-k and scatter, so the fallback stays numpy-only.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any


class Torch:
    def __init__(self, device: str = "cpu"):
        import torch

        self.t = torch
        self.device = device

    def ints(self, values: Sequence[int]) -> Any:
        return self.t.as_tensor(list(values), dtype=self.t.int64, device=self.device)

    def zeros(self, n: int) -> Any:
        return self.t.zeros(n, dtype=self.t.int64, device=self.device)

    def argsort(self, a: Any) -> Any:
        return self.t.argsort(a, stable=True)

    def bincount(self, a: Any, n: int) -> Any:
        return self.t.bincount(a, minlength=n)

    def cumsum(self, a: Any) -> Any:
        return self.t.cumsum(a, 0)

    def cat(self, parts: Sequence[Any]) -> Any:
        return self.t.cat(list(parts))

    def unique(self, a: Any) -> Any:
        return self.t.unique(a)


class Numpy:
    def __init__(self):
        import numpy as np

        self.np = np

    def ints(self, values: Sequence[int]) -> Any:
        return self.np.asarray(list(values), dtype=self.np.int64)

    def zeros(self, n: int) -> Any:
        return self.np.zeros(n, dtype=self.np.int64)

    def argsort(self, a: Any) -> Any:
        return self.np.argsort(a, kind="stable")

    def bincount(self, a: Any, n: int) -> Any:
        return self.np.bincount(a, minlength=n)

    def cumsum(self, a: Any) -> Any:
        return self.np.cumsum(a)

    def cat(self, parts: Sequence[Any]) -> Any:
        return self.np.concatenate(list(parts))

    def unique(self, a: Any) -> Any:
        return self.np.unique(a)


def default() -> Torch | Numpy:
    try:
        return Torch()
    except ImportError:
        return Numpy()
