from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import mlx.core as mx
import torch

from voicewell.session.listener.apple.parts import (
    NUMBERS,
    Attention,
    Heads,
    Turning,
    Weights,
    as_mlx,
    as_torch,
    config_in,
    gelu,
)
from voicewell.shared.speech_models import Precision
from voicewell.shared.wire import read_others

__all__ = ["AppleEncoder", "AppleLlm"]

_CONVOLUTION_GUARD = 1e-5

_BITS: Mapping[Precision, int | None] = {"half": None, "8-bit": 8, "4-bit": 4}


@dataclass(frozen=True)
class _EarsShape:
    num_hidden_layers: int
    num_attention_heads: int
    layer_norm_eps: float
    conv_stride: tuple[int, ...]
    num_conv_pos_embedding_groups: int


@dataclass(frozen=True)
class _LlmShape:
    num_hidden_layers: int
    num_attention_heads: int
    head_dim: int
    rms_norm_eps: float
    rope_parameters: Turning


@dataclass(frozen=True)
class _EncoderShape:
    audio_config: _EarsShape


@dataclass(frozen=True)
class _WholeShape:
    audio_config: _EarsShape
    text_config: _LlmShape


class AppleEncoder:
    def __init__(self, folder: str, *, precision: Precision) -> None:
        weights, shape = Weights(folder, _BITS[precision]), read_others(config_in(folder), _EncoderShape)
        self._ears = _Ears(weights, shape.audio_config)
        self._head = weights.linear("ctc_head")

    def __call__(self, sounds: Sequence[torch.Tensor]) -> Sequence[torch.Tensor]:
        return [as_torch(self._head(self._ears(sound))[0]) for sound in sounds]


class AppleLlm:
    def __init__(self, folder: str, *, precision: Precision) -> None:
        weights, shape = Weights(folder, _BITS[precision]), read_others(config_in(folder), _WholeShape)
        llm, self._shape = "model.language_model", shape.text_config
        self._ears = _Ears(weights, shape.audio_config)
        self._projection = weights.linear("model.multi_modal_projector")
        self._letters = weights.plain(f"{llm}.embed_tokens.weight")
        self._layers = [
            _LlmLayer(weights, f"{llm}.layers.{number}", self._shape) for number in range(self._shape.num_hidden_layers)
        ]
        self._norm = weights.plain(f"{llm}.norm.weight")
        self._head = weights.linear("lm_head")

    def __call__(self, sound: torch.Tensor) -> "_Remembered":
        nothing = mx.zeros((1, self._shape.num_attention_heads, 0, self._shape.head_dim), dtype=NUMBERS)
        before = [_Kept(nothing, nothing)] * len(self._layers)
        kept = self._through(self._projection(self._ears(sound)), before).kept
        mx.eval([[each.keys, each.values] for each in kept])
        return _Remembered(self, kept)

    def reads(self, rows: Sequence[Sequence[int]], before: "Sequence[_Kept]") -> "_Read":
        passed = self._through(self._letters[mx.array([[*row] for row in rows])], before)
        states = mx.fast.rms_norm(passed.states, self._norm, self._shape.rms_norm_eps)
        return _Read(self._head(states), passed.kept)

    def _through(self, states: mx.array, before: "Sequence[_Kept]") -> "_Passed":
        kept = list[_Kept]()
        for layer, already in zip(self._layers, before, strict=True):
            passed = layer(states, already)
            states = passed.states
            kept += passed.kept
        return _Passed(states, kept)


class _Remembered:
    def __init__(self, llm: AppleLlm, sound: "Sequence[_Kept]") -> None:
        self._llm = llm
        self._sound = sound
        self._kept = sound

    def reads(self, rows: Sequence[Sequence[int]], *, after: int) -> Sequence[torch.Tensor]:
        before = self._kept if after else [each.for_rows(len(rows)) for each in self._sound]
        longest = max(map(len, rows))
        padded = [[*row[after:], *[0] * (longest - len(row))] for row in rows]
        read = self._llm.reads(padded, [each.first(self._sound[0].places + after) for each in before])
        comes_next = [as_torch(each[: len(row) - after]) for row, each in zip(rows, read.comes_next, strict=True)]
        self._kept = read.kept
        return comes_next


@dataclass(frozen=True)
class _Kept:
    keys: mx.array
    values: mx.array

    @property
    def places(self) -> int:
        return self.keys.shape[2]

    def then(self, more: "_Kept") -> "_Kept":
        return _Kept(mx.concatenate([self.keys, more.keys], axis=2), mx.concatenate([self.values, more.values], axis=2))

    def for_rows(self, rows: int) -> "_Kept":
        return _Kept(*(mx.broadcast_to(each, (rows, *each.shape[1:])) for each in (self.keys, self.values)))

    def first(self, places: int) -> "_Kept":
        return _Kept(self.keys[:, :, :places], self.values[:, :, :places])


