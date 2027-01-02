import copy
import functools
import itertools
import threading
from collections.abc import Callable, Iterable, Mapping, Sequence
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

from voicewell.session.listener import LONGEST_STRETCH_SECONDS, RATE
from voicewell.session.listener.speech_models.eight_bits import put_in_eight_bits
from voicewell.shared.speech_models import NvidiaPrecision

__all__ = ["NUMBERS", "SIDE_BY_SIDE", "NvidiaEncoder", "NvidiaLlm"]

NUMBERS = torch.bfloat16
SIDE_BY_SIDE = 3
_ROWS_RECORDED = (1, SIDE_BY_SIDE)
_HEARS_BY_SECONDS = (0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, LONGEST_STRETCH_SECONDS)
_READS_BY_TOKENS = (16, 32, 64, 128)
_ONE_AT_A_TIME = threading.Lock()

type _Pass = Callable[[], torch.Tensor]


@dataclass(frozen=True)
class _Size:
    rows: int
    length: int


@dataclass(frozen=True)
class _Padded:
    sounds: torch.Tensor
    heard: torch.Tensor

    def holds(self, sounds: Sequence[torch.Tensor], *, frames: Sequence[int]) -> None:
        self.heard[:] = False
        for row, (sound, until) in enumerate(zip(sounds, frames, strict=True)):
            self.sounds[row, 0, : len(sound)] = sound
            self.sounds[row, 0, len(sound) :] = 0.0
            self.heard[row, :until] = True


class NvidiaEncoder:
    def __init__(self, folder: str, *, precision: NvidiaPrecision, device: torch.device) -> None:
        model = AutoModelForCTC.from_pretrained(folder, local_files_only=True, dtype=NUMBERS)
        _put_on(device, model, precision)
        self._ears = _RecordedEars(model.model.audio_tower, then=model.ctc_head, rows=_ROWS_RECORDED)

    def __call__(self, sounds: Sequence[torch.Tensor]) -> Sequence[torch.Tensor]:
        return [chances.float() for some in itertools.batched(sounds, SIDE_BY_SIDE) for chances in self._ears(some)]


class NvidiaLlm:
    def __init__(self, folder: str, *, precision: NvidiaPrecision, device: torch.device) -> None:
        self._model = AutoModelForMultimodalLM.from_pretrained(folder, local_files_only=True, dtype=NUMBERS)
        _put_on(device, self._model, precision)
        self._ears = _RecordedEars(self._model.model.audio_tower, then=self._remembered, rows=(1,))
        self._reader = _Reader(self._model)

    def __call__(self, sound: torch.Tensor) -> "_HeardSound":
        (remembered,) = self._ears([sound])
        return _HeardSound(self._reader, remembered)

    def _remembered(self, heard: torch.Tensor) -> torch.Tensor:
        cache = DynamicCache(config=self._model.config.text_config)
        self._model.model.language_model(
            inputs_embeds=self._model.model.multi_modal_projector(heard), cache=cache, use_cache=True
        )
        return torch.stack(_kept_in(cache), dim=1)


class _RecordedEars:
    def __init__(
        self, ears: OmniASRAudioModel, *, then: Callable[[torch.Tensor], torch.Tensor], rows: Sequence[int]
    ) -> None:
        self._ears, self._then = ears, then
        self._padded = self._room_for(_Size(max(rows), _samples(max(_HEARS_BY_SECONDS))))
        self._passes = _recorded(
            {
                _Size(count, samples): functools.partial(
                    self._hears,
                    _Padded(
                        self._padded.sounds[:count, :, :samples], self._padded.heard[:count, : _frames(ears, samples)]
                    ),
                )
                for count in rows
                for samples in map(_samples, _HEARS_BY_SECONDS)
            },
            device=ears.device,
        )

    def __call__(self, sounds: Sequence[torch.Tensor]) -> Sequence[torch.Tensor]:
        size = _room_enough(_Size(len(sounds), max(map(len, sounds))), self._passes)
        if size is None:
            return [self._alone(sound) for sound in sounds]
        frames = [_frames(self._ears, len(sound)) for sound in sounds]
        with _ONE_AT_A_TIME:
            self._padded.holds(sounds, frames=frames)
            heard = self._passes[size]()
            return [heard[row][..., :until, :].clone() for row, until in enumerate(frames)]

    def _alone(self, sound: torch.Tensor) -> torch.Tensor:
        whole = self._room_for(_Size(1, len(sound)))
        whole.holds([sound], frames=[_frames(self._ears, len(sound))])
        return self._hears(whole)[0]

    def _room_for(self, size: _Size) -> _Padded:
        return _Padded(
            torch.zeros(size.rows, 1, size.length, dtype=NUMBERS, device=self._ears.device),
            torch.zeros(size.rows, _frames(self._ears, size.length), dtype=torch.bool, device=self._ears.device),
        )

    def _hears(self, padded: _Padded) -> torch.Tensor:
        heard = padded.heard
        frames = self._ears.subsampling(padded.sounds).masked_fill(~heard[..., None], 0.0)
        frames = self._ears.encode_positions(frames)
        for layer in self._ears.layers:
            frames = layer(frames, attention_mask=heard[:, None, None].expand(-1, -1, frames.shape[1], -1))
        return self._then(self._ears.layer_norm(frames))


class _HeardSound:
    def __init__(self, reader: "_Reader", sound: torch.Tensor) -> None:
        self.sound = sound
        self._reader = reader
        self._read: Sequence[Sequence[int]] = ()

    def reads(self, rows: Sequence[Sequence[int]], *, after: int) -> Sequence[torch.Tensor]:
        before = [read[:after] for read in self._read] if after else [()] * len(rows)
        self._read = [(*read, *row) for read, row in zip(before, rows, strict=True)]
        return self._reader.reads(self, self._read, after=after)


