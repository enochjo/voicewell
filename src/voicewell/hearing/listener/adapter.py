"""The GPU listener (ADRs 121 and 130): the Listener's adapter, Listening over the app's pinned models on this
machine's GPU, in Shared trips (ADR 120); and those models, the Models' seam's adapter, which only loads and calls
them."""

import asyncio
import contextlib
import logging
import math
import os
import sys
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch
import torchaudio.compliance.kaldi
import torchaudio.functional
import torchaudio.pipelines
from huggingface_hub import hf_hub_download
from transformers import AutoModelForAudioFrameClassification, AutoModelForCTC, AutoProcessor
from transformers.models.nemotron3_diarization.modeling_nemotron3_diarization import (
    Nemotron3DiarizationSpeakerCache,
)

from voicewell.hearing.listener import GUESSES, RATE, Guess, Heard, Spent, Trip, Voiceprint, Window
from voicewell.hearing.listener.listening import (
    DiarizerStep,
    Listening,
    Streaming,
    Stretch,
)

log = logging.getLogger(__name__)

# The speech model's pinned build of each size, as a candidate build names it, each run at half precision: the 3B is
# today's (ADR 121), the 7B and 1B candidates the Bench records (spec #531).
SPEECH_MODELS = {
    "3B": ("hf-audio/omniasr-ctc-3b-v2", "e7483763385b84177e31d6c211ba6e95b3be1688"),
    "7B": ("hf-audio/omniasr-ctc-7b-v2", "c301762661677195556eae00df715d9cd6f73111"),
    "1B": ("hf-audio/omniasr-ctc-1b-v2", "9e5b822cfca5bdbb03d8a0d42ff736189e15f5b2"),
}
SPEECH_MODEL_PRECISION = torch.float16
# Each window is brought to zero mean and unit variance at this precision, before the speech model hears it at its own.
SPEECH_NORM_PRECISION = torch.float32
# The Diarizer's pinned build, at full precision in its low_latency streaming mode (ADR 121).
DIARIZER = "nvidia/Nemotron-3-Diarization"
DIARIZER_REVISION = "52a432672732425e4c19765b9fec9b5810e6f4ba"
DIARIZER_PRECISION = torch.float32
DIARIZER_MODE = "low_latency"
# The most windows the speech model hears in one run: a trip catching up carries hundreds, and ranking every token at
# every moment of them all at once ran a 24 GB Card out of memory (#414). An unmeasured starting value.
WINDOWS_AT_ONCE = 16
# The shortest window, in samples, the speech model can hear at all: 25 ms, its first layers' reach, from the kernels
# and strides in its pinned build's config.
SHORTEST_WINDOW = 400
# The audio, in samples, behind each frame of the Diarizer's: 10 ms.
DIARIZER_FRAME_SAMPLES = 160
# The voiceprint model's pinned build, WeSpeaker's ResNet34-LM trained on VoxCeleb, at full precision: its weights
# alone, CC BY 4.0, the same as pyannote's copy measured in docs/research/voiceprint-models-on-test-clips.md.
VOICEPRINT_MODEL = "Wespeaker/wespeaker-voxceleb-resnet34-LM"
VOICEPRINT_MODEL_REVISION = "f0c48c298fd835726c27956a5d617bad7115627e"
VOICEPRINT_MODEL_PRECISION = torch.float32
# How the voiceprint model hears a stretch, as WeSpeaker and pyannote feed it: Kaldi's filter banks, this many, over
# frames this many milliseconds long and this many apart, through this window, with no dither and no energy, of sound
# scaled as 16-bit samples.
VOICEPRINT_BANDS = 80
VOICEPRINT_FRAME_MS = 25
VOICEPRINT_SHIFT_MS = 10
VOICEPRINT_WINDOW = "hamming"
VOICEPRINT_SCALE = 32768
# What keeps the voiceprint model's spread of each band from a square root of zero, as its pinned build has it.
VOICEPRINT_SPREAD_GUARD = 1e-7
# What keeps a silent window's spread from a division by zero, as the speech model's own processor has it.
SPEECH_NORM_GUARD = 1e-5
# What keeps a silent band's power from a log of zero in the Diarizer's view, as the pinned library's processor has it.
DIARIZER_LOG_GUARD = 2**-24
# The separator a candidate build hears two voices apart with where the Diarizer hears two people at once (spec #531,
# part 5): torchaudio's Conv-TasNet trained on Libri2Mix, pinned by the torchaudio the lock file pins, the one
# separator of two voices it ships, so no library is added; at full precision, hearing at its own 8 kHz. No separator
# was measured on our Test clips (docs/research/hearing-both-voices-at-once.md); the Bench rental (#546) measures it.
SEPARATOR = torchaudio.pipelines.CONVTASNET_BASE_LIBRI2MIX
SEPARATOR_BUILD_NAME = "CONVTASNET_BASE_LIBRI2MIX of torchaudio 2.8.0"
SEPARATOR_PRECISION = torch.float32
# How much of the window's own audio is mixed back into each separated voice, the rest being the voice: a little,
# which hides the separator's artefacts from the speech model (Iwamoto et al. 2022) while keeping the other voice
# quieter. An unmeasured starting value.
MIX_BACK = 0.2
# What keeps a silent voice's level from a division by zero.
SEPARATOR_LEVEL_GUARD = 1e-8
# Each precision as builds names it, in words of the app's own rather than torch's, so a torch upgrade renaming one
# never makes a Recorded hearing stale.
_PRECISION = {torch.float16: "half precision", torch.float32: "full precision"}

