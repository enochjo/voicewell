import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import mlx.core as mx
import numpy as np
import torch

from voicewell.shared.languages import SPEAKABLE, LanguageCode

__all__ = ["AppleEncoder", "AppleLlm", "Heard"]

_NUMBERS = mx.float16
_GROUP = 64
_EARS_BITS = 8
_LLM_BITS = 4
_NORMALIZED_GUARD = 1e-5
_SPARE_BYTES = 256 * 2**20

type _KeptSound = Sequence[tuple[mx.array, mx.array]]


@dataclass(frozen=True)
class _Linear:
    weight: mx.array
    scales: mx.array
    offsets: mx.array
    bias: mx.array | None
    bits: int

    def __call__(self, heard: mx.array) -> mx.array:
        written = mx.quantized_matmul(
            heard,
            self.weight,
            scales=self.scales,
            biases=self.offsets,
            transpose=True,
            group_size=_GROUP,
            bits=self.bits,
        )
        return written if self.bias is None else written + self.bias


@dataclass(frozen=True)
class _Norm:
    weight: mx.array
    bias: mx.array
    guard: float

    def __call__(self, heard: mx.array) -> mx.array:
        return mx.fast.layer_norm(heard, self.weight, self.bias, self.guard)


class _Weights:
    def __init__(self, folder: Path) -> None:
        mx.set_cache_limit(_SPARE_BYTES)
        self._kept: dict[str, mx.array] = mx.load(str(folder / "model.safetensors"))

    def plain(self, name: str) -> mx.array:
        weight = self._kept.pop(name).astype(_NUMBERS)
        mx.eval(weight)
        mx.clear_cache()
        return weight

    def linear(self, name: str, *, bits: int) -> _Linear:
        packed, scales, offsets = mx.quantize(self._kept.pop(f"{name}.weight"), group_size=_GROUP, bits=bits)
        scales, offsets = scales.astype(_NUMBERS), offsets.astype(_NUMBERS)
        mx.eval(packed, scales, offsets)
        mx.clear_cache()
        bias = f"{name}.bias"
        return _Linear(packed, scales, offsets, self.plain(bias) if bias in self._kept else None, bits)

    def norm(self, name: str, guard: float) -> _Norm:
        return _Norm(self.plain(f"{name}.weight"), self.plain(f"{name}.bias"), guard)

    def kernel(self, name: str) -> mx.array:
        kernel = self.plain(name).swapaxes(1, 2)
        mx.eval(kernel)
        return kernel


@dataclass(frozen=True)
class _Convolution:
    kernel: mx.array
    bias: mx.array
    stride: int
    norm: _Norm


@dataclass(frozen=True)
class _EarsLayer:
    norm: _Norm
    query: _Linear
    key: _Linear
    value: _Linear
    out: _Linear
    feed_norm: _Norm
    widen: _Linear
    narrow: _Linear


