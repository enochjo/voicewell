from collections.abc import Callable, Sequence
from dataclasses import dataclass
from weakref import WeakKeyDictionary

import torch
from transformers import AutoModelForAudioFrameClassification, AutoProcessor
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

from voicewell.session.listener import DiarizerStep, RememberedWhileHeld, Streaming
from voicewell.session.listener.gpu import Gpu
from voicewell.session.listener.model_files import model_folder

_MODEL = "nvidia/Nemotron-3-Diarization"
_MODEL_REVISION = "52a432672732425e4c19765b9fec9b5810e6f4ba"
_MODEL_MODE = "very_low_latency"
_CHEAPER_MODE = "low_latency"
_CHEAPER_FRAMES_KEPT = 40
_CHEAPER_VOICES_KEPT = 188
_LOG_GUARD = 2**-24


class Diarizer:
    def __init__(self, gpu: Gpu) -> None:
        folder = model_folder(_MODEL, revision=_MODEL_REVISION)
        diarizer = AutoModelForAudioFrameClassification.from_pretrained(
            folder, local_files_only=True, dtype=torch.float32, attn_implementation=gpu.attention
        )
        diarizer.to(gpu.device).eval()
        self._model: Nemotron3DiarizationForAudioFrameClassification = diarizer
        self._remembering: Nemotron3DiarizationStreamingConfig = diarizer.config.streaming_config
        made: Callable[[str], Nemotron3DiarizationProcessor] = AutoProcessor.from_pretrained
        processor = made(folder)
        processor.set_streaming_mode(_CHEAPER_MODE if gpu.falls_behind else _MODEL_MODE)
        if gpu.falls_behind:
            self._remembering.fifo_length = _CHEAPER_FRAMES_KEPT
            self._remembering.speaker_cache_update_period = _CHEAPER_FRAMES_KEPT
            self._remembering.speaker_cache_length = _CHEAPER_VOICES_KEPT
        self._chunk_frames: int = processor.num_mel_frames_per_step // processor.subsampling_factor
        self.streaming = Streaming(
            frame_samples=processor.feature_extractor.hop_length,
            frames_per_step=processor.num_mel_frames_per_step,
            first_chunk=processor.num_samples_first_audio_chunk,
            chunk=processor.num_samples_per_audio_chunk,
            reach_back=-processor.audio_chunk_start(0),
        )
        self._view = _View(processor, gpu.device)
        self._memories = WeakKeyDictionary[RememberedWhileHeld, Nemotron3DiarizationSpeakerCache]()

    @torch.inference_mode()
    def __call__(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        memories = [
            self._memories.setdefault(step.so_far, Nemotron3DiarizationSpeakerCache(self._remembering))
            for step in steps
        ]
        batch = _after_what_is_remembered(self._model.model.audio_tower.embedder(self._view(steps)), memories)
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


class _View:
    def __init__(self, processor: Nemotron3DiarizationProcessor, device: torch.device) -> None:
        extractor = processor.feature_extractor
        self._device = device
        self._preemphasis: float = extractor.preemphasis
        self._n_fft: int = extractor.n_fft
        self._hop: int = extractor.hop_length
        self._window = torch.hann_window(extractor.win_length, periodic=False, device=device)
        self._mel_filters = extractor.mel_filters.to(device)
        self._row: int = processor.num_samples_per_audio_chunk

    def __call__(self, steps: Sequence[DiarizerStep]) -> torch.Tensor:
        rows, heard = torch.zeros(len(steps), self._row), torch.zeros(len(steps), self._row, dtype=torch.bool)
        for n, step in enumerate(steps):
            start = self._n_fft // 2 if step.first_frame == 0 else 0
            rows[n, start : start + len(step.samples)] = step.samples
            heard[n, : start + len(step.samples)] = True
        rows = rows.to(self._device)
        sharpened = torch.cat([rows[:, :1], rows[:, 1:] - self._preemphasis * rows[:, :-1]], dim=1)
        spectrum = torch.stft(
            sharpened * heard.to(self._device),
            self._n_fft,
            hop_length=self._hop,
            win_length=len(self._window),
            window=self._window,
            center=False,
            return_complex=True,
        )
        return torch.log(self._mel_filters @ spectrum.abs().pow(2) + _LOG_GUARD).transpose(1, 2)