# Where Linux mounts the machine's cgroups, which hold its container's CPU limits.
CGROUPS = Path("/sys/fs/cgroup")


def _builds(size: str, model: str, revision: str) -> tuple[str, ...]:
    """The models' builds with the Omnilingual CTC speech model of `size`, `model` at `revision`."""
    return (
        f"Omnilingual CTC {size}, {model} at {revision}, {_PRECISION[SPEECH_MODEL_PRECISION]}, "
        f"{GUESSES} guesses with log scores, each window at least {SHORTEST_WINDOW} samples at {RATE} a second, "
        f"brought to zero mean and unit variance at {_PRECISION[SPEECH_NORM_PRECISION]}, guarded by "
        f"{SPEECH_NORM_GUARD}",
        f"Nemotron 3 Diarization, {DIARIZER} at {DIARIZER_REVISION}, {_PRECISION[DIARIZER_PRECISION]}, "
        f"{DIARIZER_MODE} mode, its view of the sound made on the GPU, its log guarded by {DIARIZER_LOG_GUARD}, "
        f"frames of {DIARIZER_FRAME_SAMPLES} samples",
        f"WeSpeaker ResNet34-LM, {VOICEPRINT_MODEL} at {VOICEPRINT_MODEL_REVISION}, "
        f"{_PRECISION[VOICEPRINT_MODEL_PRECISION]}, hearing {VOICEPRINT_BANDS} Kaldi filter banks over "
        f"{VOICEPRINT_FRAME_MS} ms {VOICEPRINT_WINDOW} frames {VOICEPRINT_SHIFT_MS} ms apart, no dither, no energy, "
        f"of sound scaled by {VOICEPRINT_SCALE}, its spread guarded by {VOICEPRINT_SPREAD_GUARD}",
    )


_SEPARATOR_BUILD = (
    f"Conv-TasNet, {SEPARATOR_BUILD_NAME}, {_PRECISION[SEPARATOR_PRECISION]}, hearing at {SEPARATOR.sample_rate} a "
    f"second, each voice at its level in the window with {MIX_BACK} of the window mixed back"
)