class _Ears:
    def __init__(self, weights: _Weights, folder: Path) -> None:
        config = _config(folder)["audio_config"]
        tower, guard = "model.audio_tower", config["layer_norm_eps"]
        self._heads = config["num_attention_heads"]
        self._convolutions = [
            _Convolution(
                weights.kernel(f"{at}.conv.weight"),
                weights.plain(f"{at}.conv.bias"),
                stride,
                weights.norm(f"{at}.layer_norm", _NORMALIZED_GUARD),
            )
            for number, stride in enumerate(config["conv_stride"])
            for at in [f"{tower}.subsampling.conv_layers.{number}"]
        ]
        self._norm_before = weights.norm(f"{tower}.subsampling.layer_norm", guard)
        self._projection = weights.linear(f"{tower}.subsampling.projection", bits=_EARS_BITS)
        self._places = weights.kernel(f"{tower}.encode_positions.conv.weight")
        self._places_bias = weights.plain(f"{tower}.encode_positions.conv.bias")
        self._place_groups = config["num_conv_pos_embedding_groups"]
        self._layers = [
            _EarsLayer(
                weights.norm(f"{at}.layer_norm", guard),
                *(weights.linear(f"{at}.attention.{part}_proj", bits=_EARS_BITS) for part in ("q", "k", "v", "out")),
                weights.norm(f"{at}.final_layer_norm", guard),
                weights.linear(f"{at}.feed_forward.intermediate_dense", bits=_EARS_BITS),
                weights.linear(f"{at}.feed_forward.output_dense", bits=_EARS_BITS),
            )
            for at in (f"{tower}.layers.{number}" for number in range(config["num_hidden_layers"]))
        ]
        self._norm_after = weights.norm(f"{tower}.layer_norm", guard)

    def __call__(self, sound: torch.Tensor) -> mx.array:
        samples = sound.numpy()
        level = np.sqrt(samples.var() + _NORMALIZED_GUARD)
        heard = mx.array((samples - samples.mean()) / level).astype(_NUMBERS)[None, :, None]
        for each in self._convolutions:
            heard = _gelu(each.norm(mx.conv1d(heard, each.kernel, stride=each.stride) + each.bias))
        heard = self._projection(self._norm_before(heard))
        padding = self._places.shape[1] // 2
        placed = mx.conv1d(heard, self._places, padding=padding, groups=self._place_groups)[:, :-1]
        heard = heard + _gelu(placed + self._places_bias)
        for layer in self._layers:
            before = layer.norm(heard)
            query, key, value = (_split(each(before), self._heads) for each in (layer.query, layer.key, layer.value))
            heard = heard + layer.out(_joined(_attended(query, key, value, mask=None)))
            heard = heard + layer.narrow(_gelu(layer.widen(layer.feed_norm(heard))))
        return self._norm_after(heard)


class AppleEncoder:
    def __init__(self, folder: str) -> None:
        weights = _Weights(Path(folder))
        self._ears = _Ears(weights, Path(folder))
        self._head = weights.linear("ctc_head", bits=_EARS_BITS)

    def __call__(self, sounds: Sequence[torch.Tensor]) -> list[torch.Tensor]:
        return [_as_torch(self._head(self._ears(sound))[0]) for sound in sounds]


@dataclass(frozen=True)
class _LlmLayer:
    norm: mx.array
    query: _Linear
    key: _Linear
    value: _Linear
    out: _Linear
    feed_norm: mx.array
    gate: _Linear
    widen: _Linear
    narrow: _Linear


@dataclass(frozen=True)
class Heard:
    sound: _KeptSound
    places: int
    last: mx.array


