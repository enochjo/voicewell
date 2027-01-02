from collections.abc import Sequence
from dataclasses import dataclass

import mlx.core as mx
import torch

from voicewell.session.listener.apple.parts import (
    Attention,
    Heads,
    Turning,
    Weights,
    as_mlx,
    as_torch,
    config_in,
    gelu,
)
from voicewell.shared.wire import read_others

__all__ = ["AppleDiarizer"]

_NORM_GUARD = 1e-5


@dataclass(frozen=True)
class _TowerShape:
    num_hidden_layers: int
    num_attention_heads: int
    subsampling_factor: int
    rope_parameters: Turning


@dataclass(frozen=True)
class _Shape:
    audio_config: _TowerShape


class AppleDiarizer:
    def __init__(self, folder: str) -> None:
        weights, tower = Weights(folder, None), "model.audio_tower"
        shape = read_others(config_in(folder), _Shape).audio_config
        self._stacks = shape.subsampling_factor
        self._stacked = weights.linear(f"{tower}.embedder.projection")
        self._norm_before = weights.norm(f"{tower}.input_layer_norm", _NORM_GUARD)
        self._layers = [_Layer(weights, f"{tower}.layers.{number}", shape) for number in range(shape.num_hidden_layers)]
        self._norm_after = weights.norm(f"{tower}.layer_norm", _NORM_GUARD)
        self._projection = weights.linear("model.proj")
        self._finer = weights.kernel("model.upsampler.conv.weight")
        self._finer_bias = weights.plain("model.upsampler.conv.bias")
        self._dense, self._speakers = weights.linear("classifier.dense"), weights.linear("classifier.out_proj")
        self.silence = as_torch(weights.plain("silence_embeds"))

    def frames(self, view: torch.Tensor) -> torch.Tensor:
        return as_torch(self._stacked(as_mlx(view.reshape(len(view), view.shape[1] // self._stacks, -1))))

    def logits(self, frames: torch.Tensor, *, ends: Sequence[int]) -> torch.Tensor:
        is_heard = mx.arange(frames.shape[1])[None] < mx.array([*ends])[:, None]
        states = self._norm_before(as_mlx(frames))
        for layer in self._layers:
            states = layer(states, is_heard=is_heard[:, None, None])
        projected = self._projection(self._norm_after(states)) * is_heard[..., None]
        finer = mx.conv1d(projected, self._finer, padding=1) + self._finer_bias
        each_frame = finer.reshape(len(frames), -1, projected.shape[-1])
        return as_torch(self._speakers(mx.maximum(self._dense(mx.maximum(each_frame, 0)), 0)))


class _Layer:
    def __init__(self, weights: Weights, at: str, shape: _TowerShape) -> None:
        self._turning = shape.rope_parameters
        self._norm = weights.norm(f"{at}.layer_norm1", _NORM_GUARD)
        self._attention = Attention(weights, f"{at}.self_attn", out="o", heads=shape.num_attention_heads)
        self._feed_norm = weights.norm(f"{at}.layer_norm2", _NORM_GUARD)
        self._widen, self._narrow = weights.linear(f"{at}.mlp.fc1"), weights.linear(f"{at}.mlp.fc2")

    def __call__(self, states: mx.array, *, is_heard: mx.array) -> mx.array:
        heads = self._attention.heads(self._norm(states))
        query, key = (self._turning.turned(each, already=0) for each in (heads.queries, heads.keys))
        attended = states + self._attention(Heads(query, key, heads.values), mask=is_heard)
        return attended + self._narrow(gelu(self._widen(self._feed_norm(attended))))