class GpuModels:
    """The GPU listener's three models, each at its pinned build, the speech model of the size `speech_model` names,
    today's 3B unless a candidate build names another (spec #531), loaded once on this machine's GPU and shared by every
    session it hears, downloading them first when this machine has none, with HF_TOKEN's key. Made once per
    program: once it finds a GPU to hear on, it counts the CPU cores this machine offers, the fewest of the cores the
    process may run on and every container CPU limit kept under CGROUPS; writes that number as an App log entry and
    keeps it as `cores_offered`; and, before loading either model, holds the whole program's CPU threads for the
    models' work to it.

    Stops the program, saying why, before downloading or loading anything, when this machine has no GPU to hear on:
    the models never run on a CPU (ADR 130).
    """

    @staticmethod
    def builds_of(speech_model: str, separating: bool) -> tuple[str, ...]:
        """The models' builds with the speech model of the size `speech_model`, and the separator's when `separating`,
        made from the numbers that change what the models put out, so changing any of them makes every Recorded
        hearing stale (ADR 141). Listening's own rules are not here: its version stands for them (LISTENING_VERSION)."""
        model, revision = SPEECH_MODELS[speech_model]
        return _builds(speech_model, model, revision) + ((_SEPARATOR_BUILD,) if separating else ())

    def __init__(self, speech_model: str = "3B") -> None:
        if not torch.cuda.is_available():
            sys.exit(
                "The GPU listener can't start: PyTorch finds no working GPU on this machine, and the models never run "
                "on a CPU (ADR 130)"
            )
        cores = _cores_offered(_affinity(), CGROUPS)
        log.info("This machine offers hearing %d CPU cores", cores)
        self.cores_offered = cores
        # Held through each trip, so the sessions sharing these models hear one trip at a time, as when every trip
        # ran on the event loop, and each trip's measures are its own.
        self.in_use = threading.Lock()
        # Left alone, the library starts a CPU thread per core of the whole host, which fight over the few cores a
        # container offers; held to those, the CPU's busy share halved (docs/research/phone-ladder.md, #813).
        torch.set_num_threads(cores)
        self.device = torch.device("cuda")
        self.builds = self.builds_of(speech_model, separating=False)
        model, revision = SPEECH_MODELS[speech_model]
        self.speech_model: Any = AutoModelForCTC.from_pretrained(model, revision=revision, dtype=SPEECH_MODEL_PRECISION)
        self.speech_model.to(self.device).eval()
        # transformers leaves AutoProcessor.from_pretrained unannotated.
        tokenizer = AutoProcessor.from_pretrained(model, revision=revision).tokenizer  # type: ignore[no-untyped-call]
        silent = {*tokenizer.all_special_ids, self.speech_model.config.blank_token_id}
        # What each of the speech model's tokens adds to what was said: its letters, a word break " ", or nothing.
        self.spellings = [
            "" if number in silent else token
            for number, token in enumerate(tokenizer.convert_ids_to_tokens(list(range(len(tokenizer)))))
        ]
        self.diarizer: Any = AutoModelForAudioFrameClassification.from_pretrained(
            DIARIZER, revision=DIARIZER_REVISION, dtype=DIARIZER_PRECISION
        )
        self.diarizer.to(self.device).eval()
        # Read for its streaming steps' sizes and its view's settings only; the view is made on the GPU (ADR 120).
        processor: Any = AutoProcessor.from_pretrained(DIARIZER, revision=DIARIZER_REVISION)  # type: ignore[no-untyped-call]
        processor.set_streaming_mode(DIARIZER_MODE)
        # A step's own frames, without the look-ahead after them that its next step opens with.
        self.chunk_frames: int = processor.num_mel_frames_per_step // processor.subsampling_factor
        self.streaming = Streaming(
            frame_samples=DIARIZER_FRAME_SAMPLES,
            frames_per_step=processor.num_mel_frames_per_step,
            first_chunk=processor.num_samples_first_audio_chunk,
            chunk=processor.num_samples_per_audio_chunk,
            reach_back=-processor.audio_chunk_start(0),
        )
        self.diarizer_view = _DiarizerView(processor, self.device)
        weights = torch.load(
            hf_hub_download(VOICEPRINT_MODEL, "avg_model", revision=VOICEPRINT_MODEL_REVISION),
            map_location="cpu",
            weights_only=True,
        )
        # The head that named VoxCeleb's speakers in training is left out; the voiceprint comes before it.
        del weights["projection.weight"]
        self.voiceprint_model = _ResNet34()
        self.voiceprint_model.load_state_dict(weights)
        self.voiceprint_model.to(self.device, VOICEPRINT_MODEL_PRECISION).eval()
        # Loaded only for a Listener that separates, a candidate build's (spec #531).
        self.separator: Any = None

    def load_separator(self) -> None:
        """Loads the separator on this machine's GPU, downloading it first when this machine has none, unless it is
        loaded already."""
        if self.separator is None:
            self.separator = SEPARATOR.get_model().to(self.device, SEPARATOR_PRECISION).eval()

    def voiceprint(self, speech: torch.Tensor) -> torch.Tensor:
        """The voiceprint of one person's `speech`, at RATE on the GPU, at least SHORTEST_VOICEPRINT samples, as a
        vector on the GPU, heard alone so that what else a trip carries never changes it."""
        # The model hears the filter banks less their mean over the stretch.
        banks = torchaudio.compliance.kaldi.fbank(
            (speech[None] * VOICEPRINT_SCALE).to(VOICEPRINT_MODEL_PRECISION),
            num_mel_bins=VOICEPRINT_BANDS,
            frame_length=VOICEPRINT_FRAME_MS,
            frame_shift=VOICEPRINT_SHIFT_MS,
            dither=0.0,
            sample_frequency=RATE,
            window_type=VOICEPRINT_WINDOW,
            use_energy=False,
        )
        voiceprint: torch.Tensor = self.voiceprint_model((banks - banks.mean(dim=0))[None])[0]
        return voiceprint