class AppleLlm:
    def __init__(self, folder: str, *, never_in: Mapping[LanguageCode, Sequence[int]], ends: int) -> None:
        weights, config = _Weights(Path(folder)), _config(Path(folder))
        text, llm = config["text_config"], "model.language_model"
        self._audio_token: int = config["audio_token_id"]
        self._heads, self._head_size = text["num_attention_heads"], text["head_dim"]
        self._guard, self._turning = text["rms_norm_eps"], text["rope_parameters"]["rope_theta"]
        self._ears = _Ears(weights, Path(folder))
        self._projection = weights.linear("model.multi_modal_projector", bits=_EARS_BITS)
        self._letters = weights.plain(f"{llm}.embed_tokens.weight")
        self._layers = [
            _LlmLayer(
                weights.plain(f"{at}.input_layernorm.weight"),
                *(weights.linear(f"{at}.self_attn.{part}_proj", bits=_LLM_BITS) for part in ("q", "k", "v", "o")),
                weights.plain(f"{at}.post_attention_layernorm.weight"),
                *(weights.linear(f"{at}.mlp.{part}_proj", bits=_LLM_BITS) for part in ("gate", "up", "down")),
            )
            for at in (f"{llm}.layers.{number}" for number in range(text["num_hidden_layers"]))
        ]
        self._norm = weights.plain(f"{llm}.norm.weight")
        self._head = weights.linear("lm_head", bits=_LLM_BITS)
        self._never_in = {language: mx.array(list(never)) for language, never in never_in.items()}
        self._ends = ends

    def heard(self, sound: torch.Tensor, prompts: Sequence[Sequence[int]]) -> list[Heard]:
        starts = prompts[0].index(self._audio_token)
        spoken = self._projection(self._ears(sound))
        before = self._letters[mx.array(prompts[0][:starts], dtype=mx.int32)][None]
        _, kept = self._through(mx.concatenate([before, spoken], axis=1), ())
        ends = starts + spoken.shape[1]
        return [self._asked(kept, prompt, already=ends) for prompt in prompts]

    def _asked(self, sound: _KeptSound, prompt: Sequence[int], *, already: int) -> Heard:
        states, kept = self._through(self._letters[mx.array(prompt[already:])][None], sound)
        return Heard(kept, len(prompt), states[:, -1:])

    def corrected(
        self,
        heard: Heard,
        draft: Sequence[int],
        language: LanguageCode,
        *,
        most: int,
        follows: Callable[[Sequence[int]], Sequence[int]],
    ) -> list[int]:
        written, agreed = list(draft), 0
        for _ in range(most):
            chances, states, kept = self._read(heard, written[agreed:])
            chances[:, self._never_in[language]] = -mx.inf
            likeliest: list[int] = mx.argmax(chances, axis=-1).tolist()
            told = [*written[agreed:], self._ends]
            differs = next((n for n, letter in enumerate(told) if likeliest[n] != letter), None)
            if differs is None:
                break
            agreed += differs
            if likeliest[differs] == self._ends:
                return written[:agreed]
            to = heard.places + differs
            heard = Heard([(k[:, :, :to], v[:, :, :to]) for k, v in kept], to, states[:, differs : differs + 1])
            so_far = [*written[:agreed], likeliest[differs]]
            written = [*so_far, *follows(so_far)]
        return written

    def fit(self, heard: Heard, words: Sequence[int]) -> float:
        chances, _, _ = self._read(heard, words)
        letters = mx.array([*words, self._ends])
        return float(mx.take_along_axis(chances, letters[:, None], axis=-1).sum().item())

    def _read(self, heard: Heard, letters: Sequence[int]) -> tuple[mx.array, mx.array, _KeptSound]:
        states, kept = heard.last, heard.sound
        if letters:
            written, kept = self._through(self._letters[mx.array(list(letters))][None], heard.sound)
            states = mx.concatenate([states, written], axis=1)
        likely = self._head(states)[0].astype(mx.float32)
        return likely - mx.logsumexp(likely, axis=-1, keepdims=True), states, kept

    def _through(self, heard: mx.array, before: _KeptSound) -> tuple[mx.array, _KeptSound]:
        kept = []
        for number, layer in enumerate(self._layers):
            normed = mx.fast.rms_norm(heard, layer.norm, self._guard)
            query, key, value = (_split(each(normed), self._heads) for each in (layer.query, layer.key, layer.value))
            already = before[number][0].shape[2] if before else 0
            query, key = self._turned(query, already), self._turned(key, already)
            if before:
                key = mx.concatenate([before[number][0], key], axis=2)
                value = mx.concatenate([before[number][1], value], axis=2)
            kept.append((key, value))
            heard = heard + layer.out(_joined(_attended(query, key, value, mask="causal")))
            normed = mx.fast.rms_norm(heard, layer.feed_norm, self._guard)
            gate = layer.gate(normed)
            heard = heard + layer.narrow(gate * mx.sigmoid(gate) * layer.widen(normed))
        states = mx.fast.rms_norm(heard, self._norm, self._guard)
        mx.eval(states, *(each for pair in kept for each in pair))
        return states, kept

    def _turned(self, heads: mx.array, already: int) -> mx.array:
        return mx.fast.rope(heads, self._head_size, traditional=False, base=self._turning, scale=1.0, offset=already)


def _config(folder: Path) -> dict:
    return json.loads((folder / "config.json").read_text(encoding="utf-8"))


def _gelu(heard: mx.array) -> mx.array:
    return heard * (1 + mx.erf(heard / 2**0.5)) / 2


def _split(heard: mx.array, heads: int) -> mx.array:
    return heard.reshape(*heard.shape[:2], heads, -1).swapaxes(1, 2)


def _joined(heads: mx.array) -> mx.array:
    return heads.swapaxes(1, 2).flatten(2)


def _attended(query: mx.array, key: mx.array, value: mx.array, *, mask: str | None) -> mx.array:
    return mx.fast.scaled_dot_product_attention(query, key, value, scale=query.shape[-1] ** -0.5, mask=mask)


def _as_torch(written: mx.array) -> torch.Tensor:
    return torch.from_numpy(np.array(written.astype(mx.float32)))
