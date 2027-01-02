from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import mlx.core as mx
import numpy as np
import torch

__all__ = [
    "NUMBERS",
    "Attention",
    "Heads",
    "Linear",
    "Norm",
    "Turning",
    "Weights",
    "as_mlx",
    "as_torch",
    "config_in",
    "gelu",
]

NUMBERS = mx.float16
_GROUP = 64

type Linear = Callable[[mx.array], mx.array]


@dataclass(frozen=True)
class Heads:
    queries: mx.array
    keys: mx.array
    values: mx.array


class Attention:
    def __init__(self, weights: "Weights", at: str, *, out: str, heads: int) -> None:
        self._query, self._key, self._value, self._out = (
            weights.linear(f"{at}.{part}_proj") for part in ("q", "k", "v", out)
        )
        self._heads = heads

    def heads(self, states: mx.array) -> Heads:
        return Heads(*(self._split(each(states)) for each in (self._query, self._key, self._value)))

    def __call__(self, heads: Heads, *, mask: mx.array | str | None) -> mx.array:
        scale = heads.queries.shape[-1] ** -0.5
        attended = mx.fast.scaled_dot_product_attention(heads.queries, heads.keys, heads.values, scale=scale, mask=mask)
        return self._out(attended.swapaxes(1, 2).flatten(2))

    def _split(self, states: mx.array) -> mx.array:
        return states.reshape(*states.shape[:2], self._heads, -1).swapaxes(1, 2)


@dataclass(frozen=True)
class _WholeLinear:
    weight: mx.array
    bias: mx.array | None

    def __call__(self, states: mx.array) -> mx.array:
        written = states @ self.weight.T
        return written if self.bias is None else written + self.bias


@dataclass(frozen=True)
class _QuantizedLinear:
    weight: mx.array
    scales: mx.array
    offsets: mx.array
    bias: mx.array | None
    bits: int

    def __call__(self, states: mx.array) -> mx.array:
        written = mx.quantized_matmul(
            states,
            self.weight,
            scales=self.scales,
            biases=self.offsets,
            transpose=True,
            group_size=_GROUP,
            bits=self.bits,
        )
        return written if self.bias is None else written + self.bias


@dataclass(frozen=True)
class Norm:
    weight: mx.array
    bias: mx.array
    guard: float

    def __call__(self, states: mx.array) -> mx.array:
        return mx.fast.layer_norm(states, self.weight, self.bias, self.guard)


class Weights:
    def __init__(self, folder: str, bits: int | None) -> None:
        self._bits = bits
        mx.set_cache_limit(0)
        unread = mx.load(str(Path(folder) / "model.safetensors"))
        assert isinstance(unread, dict), "each weight in the file has a name"
        self._unread = unread

    def plain(self, name: str) -> mx.array:
        weight = self._unread.pop(name).astype(NUMBERS)
        mx.eval(weight)
        return weight

    def linear(self, name: str) -> Linear:
        bias = self.plain(f"{name}.bias") if f"{name}.bias" in self._unread else None
        if self._bits is None:
            return _WholeLinear(self.plain(f"{name}.weight"), bias)
        packed, scales, offsets = mx.quantize(self._unread.pop(f"{name}.weight"), group_size=_GROUP, bits=self._bits)
        scales, offsets = scales.astype(NUMBERS), offsets.astype(NUMBERS)
        mx.eval(packed, scales, offsets)
        return _QuantizedLinear(packed, scales, offsets, bias, self._bits)

    def norm(self, name: str, guard: float) -> Norm:
        return Norm(self.plain(f"{name}.weight"), self.plain(f"{name}.bias"), guard)

    def kernel(self, name: str) -> mx.array:
        kernel = self.plain(name).swapaxes(1, 2)
        mx.eval(kernel)
        return kernel


def config_in(folder: str) -> str:
    return (Path(folder) / "config.json").read_text(encoding="utf-8")


@partial(mx.compile, shapeless=True)
def gelu(states: mx.array) -> mx.array:
    return states * (1 + mx.erf(states / 2**0.5)) / 2


def as_torch(written: mx.array) -> torch.Tensor:
    return torch.from_numpy(np.array(written.astype(mx.float32)))


@dataclass(frozen=True)
class Turning:
    rope_theta: float

    def turned(self, heads: mx.array, *, already: int) -> mx.array:
        return mx.fast.rope(heads, heads.shape[-1], traditional=False, base=self.rope_theta, scale=1.0, offset=already)


def as_mlx(numbers: torch.Tensor) -> mx.array:
    return mx.array(numbers.numpy()).astype(NUMBERS)