def _inferring(models: GpuModels, hear: Callable[[], list[Heard]]) -> list[Heard]:
    """What `hear` heard, once no other session's trip holds `models`, with torch keeping no record for training,
    which holds only in the thread it is set in."""
    with models.in_use, torch.inference_mode():
        return hear()


class _GpuSessionModels:
    """The Models' seam's adapter: `models`, shared by every session on this machine, as one session hears through
    them, with each of its Phones' Diarizer memory of its speakers and the end of its last trip its own. A trip's GPU
    work is timed by marks the GPU passes, so nothing waits for the GPU to time it (ADR 120). A trip runs off the event
    loop when `off_the_loop`, so a live session's arrivals and timing checks go on while the models work (ADR 120);
    otherwise it holds the loop, answering at once on a played table's stepped clock, as a replay does (ADR 141)."""

    def __init__(self, models: GpuModels, off_the_loop: bool, separating: bool) -> None:
        self._models = models
        self._off_the_loop = off_the_loop
        self.builds = models.builds + ((_SEPARATOR_BUILD,) if separating else ())
        self.streaming = models.streaming
        self._memories: dict[str, Nemotron3DiarizationSpeakerCache] = {}
        self._watch = _Stopwatch()
        # Where the last trip ended, on this machine's own counters of time passed and of the CPU time this program
        # used; before the first, where the session started.
        self._last_ended = time.perf_counter()
        self._cpu_used = time.process_time()

    async def trip(self, windows: Sequence[Window], hear: Callable[[], list[Heard]]) -> Trip:
        """What `hear` heard, with every measure of how this machine spent the trip."""
        started = time.perf_counter()
        self._watch = watch = _Stopwatch()
        heard = (
            await asyncio.to_thread(_inferring, self._models, hear)
            if self._off_the_loop
            else _inferring(self._models, hear)
        )
        ended, cpu_used = time.perf_counter(), time.process_time()
        cores = self._models.cores_offered
        since = ended - self._last_ended
        gpu = watch.gpu()
        spent = Spent(
            trip=round(ended - started, 3),
            preparing=round(watch.preparing.seconds, 3),
            gpu=round(gpu, 3),
            transcribing=round(watch.gpu(transcribing=True), 3),
            reading_out=round(watch.reading_out.seconds, 3),
            cores_offered=cores,
            cpu_busy=round((cpu_used - self._cpu_used) / (since * cores), 3),
            gpu_busy=round(gpu / since, 3),
        )
        self._last_ended, self._cpu_used = ended, cpu_used
        return Trip(heard, spent)

    def transcribe(self, windows: Sequence[Window]) -> list[tuple[tuple[Guess, ...], ...]]:
        """The speech model hears windows of one length together, never padded, at most WINDOWS_AT_ONCE in a run, and
        passes on its GUESSES likeliest tokens at each of its moments, each scored by its log-softmax."""
        watch = self._watch
        ranked_of: list[tuple[tuple[Guess, ...], ...]] = [() for _ in windows]
        by_length: dict[int, list[int]] = {}
        for number, window in enumerate(windows):
            if len(window.samples) >= SHORTEST_WINDOW:
                by_length.setdefault(len(window.samples), []).append(number)
        runs = [
            (length, of_length[start : start + WINDOWS_AT_ONCE])
            for length, of_length in by_length.items()
            for start in range(0, len(of_length), WINDOWS_AT_ONCE)
        ]
        for length, numbers in runs:
            with watch.preparing:
                heard = torch.stack([windows[number].samples for number in numbers]).to(
                    self._models.device, SPEECH_NORM_PRECISION
                )
            with watch.on_gpu(transcribing=True):
                # Each window to zero mean and unit variance, as the speech model's own processor does.
                heard = torch.nn.functional.layer_norm(heard, (length,), eps=SPEECH_NORM_GUARD)
                logits = self._models.speech_model(
                    input_values=heard[:, None].to(self._models.speech_model.dtype)
                ).logits
                # Log scores, never plain chances, which a word-statistics decoder misreads (issue #94).
                scores = logits.float().log_softmax(dim=-1)
                # Likeliest first, equal scores by the lowest token, so a GPU picks the same guesses every time.
                ranked = (-scores).sort(dim=-1, stable=True)
                # Every token number is exact as a float32, so scores and tokens go back together.
                together = torch.stack((-ranked.values[..., :GUESSES], ranked.indices[..., :GUESSES].float()))
            with watch.reading_out:
                # Scores and tokens copied back in one go.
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
        """Every step in one run of the Diarizer, each hearing what it would alone: its own memory of its speakers,
        then its chunk, lined up from the start, with the shorter ones' ends masked from them and silenced before the
        one layer that looks at a frame's neighbours (ADR 120)."""
        watch = self._watch
        diarizer = self._models.diarizer
        chunk_frames = self._models.chunk_frames
        with watch.preparing:
            rows = self._models.diarizer_view.rows(steps)
            memories = [
                self._memories.get(step.phone) or Nemotron3DiarizationSpeakerCache(diarizer.config.streaming_config)
                for step in steps
            ]
        # The memories' updates stay in the GPU's stretch: each is the GPU's work, given one Phone at a time.
        with watch.on_gpu():
            chunk_embeds = diarizer.model.audio_tower.embedder(self._models.diarizer_view(rows))
            _, frames, hidden = chunk_embeds.shape
            remembered = [memory.get_embeds(chunk_embeds[n : n + 1]) for n, memory in enumerate(memories)]
            lengths = [each.shape[1] + frames for each in remembered]
            longest = max(lengths)
            heard = chunk_embeds.new_zeros(len(steps), longest, hidden)
            for n, each in enumerate(remembered):
                heard[n, : lengths[n]] = torch.cat([each[0], chunk_embeds[n]])
            mask = (
                torch.arange(longest, device=heard.device)[None] < torch.tensor(lengths, device=heard.device)[:, None]
            )
            places = torch.arange(longest, device=heard.device)[None]
            encoded = diarizer.model.audio_tower(inputs_embeds=heard, attention_mask=mask, position_ids=places)
            encoded = diarizer.model.proj(encoded.last_hidden_state) * mask[..., None].to(heard.dtype)
            logits = diarizer.classifier(diarizer.model.upsampler(encoded))
            per_frame = logits.shape[1] // longest
            chances = []
            for n, (step, memory) in enumerate(zip(steps, memories, strict=True)):
                self._memories[step.phone] = memory
                memory.update(
                    heard[n : n + 1, : lengths[n]],
                    logits[n : n + 1, : lengths[n] * per_frame],
                    diarizer.silence_embeds,
                    chunk_frames,
                )
                start = remembered[n].shape[1] * per_frame
                chances.append(logits[n, start : start + chunk_frames * per_frame].sigmoid())
        with watch.reading_out:
            return [chance.cpu() for chance in chances]

    def voiceprints(self, stretches: Sequence[Stretch]) -> list[Voiceprint]:
        watch = self._watch
        with watch.preparing:
            on_gpu = [stretch.samples.to(self._models.device, torch.float32) for stretch in stretches]
        with watch.on_gpu():
            vectors = [self._models.voiceprint(stretch) for stretch in on_gpu]
        with watch.reading_out:
            # Every voiceprint copied back in one go.
            return [Voiceprint(tuple(values)) for values in (torch.stack(vectors).cpu().tolist() if vectors else [])]

    def separate(self, windows: Sequence[Window]) -> list[tuple[torch.Tensor, torch.Tensor]]:
        """Each window heard alone by the separator at its own rate and brought back to RATE; each voice it gives is
        scaled to its level in the window, as the separator gives none, and MIX_BACK of the window mixed back. Its GPU
        work is counted as transcribing's, as only transcribed windows are separated."""
        watch = self._watch
        separated = []
        for window in windows:
            with watch.preparing:
                heard = window.samples.to(self._models.device, SEPARATOR_PRECISION)
            with watch.on_gpu(transcribing=True):
                slower = torchaudio.functional.resample(heard, RATE, SEPARATOR.sample_rate)
                voices = self._models.separator(slower[None, None])[0]
                voices = torchaudio.functional.resample(voices, SEPARATOR.sample_rate, RATE)[:, : len(heard)]
                level = (voices @ heard) / (voices.square().sum(dim=1) + SEPARATOR_LEVEL_GUARD)
                mixed = (1 - MIX_BACK) * level[:, None] * voices + MIX_BACK * heard
            with watch.reading_out:
                back = mixed.cpu()
            separated.append((back[0], back[1]))
        return separated


