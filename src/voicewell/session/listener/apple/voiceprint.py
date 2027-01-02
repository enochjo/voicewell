from collections.abc import Mapping

import mlx.core as mx
import torch

from voicewell.session.listener.apple.parts import as_torch
from voicewell.shared.voiceprints import SPREAD_GUARD, filter_banks, weights_in

__all__ = ["AppleVoiceprint"]

_VARIANCE_GUARD = 1e-5
_BLOCKS = (3, 4, 6, 3)


class AppleVoiceprint:
    def __init__(self, file: str) -> None:
        weights = {name: mx.array(weight.numpy()) for name, weight in weights_in(file).items()}
        self._first = _EvenConvolution(weights, "conv1", norm="bn1", stride=1)
        self._blocks = [
            _Block(weights, f"layer{layer}.{block}", stride=2 if layer > 1 and block == 0 else 1)
            for layer, blocks in enumerate(_BLOCKS, start=1)
            for block in range(blocks)
        ]
        self._out, self._out_bias = weights["seg_1.weight"], weights["seg_1.bias"]

    def __call__(self, speech: torch.Tensor) -> torch.Tensor:
        heard = mx.maximum(self._first(mx.array(filter_banks(speech).T.numpy())[None, ..., None]), 0)
        for block in self._blocks:
            heard = block(heard)
        through_time = heard.transpose(0, 3, 1, 2)
        mean = through_time.mean(axis=-1).flatten(1)
        spread = mx.sqrt(mx.var(through_time, axis=-1, ddof=1) + SPREAD_GUARD).flatten(1)
        return as_torch((mx.concatenate([mean, spread], axis=1) @ self._out.T + self._out_bias)[0])


class _Block:
    def __init__(self, weights: Mapping[str, mx.array], at: str, *, stride: int) -> None:
        self._one = _EvenConvolution(weights, f"{at}.conv1", norm=f"{at}.bn1", stride=stride)
        self._other = _EvenConvolution(weights, f"{at}.conv2", norm=f"{at}.bn2", stride=1)
        narrows = f"{at}.shortcut.0.weight" in weights
        self._shortcut = (
            _EvenConvolution(weights, f"{at}.shortcut.0", norm=f"{at}.shortcut.1", stride=stride) if narrows else None
        )

    def __call__(self, heard: mx.array) -> mx.array:
        out = self._other(mx.maximum(self._one(heard), 0))
        return mx.maximum(out + (heard if self._shortcut is None else self._shortcut(heard)), 0)


class _EvenConvolution:
    def __init__(self, weights: Mapping[str, mx.array], at: str, *, norm: str, stride: int) -> None:
        scale = weights[f"{norm}.weight"] * mx.rsqrt(weights[f"{norm}.running_var"] + _VARIANCE_GUARD)
        self._kernel = (weights[f"{at}.weight"] * scale[:, None, None, None]).transpose(0, 2, 3, 1)
        self._bias = weights[f"{norm}.bias"] - weights[f"{norm}.running_mean"] * scale
        mx.eval(self._kernel, self._bias)
        self._stride, self._padding = stride, self._kernel.shape[1] // 2

    def __call__(self, heard: mx.array) -> mx.array:
        return mx.conv2d(heard, self._kernel, stride=self._stride, padding=self._padding) + self._bias
