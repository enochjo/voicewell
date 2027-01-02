import functools
import math
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

import torch
from transformers import (
    AutoModelForCTC,
    AutoModelForMultimodalLM,
    Cache,
    DynamicCache,
    OmniASRAudioModel,
    OmniASRForConditionalGeneration,
    StaticCache,
)
from transformers.cache_utils import CacheLayerMixin, StaticLayer

from voicewell.session.listener import RATE
from voicewell.session.listener.speech_models.eight_bits import put_in_eight_bits
from voicewell.shared.speech_models import NvidiaPrecision

__all__ = ["NUMBERS", "NvidiaEncoder", "NvidiaLlm"]

NUMBERS = torch.bfloat16
_HEARS_BY_SAMPLES = RATE // 2
_MOST_SAMPLES_RECORDED = 19 * _HEARS_BY_SAMPLES
_READS_BY_TOKENS = (16, 64, 192)
_PLACES_TO_REMEMBER = 512
_ONE_AT_A_TIME = threading.Lock()

type _Pass = Callable[[], torch.Tensor]


@dataclass(frozen=True)
class _Padded:
    sound: torch.Tensor
    heard: torch.Tensor

    def holds(self, sound: torch.Tensor, *, frames: int) -> None:
        self.sound.zero_()
        self.sound[0, 0, : len(sound)] = sound
        self.heard[:] = False
        self.heard[:, :frames] = True


class NvidiaEncoder:
    def __init__(self, folder: str, *, precision: NvidiaPrecision, device: torch.device) -> None:
        model = AutoModelForCTC.from_pretrained(folder, local_files_only=True, dtype=NUMBERS)
        _put_on(device, model, precision)
        self._ears = _RecordedEars(model.model.audio_tower, then=model.ctc_head)

    def __call__(self, sounds: Sequence[torch.Tensor]) -> Sequence[torch.Tensor]:
        return [self._ears(sound)[0].float() for sound in sounds]


class NvidiaLlm:
    def __init__(self, folder: str, *, precision: NvidiaPrecision, device: torch.device) -> None:
        self._model = AutoModelForMultimodalLM.from_pretrained(folder, local_files_only=True, dtype=NUMBERS)
        _put_on(device, self._model, precision)
        self._ears = _RecordedEars(self._model.model.audio_tower, then=self._remembered)
        self._reader = _Reader(self._model)

    def __call__(self, sound: torch.Tensor) -> "_HeardSound":
        return _HeardSound(self._reader, self._ears(sound))

    def _remembered(self, heard: torch.Tensor) -> torch.Tensor:
        cache = DynamicCache(config=self._model.config.text_config)
        self._model.model.language_model(
            inputs_embeds=self._model.model.multi_modal_projector(heard), cache=cache, use_cache=True
        )
        return torch.stack(_kept_in(cache))


class _RecordedEars:
    def __init__(self, ears: OmniASRAudioModel, *, then: Callable[[torch.Tensor], torch.Tensor]) -> None:
        self._ears, self._then = ears, then
        self._padded = self._room_for(_MOST_SAMPLES_RECORDED)
        self._passes = _recorded(
            {
                samples: functools.partial(
                    self._hears,
                    _Padded(self._padded.sound[..., :samples], self._padded.heard[:, : self._frames(samples)]),
                )
                for samples in range(_HEARS_BY_SAMPLES, _MOST_SAMPLES_RECORDED + 1, _HEARS_BY_SAMPLES)
            },
            device=ears.device,
        )

    def __call__(self, sound: torch.Tensor) -> torch.Tensor:
        frames = self._frames(len(sound))
        samples = math.ceil(len(sound) / _HEARS_BY_SAMPLES) * _HEARS_BY_SAMPLES
        if samples not in self._passes:
            whole = self._room_for(len(sound))
            whole.holds(sound, frames=frames)
            return self._hears(whole)
        with _ONE_AT_A_TIME:
            self._padded.holds(sound, frames=frames)
            return self._passes[samples]()[..., :frames, :].clone()

    def _room_for(self, samples: int) -> _Padded:
        return _Padded(
            torch.zeros(1, 1, samples, dtype=NUMBERS, device=self._ears.device),
            torch.zeros(1, self._frames(samples), dtype=torch.bool, device=self._ears.device),
        )

    def _frames(self, samples: int) -> int:
        for width, step in zip(self._ears.config.conv_kernel, self._ears.config.conv_stride, strict=True):
            samples = (samples - width) // step + 1
        return samples

    def _hears(self, padded: _Padded) -> torch.Tensor:
        heard = padded.heard
        frames = self._ears.subsampling(padded.sound).masked_fill(~heard[..., None], 0.0)
        frames = self._ears.encode_positions(frames)
        for layer in self._ears.layers:
            frames = layer(frames, attention_mask=heard[:, None, None].expand(-1, -1, frames.shape[1], -1))
        return self._then(self._ears.layer_norm(frames))


class _HeardSound:
    def __init__(self, reader: "_Reader", sound: torch.Tensor) -> None:
        self.sound = sound
        self._reader = reader
        self._read: Sequence[int] = ()

    def reads(self, tokens: Sequence[int], *, after: int) -> torch.Tensor:
        self._read = [*self._read[:after], *tokens]
        return self._reader.reads(self, self._read, after=after)