class GpuListener(Listening):
    """The Listener the app is tuned for: one session's hearing, Listening over `models`, which every session on this
    machine shares. Its Diarizer says who talked in each 10 ms frame once it has heard the look-ahead after it, about
    a second later; so a Phone's last second is never diarized.

    A live session's trips run off the event loop, `off_the_loop`, so arrivals keep their true times. A Bench remake's
    hold it, so a played table's Phones send nothing while the GPU works, just as when the Mac replays the hearing,
    where every trip is answered at once: otherwise the Phones' arrivals and timing checks fall between trips
    differently on the GPU than on the Mac, the Clock match places beats elsewhere, and the hearing won't replay
    (#414).

    When `separating`, as only a candidate build is (spec #531), it separates two voices where the Diarizer hears two
    people at once, with the separator `models` loads for it."""

    def __init__(self, models: GpuModels, off_the_loop: bool = True, *, separating: bool) -> None:
        if separating:
            models.load_separator()
        super().__init__(_GpuSessionModels(models, off_the_loop, separating), separating)


def _affinity() -> int:
    """How many cores the process may run on. Only Linux says, and a machine with a GPU to hear on runs Linux."""
    if sys.platform == "linux":
        return len(os.sched_getaffinity(0))
    raise AssertionError("a GPU to hear on, on a machine that isn't Linux")


