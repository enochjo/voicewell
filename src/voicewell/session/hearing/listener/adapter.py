import asyncio
import functools
import itertools
import logging
import math
import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
import numpy.typing as npt
import torch
from transformers import (
    AutoModelForAudioFrameClassification,
    AutoModelForCTC,
    AutoModelForMultimodalLM,
    AutoProcessor,
    BatchFeature,
    PreTrainedTokenizerBase,
)
from transformers.models.nemotron3_diarization.configuration_nemotron3_diarization import (
    Nemotron3DiarizationStreamingConfig,
)
from transformers.models.nemotron3_diarization.modeling_nemotron3_diarization import (
    Nemotron3DiarizationForAudioFrameClassification,
    Nemotron3DiarizationSpeakerCache,
)
from transformers.models.nemotron3_diarization.processing_nemotron3_diarization import (
    Nemotron3DiarizationProcessor,
)

from voicewell.session.hearing.listener import RATE, DiarizerStep, Heard, Streaming, Stretch
from voicewell.session.hearing.listener.voiceprint_model import VoiceprintModel
from voicewell.shared.languages import may_be_heard

log = logging.getLogger(__name__)

_LIVE_MODEL = "hf-audio/omniasr-ctc-3b-v2"
_LIVE_MODEL_REVISION = "e7483763385b84177e31d6c211ba6e95b3be1688"
_SETTLING_MODEL = "hf-audio/omniasr-llm-1b-v2"
_SETTLING_MODEL_REVISION = "c1cfc34cf1a37a0e984299d5f079cced85daea57"
_MOST_TOKENS = 200

_DIARIZER = "nvidia/Nemotron-3-Diarization"
_DIARIZER_REVISION = "52a432672732425e4c19765b9fec9b5810e6f4ba"
_DIARIZER_MODE = "low_latency"
_DIARIZER_LOG_GUARD = 2**-24

_AT_ONCE = 8
_PRECISION = torch.bfloat16
_LOUDEST = 0.5
_CGROUPS = Path("/sys/fs/cgroup")