class _Reader:
    def __init__(self, model: OmniASRForConditionalGeneration) -> None:
        self._model = model
        longest_sound = _frames(model.model.audio_tower, _samples(max(_HEARS_BY_SECONDS)))
        self._memory = _SetPlaces(model, _Size(SIDE_BY_SIDE, longest_sound + max(_READS_BY_TOKENS)))
        self._of: _HeardSound | None = None
        self._tokens = torch.zeros(SIDE_BY_SIDE, max(_READS_BY_TOKENS), dtype=torch.long, device=model.device)
        self._passes = _recorded(
            {
                _Size(rows, length): functools.partial(
                    self._pass, self._tokens[:rows, :length], memory=self._memory.first(rows)
                )
                for rows in _ROWS_RECORDED
                for length in _READS_BY_TOKENS
            },
            device=model.device,
        )

    def reads(self, heard: _HeardSound, rows: Sequence[Sequence[int]], *, after: int) -> Sequence[torch.Tensor]:
        frames = heard.sound.shape[-2]
        with _ONE_AT_A_TIME:
            known = after if self._of is heard else 0
            new = _side_by_side([row[known:] for row in rows])
            size = _room_enough(_Size(len(rows), new.shape[1]), self._passes)
            if size is not None and frames + known + size.length <= len(self._memory.places):
                if self._of is not heard:
                    self._memory.holds(heard.sound)
                    self._of = heard
                self._tokens[: len(rows), : new.shape[1]] = new
                self._memory.goes_to(frames + known)
                comes_next = self._passes[size]()
                return [
                    each[after - known : len(row) - known].clone() for row, each in zip(rows, comes_next, strict=False)
                ]
            self._of = None
        comes_next = self._reads_alone(heard, _side_by_side(rows))
        return [each[after : len(row)] for row, each in zip(rows, comes_next, strict=True)]

    def _reads_alone(self, heard: _HeardSound, tokens: torch.Tensor) -> torch.Tensor:
        rows, length = tokens.shape
        frames = heard.sound.shape[-2]
        memory = _SetPlaces(self._model, _Size(rows, frames + length))
        memory.holds(heard.sound)
        memory.goes_to(frames)
        return self._pass(tokens.to(self._model.device), memory=memory)

    def _pass(self, tokens: torch.Tensor, *, memory: "_SetPlaces") -> torch.Tensor:
        places = memory.next_places(tokens.shape[1])
        comes_next: torch.Tensor = self._model(
            input_ids=tokens,
            position_ids=places[None],
            attention_mask=(memory.places <= places[:, None])[None, None],
            cache=memory.cache,
        ).logits
        return comes_next.float()


class _SetPlaces:
    def __init__(self, model: OmniASRForConditionalGeneration, size: _Size) -> None:
        shape = model.model.language_model.config
        self.places = torch.arange(size.length, device=model.device)
        self.cache = StaticCache(config=shape, max_cache_len=size.length)
        self.cache.early_initialization(size.rows, shape.num_key_value_heads, shape.head_dim, NUMBERS, model.device)

    def first(self, rows: int) -> "_SetPlaces":
        some = copy.copy(self)
        some.cache = copy.copy(self.cache)
        some.cache.layers = [_first(layer, rows) for layer in _layers(self.cache)]
        return some

    def holds(self, sound: torch.Tensor) -> None:
        for kept, heard in zip(_kept_in(self.cache), sound, strict=True):
            kept[..., : heard.shape[-2], :] = heard

    def goes_to(self, place: int) -> None:
        for layer in _layers(self.cache):
            layer.cumulative_length.fill_(place)

    def next_places(self, count: int) -> torch.Tensor:
        return _layers(self.cache)[0].cumulative_length + self.places[:count]


def _layers(cache: StaticCache) -> Sequence[StaticLayer]:
    return [layer for layer in cache.layers if isinstance(layer, StaticLayer)]


def _first(layer: StaticLayer, rows: int) -> StaticLayer:
    assert layer.keys is not None, "the places were made before"
    assert layer.values is not None, "the places were made before"
    some = copy.copy(layer)
    some.keys, some.values = layer.keys[:rows], layer.values[:rows]
    return some


def _frames(ears: OmniASRAudioModel, samples: int) -> int:
    for width, step in zip(ears.config.conv_kernel, ears.config.conv_stride, strict=True):
        samples = (samples - width) // step + 1
    return samples


def _samples(seconds: float) -> int:
    return int(seconds * RATE)


def _room_enough(needed: _Size, recorded: Iterable[_Size]) -> _Size | None:
    enough = [size for size in recorded if size.rows >= needed.rows and size.length >= needed.length]
    return min(enough, key=lambda size: (size.rows, size.length), default=None)


def _side_by_side(rows: Sequence[Sequence[int]]) -> torch.Tensor:
    return torch.nn.utils.rnn.pad_sequence([torch.tensor(row, dtype=torch.long) for row in rows], batch_first=True)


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
def _recorded(passes: Mapping[_Size, _Pass], *, device: torch.device) -> Mapping[_Size, _Pass]:
    if device.type != "cuda":
        return passes
    largest_first = sorted(passes, key=lambda size: (size.rows, size.length), reverse=True)
    largest = passes[largest_first[0]]()
    torch.cuda.synchronize()
    with torch.cuda.stream(_shared_by_all().stream):
        recorded = {size: _as_one_launch(passes[size], into=largest) for size in largest_first}
    torch.cuda.empty_cache()
    return recorded


def _as_one_launch(run: _Pass, *, into: torch.Tensor) -> _Pass:
    graph = _new_graph()
    graph.capture_begin(_shared_by_all().memory)
    made = run()
    kept = into[: made.shape[0], ..., : made.shape[-2], :]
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