class _Reader:
    def __init__(self, model: OmniASRForConditionalGeneration) -> None:
        self._model = model
        self._memory = _SetPlaces(model, places=_PLACES_TO_REMEMBER)
        self._of: _HeardSound | None = None
        self._tokens = torch.zeros(1, max(_READS_BY_TOKENS), dtype=torch.long, device=model.device)
        self._passes = _recorded(
            {
                length: functools.partial(self._pass, self._tokens[:, :length], memory=self._memory)
                for length in _READS_BY_TOKENS
            },
            device=model.device,
        )

    def reads(self, heard: _HeardSound, tokens: Sequence[int], *, after: int) -> torch.Tensor:
        frames = heard.sound.shape[-2]
        with _ONE_AT_A_TIME:
            known = after if self._of is heard else 0
            new = torch.tensor([tokens[known:]])
            length = next((length for length in _READS_BY_TOKENS if length >= new.shape[1]), _PLACES_TO_REMEMBER)
            if frames + known + length <= _PLACES_TO_REMEMBER:
                if self._of is not heard:
                    self._memory.holds(heard.sound)
                    self._of = heard
                self._tokens[:, : new.shape[1]] = new
                self._memory.goes_to(frames + known)
                return self._passes[length]()[after - known : new.shape[1]].clone()
            self._of = None
        return self._reads_alone(heard, tokens)[after:]

    def _reads_alone(self, heard: _HeardSound, tokens: Sequence[int]) -> torch.Tensor:
        frames = heard.sound.shape[-2]
        memory = _SetPlaces(self._model, places=frames + len(tokens))
        memory.holds(heard.sound)
        memory.goes_to(frames)
        return self._pass(torch.tensor([[*tokens]], device=self._model.device), memory=memory)

    def _pass(self, tokens: torch.Tensor, *, memory: "_SetPlaces") -> torch.Tensor:
        places = memory.next_places(tokens.shape[1])
        written = self._model(
            input_ids=tokens,
            position_ids=places[None],
            attention_mask=(memory.places <= places[:, None])[None, None],
            cache=memory.cache,
        )
        comes_next: torch.Tensor = written.logits[0].float()
        return comes_next


class _SetPlaces:
    def __init__(self, model: OmniASRForConditionalGeneration, *, places: int) -> None:
        shape = model.model.language_model.config
        self.places = torch.arange(places, device=model.device)
        self.cache = StaticCache(config=shape, max_cache_len=places)
        self.cache.early_initialization(1, shape.num_key_value_heads, shape.head_dim, NUMBERS, model.device)
        self._reached = [layer.cumulative_length for layer in self.cache.layers if isinstance(layer, StaticLayer)]

    def holds(self, sound: torch.Tensor) -> None:
        for kept, heard in zip(_kept_in(self.cache), sound, strict=True):
            kept[..., : heard.shape[-2], :] = heard

    def goes_to(self, place: int) -> None:
        for reached in self._reached:
            reached.fill_(place)

    def next_places(self, count: int) -> torch.Tensor:
        return self._reached[0] + self.places[:count]


def _kept_in(cache: Cache) -> list[torch.Tensor]:
    layers = [layer for layer in cache.layers if isinstance(layer, CacheLayerMixin)]
    return [kept for layer in layers for kept in (layer.keys, layer.values) if kept is not None]


class _Graph(Protocol):
    def capture_begin(self, pool: object) -> None: ...

    def capture_end(self) -> None: ...

    def replay(self) -> None: ...


_new_graph: Callable[[], _Graph] = torch.cuda.CUDAGraph
_new_stream: Callable[[], torch.cuda.Stream] = torch.cuda.Stream
_new_memory: Callable[[], object] = torch.cuda.graph_pool_handle


@dataclass(frozen=True)
class _SharedByAll:
    stream: torch.cuda.Stream
    memory: object


@functools.cache
def _shared_by_all() -> _SharedByAll:
    return _SharedByAll(_new_stream(), _new_memory())


@torch.inference_mode()
def _recorded(passes: Mapping[int, _Pass], *, device: torch.device) -> Mapping[int, _Pass]:
    if device.type != "cuda":
        return passes
    longest_first = sorted(passes, reverse=True)
    longest = passes[longest_first[0]]()
    torch.cuda.synchronize()
    with torch.cuda.stream(_shared_by_all().stream):
        recorded = {length: _as_one_launch(passes[length], into=longest) for length in longest_first}
    torch.cuda.empty_cache()
    return recorded


def _as_one_launch(run: _Pass, *, into: torch.Tensor) -> _Pass:
    graph = _new_graph()
    graph.capture_begin(_shared_by_all().memory)
    made = run()
    kept = into[..., : made.shape[-2], :]
    kept.copy_(made)
    graph.capture_end()

    def again() -> torch.Tensor:
        graph.replay()
        return kept

    return again


def _put_on(device: torch.device, model: torch.nn.Module, precision: NvidiaPrecision) -> None:
    if precision == "8-bit":
        put_in_eight_bits(model)
    model.requires_grad_(requires_grad=False).to(device).eval()