def _cores_offered(affinity: int, cgroups: Path) -> int:
    """The whole cores the process may use: the fewest of `affinity`, the cores it may run on, and every container
    CPU limit kept under `cgroups`, the folder the machine mounts its cgroups at, in cgroup v2's layout or v1's.
    A limit of part of a core counts as the whole cores below it."""
    limits = [affinity]
    # cgroup v2: "<quota> <period>", or "max <period>" for no limit.
    for v2 in cgroups.glob("cpu.max"):
        quota, period = v2.read_text().split()
        if quota != "max":
            limits.append(math.floor(int(quota) / int(period)))
    # cgroup v1: a folder for each set of controllers holding the cpu one; a quota of -1 is no limit.
    for v1 in cgroups.glob("*/cpu.cfs_quota_us"):
        microseconds = int(v1.read_text())
        if microseconds > 0:
            limits.append(math.floor(microseconds / int((v1.parent / "cpu.cfs_period_us").read_text())))
    return min(limits)


class _DiarizerView:
    """The Diarizer's view of the sound: each streaming step's chunk of audio as the log-mel frames the Diarizer hears,
    made for every Phone's step together on `device`, as the pinned library's processor makes them one chunk at a time
    on the CPU, give or take rounding (ADR 120). A stream's first chunk is shorter, its frames centred on its samples;
    every later chunk starts half a transform before its first frame. Either gives the step its frames and their
    look-ahead, nothing more."""

    def __init__(self, processor: Any, device: torch.device) -> None:
        # The library's processor's settings and its filter bank, copied from its pinned build.
        extractor = processor.feature_extractor
        self._device = device
        self._preemphasis: float = extractor.preemphasis
        self._n_fft: int = extractor.n_fft
        self._hop: int = extractor.hop_length
        self._window = torch.hann_window(extractor.win_length, periodic=False, device=device)
        self._mel_filters = extractor.mel_filters.to(device)
        # Each chunk is laid in a row a later chunk's length, so every chunk's view is made in one transform.
        self._row: int = processor.num_samples_per_audio_chunk

    def rows(self, steps: Sequence[DiarizerStep]) -> "_Rows":
        """Each of `steps`' chunks laid in a row, in the order given, sent to the device: the CPU's part."""
        rows = torch.zeros(len(steps), self._row)
        ends = []
        for n, step in enumerate(steps):
            # A first chunk's centred frames reach half a transform before it, over silence.
            start = self._n_fft // 2 if step.first_frame == 0 else 0
            rows[n, start : start + len(step.samples)] = step.samples
            ends.append(start + len(step.samples))
        return _Rows(rows.to(self._device), torch.tensor(ends, device=self._device))

    def __call__(self, laid: "_Rows") -> torch.Tensor:
        """Each step's frames, from its chunk laid in a row by `rows`: one row of frames per step, the same number for
        every step. The device's part."""
        rows = laid.rows
        # Each chunk's sound is sharpened by itself alone, its first sample kept, and the silence after a first
        # chunk left silent, as the processor does.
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
        # The power at each frequency, gathered into the mel bands, and its log, guarded from zero as the processor is.
        return torch.log(self._mel_filters @ spectrum.abs().pow(2) + DIARIZER_LOG_GUARD).transpose(1, 2)