@dataclass(frozen=True)
class _Read:
    comes_next: mx.array
    kept: Sequence[_Kept]


@dataclass(frozen=True)
class _Passed:
    states: mx.array
    kept: Sequence[_Kept]


class _LlmLayer:
    def __init__(self, weights: Weights, at: str, shape: _LlmShape) -> None:
        self._shape = shape
        self._norm = weights.plain(f"{at}.input_layernorm.weight")
        self._attention = Attention(weights, f"{at}.self_attn", out="o", heads=shape.num_attention_heads)
        self._feed_norm = weights.plain(f"{at}.post_attention_layernorm.weight")
        self._gate, self._widen, self._narrow = (
            weights.linear(f"{at}.mlp.{part}_proj") for part in ("gate", "up", "down")
        )

    def __call__(self, states: mx.array, before: _Kept) -> _Passed:
        turning = self._shape.rope_parameters
        heads = self._attention.heads(mx.fast.rms_norm(states, self._norm, self._shape.rms_norm_eps))
        kept = before.then(_Kept(turning.turned(heads.keys, already=before.places), heads.values))
        query = turning.turned(heads.queries, already=before.places)
        attended = states + self._attention(Heads(query, kept.keys, kept.values), mask="causal")
        normed = mx.fast.rms_norm(attended, self._feed_norm, self._shape.rms_norm_eps)
        gate = self._gate(normed)
        return _Passed(attended + self._narrow(gate * mx.sigmoid(gate) * self._widen(normed)), [kept])


class _Ears:
    def __init__(self, weights: Weights, shape: _EarsShape) -> None:
        tower = "model.audio_tower"
        self._convolutions = [
            _Convolution(weights, f"{tower}.subsampling.conv_layers.{number}", stride)
            for number, stride in enumerate(shape.conv_stride)
        ]
        self._norm_before = weights.norm(f"{tower}.subsampling.layer_norm", shape.layer_norm_eps)
        self._projection = weights.linear(f"{tower}.subsampling.projection")
        self._places = weights.kernel(f"{tower}.encode_positions.conv.weight")
        self._places_bias = weights.plain(f"{tower}.encode_positions.conv.bias")
        self._place_groups = shape.num_conv_pos_embedding_groups
        self._layers = [
            _EarsLayer(weights, f"{tower}.layers.{number}", shape) for number in range(shape.num_hidden_layers)
        ]
        self._norm_after = weights.norm(f"{tower}.layer_norm", shape.layer_norm_eps)

    def __call__(self, sound: torch.Tensor) -> mx.array:
        states = as_mlx(sound)[None, :, None]
        for convolution in self._convolutions:
            states = convolution(states)
        states = self._projection(self._norm_before(states))
        padding = self._places.shape[1] // 2
        placed = mx.conv1d(states, self._places, padding=padding, groups=self._place_groups)[:, :-1]
        heard = states + gelu(placed + self._places_bias)
        for layer in self._layers:
            heard = layer(heard)
        return self._norm_after(heard)


class _Convolution:
    def __init__(self, weights: Weights, at: str, stride: int) -> None:
        self._kernel, self._bias = weights.kernel(f"{at}.conv.weight"), weights.plain(f"{at}.conv.bias")
        self._norm = weights.norm(f"{at}.layer_norm", _CONVOLUTION_GUARD)
        self._stride = stride

    def __call__(self, states: mx.array) -> mx.array:
        return gelu(self._norm(mx.conv1d(states, self._kernel, stride=self._stride) + self._bias))


class _EarsLayer:
    def __init__(self, weights: Weights, at: str, shape: _EarsShape) -> None:
        self._norm = weights.norm(f"{at}.layer_norm", shape.layer_norm_eps)
        self._attention = Attention(weights, f"{at}.attention", out="out", heads=shape.num_attention_heads)
        self._feed_norm = weights.norm(f"{at}.final_layer_norm", shape.layer_norm_eps)
        self._widen = weights.linear(f"{at}.feed_forward.intermediate_dense")
        self._narrow = weights.linear(f"{at}.feed_forward.output_dense")

    def __call__(self, states: mx.array) -> mx.array:
        attended = states + self._attention(self._attention.heads(self._norm(states)), mask=None)
        return attended + self._narrow(gelu(self._widen(self._feed_norm(attended))))
