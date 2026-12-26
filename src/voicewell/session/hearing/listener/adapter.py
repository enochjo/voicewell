import asyncio
import contextlib
import functools
import logging
import math
import os
import sys
import time
from collections.abc import Callable, Generator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Self

import torch
from transformers import (
    AutoModelForAudioFrameClassification,
    AutoModelForCTC,
    AutoProcessor,
    PreTrainedModel,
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

from voicewell.session.hearing.build import (
    BUILDS,
    DIARIZER,
    DIARIZER_FRAME_SAMPLES,
    DIARIZER_LOG_GUARD,
    DIARIZER_MODE,
    DIARIZER_PRECISION,
    DIARIZER_REVISION,
    GUESSES,
    SHORTEST_WINDOW,
    SPEECH_MODEL,
    SPEECH_MODEL_PRECISION,
    SPEECH_MODEL_REVISION,
    SPEECH_NORM_GUARD,
    SPEECH_NORM_PRECISION,
    VOICEPRINT_MODEL_PRECISION,
)
from voicewell.session.hearing.listener import Guess, Heard, Spent, Trip, Voiceprint, Window
from voicewell.session.hearing.listener.listening import (
    DiarizerStep,
    Listening,
    Streaming,
    Stretch,
)
from voicewell.session.hearing.listener.voiceprint_model import VoiceprintModel
from voicewell.shared.clock import MachineClock

log = logging.getLogger(__name__)

_WINDOWS_AT_ONCE = 16
_PRECISION: Mapping[str, torch.dtype] = {"half precision": torch.float16, "full precision": torch.float32}

_CGROUPS = Path("/sys/fs/cgroup")


class _SpeechProcessor(Protocol):
    tokenizer: PreTrainedTokenizerBase


class _GpuMoment(Protocol):
    def record(self) -> None: ...

    def synchronize(self) -> None: ...

    def elapsed_time(self, end: Self, /) -> float: ...


class GpuModels:
    def __init__(self) -> None:
        if not torch.cuda.is_available():
            sys.exit(
                "The GPU listener can't start: PyTorch finds no working GPU on this machine, and the models never run "
                "on a CPU"
            )
        cores = _cores_offered()
        log.info("This machine offers hearing %d CPU cores", cores)
        self.cores_offered = cores
        torch.set_num_threads(cores)
        self.device = torch.device("cuda")
        speech_model = AutoModelForCTC.from_pretrained(
            SPEECH_MODEL, revision=SPEECH_MODEL_REVISION, dtype=_PRECISION[SPEECH_MODEL_PRECISION]
        )
        speech_model.to(self.device).eval()
        self.speech_model: PreTrainedModel = speech_model
        speech_processor: Callable[[str], _SpeechProcessor] = functools.partial(
            AutoProcessor.from_pretrained, revision=SPEECH_MODEL_REVISION
        )
        tokenizer = speech_processor(SPEECH_MODEL).tokenizer
        silent = {*tokenizer.all_special_ids, speech_model.config.blank_token_id}
        self.spellings = [
            "" if number in silent else token
            for number, token in enumerate(tokenizer.convert_ids_to_tokens(list(range(len(tokenizer)))))
        ]
        diarizer = AutoModelForAudioFrameClassification.from_pretrained(
            DIARIZER, revision=DIARIZER_REVISION, dtype=_PRECISION[DIARIZER_PRECISION]
        )
        diarizer.to(self.device).eval()
        self.diarizer: Nemotron3DiarizationForAudioFrameClassification = diarizer
        self.diarizer_streaming: Nemotron3DiarizationStreamingConfig = diarizer.config.streaming_config
        diarizer_processor: Callable[[str], Nemotron3DiarizationProcessor] = functools.partial(
            AutoProcessor.from_pretrained, revision=DIARIZER_REVISION
        )
        processor = diarizer_processor(DIARIZER)
        processor.set_streaming_mode(DIARIZER_MODE)
        self.chunk_frames: int = processor.num_mel_frames_per_step // processor.subsampling_factor
        self.streaming = Streaming(
            frame_samples=DIARIZER_FRAME_SAMPLES,
            frames_per_step=processor.num_mel_frames_per_step,
            first_chunk=processor.num_samples_first_audio_chunk,
            chunk=processor.num_samples_per_audio_chunk,
            reach_back=-processor.audio_chunk_start(0),
        )
        self.diarizer_view = _DiarizerView(processor, self.device)
        self.voiceprint_model = VoiceprintModel(self.device, _PRECISION[VOICEPRINT_MODEL_PRECISION])


def _inferring(hear: Callable[[], tuple[Heard, ...]]) -> tuple[Heard, ...]:
    with torch.inference_mode():
        return hear()


class _GpuSessionModels:
    def __init__(self, models: GpuModels, clock: MachineClock, *, off_the_loop: bool) -> None:
        self._models = models
        self._clock = clock
        self._off_the_loop = off_the_loop
        self.builds = BUILDS
        self.streaming = models.streaming
        self._memories: dict[str, Nemotron3DiarizationSpeakerCache] = {}
        self._watch = _Stopwatch(clock)
        self._last_ended = clock.machine_seconds()
        self._cpu_used = time.process_time()

    async def trip(self, _windows: Sequence[Window], hear: Callable[[], tuple[Heard, ...]]) -> Trip:
        started = self._clock.machine_seconds()
        self._watch = watch = _Stopwatch(self._clock)
        heard = await asyncio.to_thread(_inferring, hear) if self._off_the_loop else _inferring(hear)
        ended, cpu_used = self._clock.machine_seconds(), time.process_time()
        cores = self._models.cores_offered
        since = ended - self._last_ended
        gpu = watch.gpu()
        cpu_busy, gpu_busy = (cpu_used - self._cpu_used) / (since * cores), gpu.worked / since
        spent = Spent(
            trip=round(ended - started, 3),
            preparing=round(watch.preparing.seconds, 3),
            gpu=round(gpu.worked, 3),
            transcribing=round(gpu.transcribing, 3),
            reading_out=round(watch.reading_out.seconds, 3),
            cores_offered=cores,
            cpu_busy=round(cpu_busy, 3),
            gpu_busy=round(gpu_busy, 3),
        )
        self._last_ended, self._cpu_used = ended, cpu_used
        return Trip(heard, spent)

    def transcribe(self, windows: Sequence[Window]) -> list[tuple[tuple[Guess, ...], ...]]:
        watch = self._watch
        ranked_of: list[tuple[tuple[Guess, ...], ...]] = [() for _ in windows]
        by_length: dict[int, list[int]] = {}
        for number, window in enumerate(windows):
            if len(window.samples) >= SHORTEST_WINDOW:
                by_length.setdefault(len(window.samples), []).append(number)
        runs = [
            (length, of_length[start : start + _WINDOWS_AT_ONCE])
            for length, of_length in by_length.items()
            for start in range(0, len(of_length), _WINDOWS_AT_ONCE)
        ]
        for length, numbers in runs:
            with watch.preparing:
                heard = torch.stack([windows[number].samples for number in numbers]).to(
                    self._models.device, _PRECISION[SPEECH_NORM_PRECISION]
                )
            with watch.on_gpu(transcribing=True):
                heard = torch.nn.functional.layer_norm(heard, (length,), eps=SPEECH_NORM_GUARD)
                logits = self._models.speech_model(
                    input_values=heard[:, None].to(self._models.speech_model.dtype)
                ).logits
                scores = logits.float().log_softmax(dim=-1)
                ranked = (-scores).sort(dim=-1, stable=True)
                together = torch.stack((-ranked.values[..., :GUESSES], ranked.indices[..., :GUESSES].float()))
            with watch.reading_out:
                picked = together.cpu()
                for number, scored, tokens in zip(numbers, picked[0].tolist(), picked[1].tolist(), strict=True):
                    ranked_of[number] = tuple(
                        tuple(
                            Guess(self._models.spellings[int(token)], score)
                            for token, score in zip(tokens_at, scores_at, strict=True)
                        )
                        for scores_at, tokens_at in zip(scored, tokens, strict=True)
                    )
        return ranked_of

    def diarize(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        watch, models = self._watch, self._models
        with watch.preparing:
            rows = models.diarizer_view.rows(steps)
            memories = [
                self._memories.get(step.phone) or Nemotron3DiarizationSpeakerCache(models.diarizer_streaming)
                for step in steps
            ]
        with watch.on_gpu(transcribing=False):
            batch = _after_what_is_remembered(
                models.diarizer.model.audio_tower.embedder(models.diarizer_view(rows)), memories
            )
            logits = _speaker_logits(models.diarizer, batch)
            per_frame = logits.shape[1] // batch.frames.shape[1]
            chances = []
            for n, (step, memory) in enumerate(zip(steps, memories, strict=True)):
                self._memories[step.phone] = memory
                memory.update(
                    batch.frames[n : n + 1, : batch.ends[n]],
                    logits[n : n + 1, : batch.ends[n] * per_frame],
                    models.diarizer.silence_embeds,
                    models.chunk_frames,
                )
                start = batch.new_from[n] * per_frame
                chances.append(logits[n, start : start + models.chunk_frames * per_frame].sigmoid())
        with watch.reading_out:
            return [chance.cpu() for chance in chances]

    def voiceprints(self, stretches: Sequence[Stretch]) -> list[Voiceprint]:
        watch = self._watch
        with watch.preparing:
            on_gpu = [stretch.samples.to(self._models.device, torch.float32) for stretch in stretches]
        with watch.on_gpu(transcribing=False):
            vectors = [self._models.voiceprint_model(stretch) for stretch in on_gpu]
        with watch.reading_out:
            return [Voiceprint(tuple(values)) for values in (torch.stack(vectors).cpu().tolist() if vectors else [])]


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


class GpuListener(Listening):
    def __init__(self, models: GpuModels, clock: MachineClock, *, off_the_loop: bool) -> None:
        super().__init__(_GpuSessionModels(models, clock, off_the_loop=off_the_loop))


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
        return torch.log(self._mel_filters @ spectrum.abs().pow(2) + DIARIZER_LOG_GUARD).transpose(1, 2)


@dataclass(frozen=True)
class _Rows:
    rows: torch.Tensor
    ends: torch.Tensor


class _Stopwatch:
    def __init__(self, clock: MachineClock) -> None:
        self.preparing = _CpuStretches(clock)
        self.reading_out = _CpuStretches(clock)
        self._marks: list[tuple[_GpuMoment, _GpuMoment, bool]] = []

    @contextlib.contextmanager
    def on_gpu(self, *, transcribing: bool) -> Generator[None, None, None]:
        moment: Callable[[], _GpuMoment] = functools.partial(torch.cuda.Event, enable_timing=True)
        start, end = moment(), moment()
        start.record()
        try:
            yield
        finally:
            end.record()
            self._marks.append((start, end, transcribing))

    def gpu(self) -> "_GpuSeconds":
        for _, end, _ in self._marks:
            end.synchronize()
        worked = [(start.elapsed_time(end) / 1000, transcribing) for start, end, transcribing in self._marks]
        return _GpuSeconds(
            worked=sum(seconds for seconds, _ in worked),
            transcribing=sum(seconds for seconds, transcribing in worked if transcribing),
        )


@dataclass(frozen=True)
class _GpuSeconds:
    worked: float
    transcribing: float


class _CpuStretches:
    def __init__(self, clock: MachineClock) -> None:
        self._clock = clock
        self.seconds = 0.0
        self._started = 0.0

    def __enter__(self) -> None:
        self._started = self._clock.machine_seconds()

    def __exit__(self, *_: object) -> None:
        self.seconds += self._clock.machine_seconds() - self._started