class GpuListener:
    def __init__(self) -> None:
        if not torch.cuda.is_available():
            sys.exit(
                "The GPU listener can't start: PyTorch finds no working GPU on this machine, and the models never run "
                "on a CPU"
            )
        torch.set_num_threads(_cores_offered())
        device = torch.device("cuda")
        self._live_words = _LiveWords(device)
        self._settled_words = _SettledWords(device)
        self._diarizer = _Diarizer(device)
        self._voiceprint = VoiceprintModel(device)
        self._device = device

    @property
    def streaming(self) -> Streaming:
        return self._diarizer.streaming

    async def who_talks(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        return await asyncio.to_thread(self._diarizer, steps)

    async def live(self, stretches: Sequence[Stretch]) -> list[Heard]:
        return await asyncio.to_thread(self._heard, [[stretch] for stretch in stretches], [self._live_words])

    async def settled(self, turns: Sequence[Sequence[Stretch]]) -> list[Heard]:
        return await asyncio.to_thread(self._heard, turns, [self._live_words, self._settled_words])

    def forget(self, recording: str) -> None:
        self._diarizer.forget(recording)

    @torch.inference_mode()
    def _heard(
        self, turns: Sequence[Sequence[Stretch]], passes: Sequence[Callable[[Sequence[torch.Tensor]], list[str]]]
    ) -> list[Heard]:
        sounds = [_as_loud(stretch.samples) for turn in turns for stretch in turn]
        batches = [sounds[start : start + _AT_ONCE] for start in range(0, len(sounds), _AT_ONCE)]
        written = [[words for batch in batches for words in hear(batch)] for hear in passes]
        alone = [_as_loud(stretch.samples_alone) for turn in turns for stretch in turn]
        voices = torch.stack([self._voiceprint(sound.to(self._device)) for sound in alone]).cpu()
        ends = list(itertools.accumulate(len(turn) for turn in turns))
        heard = []
        for start, end in zip([0, *ends], ends, strict=False):
            hearings = tuple(words for each in written for words in each[start:end] if words)
            voice = torch.nn.functional.normalize(voices[start:end], dim=1).mean(dim=0)
            heard.append(Heard(hearings, tuple(voice.tolist())))
        return heard


def _as_loud(samples: torch.Tensor) -> torch.Tensor:
    return samples / samples.abs().max().clamp(min=1e-6) * _LOUDEST


class _WordsProcessor(Protocol):
    tokenizer: PreTrainedTokenizerBase

    def __call__(self, sounds: Sequence[npt.NDArray[np.float32]], **_options: str | int | bool) -> BatchFeature: ...

    def apply_transcription_request(self, sounds: Sequence[npt.NDArray[np.float32]]) -> BatchFeature: ...

    def decode(self, tokens: torch.Tensor, **_options: bool) -> list[str]: ...


class _LiveWords:
    def __init__(self, device: torch.device) -> None:
        self._device = device
        self._processor = _processor(_LIVE_MODEL, revision=_LIVE_MODEL_REVISION)
        self._model = AutoModelForCTC.from_pretrained(_LIVE_MODEL, revision=_LIVE_MODEL_REVISION, dtype=_PRECISION)
        self._model.to(device).eval()
        self._silent = {*self._processor.tokenizer.all_special_ids, self._model.config.blank_token_id}
        self._letters = _letters(self._processor.tokenizer)
        self._never_heard = _never_heard(self._letters)

    def __call__(self, sounds: Sequence[torch.Tensor]) -> list[str]:
        inputs = self._processor(
            [sound.numpy() for sound in sounds], sampling_rate=RATE, return_tensors="pt", padding=True
        )
        logits = self._model(**inputs.to(self._device, dtype=_PRECISION)).logits
        logits[..., self._never_heard] = -torch.inf
        return [
            "".join(
                self._letters[token] for token in torch.unique_consecutive(tokens).tolist() if token not in self._silent
            ).strip()
            for tokens in logits.argmax(dim=-1)
        ]


class _SettledWords:
    def __init__(self, device: torch.device) -> None:
        self._device = device
        self._processor = _processor(_SETTLING_MODEL, revision=_SETTLING_MODEL_REVISION)
        self._model = AutoModelForMultimodalLM.from_pretrained(
            _SETTLING_MODEL, revision=_SETTLING_MODEL_REVISION, dtype=_PRECISION
        )
        self._model.to(device).eval()
        self._never_heard = _never_heard(_letters(self._processor.tokenizer))

    def __call__(self, sounds: Sequence[torch.Tensor]) -> list[str]:
        inputs = self._processor.apply_transcription_request([sound.numpy() for sound in sounds])
        inputs = inputs.to(self._device, dtype=_PRECISION)
        written = self._model.generate(**inputs, max_new_tokens=_MOST_TOKENS, suppress_tokens=self._never_heard)
        written = written[:, inputs["input_ids"].shape[1] :]
        return [words.strip() for words in self._processor.decode(written, skip_special_tokens=True)]


def _processor(model: str, *, revision: str) -> _WordsProcessor:
    read: Callable[[str], _WordsProcessor] = functools.partial(AutoProcessor.from_pretrained, revision=revision)
    return read(model)


def _letters(tokenizer: PreTrainedTokenizerBase) -> list[str]:
    letters = tokenizer.convert_ids_to_tokens(list(range(tokenizer.vocab_size)))
    return [letters] if isinstance(letters, str) else letters


def _never_heard(letters: Sequence[str]) -> list[int]:
    return [token for token, letter in enumerate(letters) if len(letter) == 1 and not may_be_heard(letter)]


class _Diarizer:
    def __init__(self, device: torch.device) -> None:
        diarizer = AutoModelForAudioFrameClassification.from_pretrained(
            _DIARIZER, revision=_DIARIZER_REVISION, dtype=torch.float32
        )
        diarizer.to(device).eval()
        self._model: Nemotron3DiarizationForAudioFrameClassification = diarizer
        self._remembering: Nemotron3DiarizationStreamingConfig = diarizer.config.streaming_config
        made: Callable[[str], Nemotron3DiarizationProcessor] = functools.partial(
            AutoProcessor.from_pretrained, revision=_DIARIZER_REVISION
        )
        processor = made(_DIARIZER)
        processor.set_streaming_mode(_DIARIZER_MODE)
        self._chunk_frames: int = processor.num_mel_frames_per_step // processor.subsampling_factor
        self.streaming = Streaming(
            frame_samples=processor.feature_extractor.hop_length,
            frames_per_step=processor.num_mel_frames_per_step,
            first_chunk=processor.num_samples_first_audio_chunk,
            chunk=processor.num_samples_per_audio_chunk,
            reach_back=-processor.audio_chunk_start(0),
        )
        self._view = _DiarizerView(processor, device)
        self._memories: dict[str, Nemotron3DiarizationSpeakerCache] = {}

    def forget(self, recording: str) -> None:
        self._memories.pop(recording, None)

    @torch.inference_mode()
    def __call__(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        memories = [
            self._memories.setdefault(step.recording, Nemotron3DiarizationSpeakerCache(self._remembering))
            for step in steps
        ]
        batch = _after_what_is_remembered(
            self._model.model.audio_tower.embedder(self._view(self._view.rows(steps))), memories
        )
        logits = _speaker_logits(self._model, batch)
        per_frame = logits.shape[1] // batch.frames.shape[1]
        chances = []
        for n, memory in enumerate(memories):
            memory.update(
                batch.frames[n : n + 1, : batch.ends[n]],
                logits[n : n + 1, : batch.ends[n] * per_frame],
                self._model.silence_embeds,
                self._chunk_frames,
            )
            start = batch.new_from[n] * per_frame
            chances.append(logits[n, start : start + self._chunk_frames * per_frame].sigmoid().cpu())
        return chances


@dataclass(frozen=True)
class _Batch:
    frames: torch.Tensor
    new_from: tuple[int, ...]
    ends: tuple[int, ...]


def _after_what_is_remembered(new: torch.Tensor, memories: Sequence[Nemotron3DiarizationSpeakerCache]) -> _Batch:
    remembered = [memory.get_embeds(new[n : n + 1]) for n, memory in enumerate(memories)]
    new_from = tuple(each.shape[1] for each in remembered)
    ends = tuple(start + new.shape[1] for start in new_from)
    frames = new.new_zeros(len(memories), max(ends), new.shape[2])
    for n, each in enumerate(remembered):
        frames[n, : ends[n]] = torch.cat([each[0], new[n]])
    return _Batch(frames, new_from, ends)


def _speaker_logits(diarizer: Nemotron3DiarizationForAudioFrameClassification, batch: _Batch) -> torch.Tensor:
    places = torch.arange(batch.frames.shape[1], device=batch.frames.device)[None]
    mask = places < torch.tensor(batch.ends, device=batch.frames.device)[:, None]
    encoded = diarizer.model.audio_tower(inputs_embeds=batch.frames, attention_mask=mask, position_ids=places)
    projected = diarizer.model.proj(encoded.last_hidden_state) * mask[..., None].to(batch.frames.dtype)
    logits: torch.Tensor = diarizer.classifier(diarizer.model.upsampler(projected))
    return logits


def _affinity() -> int:
    if sys.platform == "linux":
        return len(os.sched_getaffinity(0))
    raise AssertionError("a GPU to hear on, on a machine that isn't Linux")


def _cores_offered() -> int:
    limits = [_affinity()]
    for v2 in _CGROUPS.glob("cpu.max"):
        quota, period = v2.read_text().split()
        if quota != "max":
            limits.append(math.floor(int(quota) / int(period)))
    for v1 in _CGROUPS.glob("*/cpu.cfs_quota_us"):
        microseconds = int(v1.read_text())
        if microseconds > 0:
            limits.append(math.floor(microseconds / int((v1.parent / "cpu.cfs_period_us").read_text())))
    return min(limits)


class _DiarizerView:
    def __init__(self, processor: Nemotron3DiarizationProcessor, device: torch.device) -> None:
        extractor = processor.feature_extractor
        self._device = device
        self._preemphasis: float = extractor.preemphasis
        self._n_fft: int = extractor.n_fft
        self._hop: int = extractor.hop_length
        self._window = torch.hann_window(extractor.win_length, periodic=False, device=device)
        self._mel_filters = extractor.mel_filters.to(device)
        self._row: int = processor.num_samples_per_audio_chunk

    def rows(self, steps: Sequence[DiarizerStep]) -> "_Rows":
        rows = torch.zeros(len(steps), self._row)
        ends = []
        for n, step in enumerate(steps):
            start = self._n_fft // 2 if step.first_frame == 0 else 0
            rows[n, start : start + len(step.samples)] = step.samples
            ends.append(start + len(step.samples))
        return _Rows(rows.to(self._device), torch.tensor(ends, device=self._device))

    def __call__(self, laid: "_Rows") -> torch.Tensor:
        rows = laid.rows
        sharpened = torch.cat([rows[:, :1], rows[:, 1:] - self._preemphasis * rows[:, :-1]], dim=1)
        heard = torch.arange(self._row, device=self._device)[None] < laid.ends[:, None]
        spectrum = torch.stft(
            sharpened * heard,
            self._n_fft,
            hop_length=self._hop,
            win_length=len(self._window),
            window=self._window,
            center=False,
            return_complex=True,
        )
        return torch.log(self._mel_filters @ spectrum.abs().pow(2) + _DIARIZER_LOG_GUARD).transpose(1, 2)


@dataclass(frozen=True)
class _Rows:
    rows: torch.Tensor
    ends: torch.Tensor