@dataclass(frozen=True)
class _Rows:
    """Several steps' chunks laid in rows on the device, and where each chunk's samples end in its row."""

    rows: torch.Tensor
    ends: torch.Tensor


class _ResNet34(torch.nn.Module):
    """WeSpeaker's ResNet34 laid out as its pinned build is, its weights' names matching, up to the voiceprint: one
    stretch's filter banks in, frames by VOICEPRINT_BANDS bands, and its 256-number voiceprint out, pooled over every frame by their
    mean and spread (wenet-e2e/wespeaker, wespeaker/models/resnet.py, Apache 2.0)."""

    def __init__(self) -> None:
        super().__init__()
        self.conv1 = torch.nn.Conv2d(1, 32, 3, padding=1, bias=False)
        self.bn1 = torch.nn.BatchNorm2d(32)
        channels_in = 32
        for number, (width, blocks) in enumerate(((32, 3), (64, 4), (128, 6), (256, 3)), start=1):
            layer = []
            for block in range(blocks):
                layer.append(_Block(channels_in, width, 2 if number > 1 and block == 0 else 1))
                channels_in = width
            setattr(self, f"layer{number}", torch.nn.Sequential(*layer))
        # The bands are halved three times, by 256 channels, for the mean and the spread.
        self.seg_1 = torch.nn.Linear(2 * (VOICEPRINT_BANDS // 8) * 256, 256)

    def forward(self, banks: torch.Tensor) -> torch.Tensor:
        heard = torch.relu(self.bn1(self.conv1(banks.transpose(1, 2)[:, None])))
        for number in range(1, 5):
            heard = getattr(self, f"layer{number}")(heard)
        mean = heard.mean(dim=-1).flatten(start_dim=1)
        spread = torch.sqrt(torch.var(heard, dim=-1) + VOICEPRINT_SPREAD_GUARD).flatten(start_dim=1)
        voiceprint: torch.Tensor = self.seg_1(torch.cat((mean, spread), dim=1))
        return voiceprint


class _Block(torch.nn.Module):
    """One of the ResNet's basic blocks: two 3 by 3 convolutions beside a shortcut, which reshapes where the block
    halves its input or widens it."""

    def __init__(self, channels_in: int, width: int, stride: int) -> None:
        super().__init__()
        self.conv1 = torch.nn.Conv2d(channels_in, width, 3, stride=stride, padding=1, bias=False)
        self.bn1 = torch.nn.BatchNorm2d(width)
        self.conv2 = torch.nn.Conv2d(width, width, 3, padding=1, bias=False)
        self.bn2 = torch.nn.BatchNorm2d(width)
        self.shortcut = torch.nn.Sequential()
        if stride != 1 or channels_in != width:
            self.shortcut = torch.nn.Sequential(
                torch.nn.Conv2d(channels_in, width, 1, stride=stride, bias=False), torch.nn.BatchNorm2d(width)
            )

    def forward(self, heard: torch.Tensor) -> torch.Tensor:
        out = self.bn2(self.conv2(torch.relu(self.bn1(self.conv1(heard)))))
        return torch.relu(out + self.shortcut(heard))


class _Stopwatch:
    """Where one Shared trip's time goes on this machine: the CPU's `preparing` and `reading_out`, each a stretch of
    the CPU's work to time; and the GPU's work, timed by marks the GPU passes as it reaches each stretch's start and
    end, read once the trip has read out what the GPU gave, by when every mark has been passed, so nothing waits for
    the GPU to time it (ADR 120)."""

    def __init__(self) -> None:
        self.preparing = _CpuStretches()
        self.reading_out = _CpuStretches()
        # Each stretch's marks, and whether it was the speech model's.
        self._marks: list[tuple[torch.cuda.Event, torch.cuda.Event, bool]] = []

    @contextlib.contextmanager
    def on_gpu(self, transcribing: bool = False) -> Iterator[None]:
        """A stretch of the GPU's work to time, `transcribing` when it is the speech model's (ADR 120)."""
        # torch leaves its GPU marks unannotated.
        start, end = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)  # type: ignore[no-untyped-call]
        start.record()  # type: ignore[no-untyped-call]
        yield
        end.record()  # type: ignore[no-untyped-call]
        self._marks.append((start, end, transcribing))

    def gpu(self, transcribing: bool | None = None) -> float:
        """How long, in seconds, the GPU worked on the trip's stretches, or only on those `transcribing` or not when it
        says, once everything they gave has been read out."""
        return (
            sum(
                start.elapsed_time(end)  # type: ignore[no-untyped-call]
                for start, end, its in self._marks
                if transcribing in (None, its)
            )
            / 1000
        )


class _CpuStretches:
    """Stretches of the CPU's work of one kind, each timed while inside it, adding up to `seconds`, on the machine's
    own counter rather than the session's clock, as they time the machine."""

    def __init__(self) -> None:
        self.seconds = 0.0
        self._started = 0.0

    def __enter__(self) -> None:
        self._started = time.perf_counter()

    def __exit__(self, *_: object) -> None:
        self.seconds += time.perf_counter() - self._started
