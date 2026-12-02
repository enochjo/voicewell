"""The GPU listener (ADRs 18, 24, 37): the Listener's adapter, hearing every Phone with the app's pinned models on this
machine's GPU, in Shared trips (ADR 36), and giving each of every Phone's turns a voiceprint (#225)."""

import bisect
import contextlib
import logging
import os
import sys
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

import torch
import torchaudio.compliance.kaldi
from huggingface_hub import hf_hub_download
from transformers import AutoModelForAudioFrameClassification, AutoModelForCTC, AutoProcessor
from transformers.models.nemotron3_diarization.modeling_nemotron3_diarization import (
    Nemotron3DiarizationSpeakerCache,
)

from voicewell.hearing.listener import RATE, Guess, Guesses, Heard, SpeakerTurn, Spent, Trip, Voiceprint, Window
from voicewell.hearing.listener.cores import cores_offered

log = logging.getLogger(__name__)

# The speech model's pinned build, run at half precision (ADR 37).
SPEECH_MODEL = "hf-audio/omniasr-ctc-3b-v2"
SPEECH_MODEL_REVISION = "e7483763385b84177e31d6c211ba6e95b3be1688"
SPEECH_MODEL_PRECISION = torch.float16
# Each window is brought to zero mean and unit variance at this precision, before the speech model hears it at its own.
SPEECH_NORM_PRECISION = torch.float32
# The Diarizer's pinned build, at full precision in its low_latency streaming mode (ADR 18).
DIARIZER = "nvidia/Nemotron-3-Diarization"
DIARIZER_REVISION = "52a432672732425e4c19765b9fec9b5810e6f4ba"
DIARIZER_PRECISION = torch.float32
DIARIZER_MODE = "low_latency"
# How many of the speech model's guesses each moment keeps, likeliest first (ADR 12).
GUESSES = 16
# The shortest window, in samples, the speech model can hear at all: 25 ms, its first layers' reach, from the kernels
# and strides in its pinned build's config.
SHORTEST_WINDOW = 400
# A Diarizer speaker is talking in a frame whose chance of it passes this, the Diarizer's own default.
TALKING = 0.5
# The audio, in samples, behind each frame of the Diarizer's: 10 ms.
DIARIZER_FRAME_SAMPLES = 160
# The voiceprint model's pinned build, WeSpeaker's ResNet34-LM trained on VoxCeleb, at full precision: its weights
# alone, CC BY 4.0, the same as pyannote's copy measured in docs/research/voiceprint-models-on-test-clips.md.
VOICEPRINT_MODEL = "Wespeaker/wespeaker-voxceleb-resnet34-LM"
VOICEPRINT_MODEL_REVISION = "f0c48c298fd835726c27956a5d617bad7115627e"
VOICEPRINT_MODEL_PRECISION = torch.float32
# The shortest stretch, in samples, a voiceprint is taken over: 0.25 s. An unmeasured starting value (ADR 61), above
# the 0.11 s the model needs to pool over at all; no measurement yet says how a shorter or longer one tells voices
# apart.
SHORTEST_VOICEPRINT = 4000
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
# Each precision as builds names it, in words of the app's own rather than torch's, so a torch upgrade renaming one
# never makes a Recorded hearing stale.
_PRECISION = {torch.float16: "half precision", torch.float32: "full precision"}

# Where Linux mounts the machine's cgroups, which hold its container's CPU limits.
CGROUPS = Path("/sys/fs/cgroup")


class GpuModels:
    """The GPU listener's three models, each at its pinned build, loaded once on this machine's GPU and shared by
    every session it hears, downloading them first when this machine has none, with HF_TOKEN's key. Made once per
    program: first it counts the CPU cores this machine offers, by `cores_offered`, from the cores the process may run
    on and the container limits kept under CGROUPS; writes that number as an App log entry and keeps it as
    `cores_offered`; and, before loading either model, holds the whole program's CPU threads for the models' work to
    it.

    Stops the program, saying why, before downloading or loading anything, when this machine has no GPU to hear on:
    the models never run on a CPU (ADR 24).
    """

    def __init__(self) -> None:
        # Linux alone offers the affinity, and a machine with a GPU to hear on runs Linux; elsewhere, such as the Mac
        # the checks run on, which has no GPU to hear on, every core the machine has.
        affinity = (
            len(os.sched_getaffinity(0))  # type: ignore[attr-defined,unused-ignore]
            if hasattr(os, "sched_getaffinity")
            else os.cpu_count() or 1
        )
        cores = cores_offered(affinity, CGROUPS)
        log.info("This machine offers hearing %d CPU cores", cores)
        self.cores_offered = cores
        if not torch.cuda.is_available():
            sys.exit(
                "The GPU listener can't start: PyTorch finds no working GPU on this machine, and the models never run "
                "on a CPU (ADR 24)"
            )
        # Left alone, the library starts a CPU thread per core of the whole host, which fight over the few cores a
        # container offers; held to those, the CPU's busy share halved (docs/research/phone-ladder.md, #813).
        torch.set_num_threads(cores)
        self.device = torch.device("cuda")
        self.speech_model: Any = AutoModelForCTC.from_pretrained(
            SPEECH_MODEL, revision=SPEECH_MODEL_REVISION, dtype=SPEECH_MODEL_PRECISION
        )
        self.speech_model.to(self.device).eval()
        # transformers leaves AutoProcessor.from_pretrained unannotated.
        tokenizer = AutoProcessor.from_pretrained(SPEECH_MODEL, revision=SPEECH_MODEL_REVISION).tokenizer  # type: ignore[no-untyped-call]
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
        # Read for its streaming steps' sizes and its view's settings only; the view is made on the GPU (ADR 36).
        self.diarizer_processor: Any = AutoProcessor.from_pretrained(DIARIZER, revision=DIARIZER_REVISION)  # type: ignore[no-untyped-call]
        self.diarizer_processor.set_streaming_mode(DIARIZER_MODE)
        self.diarizer_view = _DiarizerView(self.diarizer_processor, self.device)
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


class GpuListener:
    """The Listener the app is tuned for: one session's hearing through `models`, each Phone with a Diarizer stream
    of its own.

    The speech model hears each window transcribed whole, windows of one length together and never padded, and passes on its GUESSES
    likeliest guesses at each of its moments, spread evenly over the window, each scored by its log-softmax; where
    several of its tokens spell the same, as its silent ones do, the likeliest's score stands for them. The Diarizer
    hears each Phone's audio once, in its streaming steps, every Phone's next step in one run, and says who talked in
    each of its 10 ms frames once it has heard the look-ahead after it, about a second later; so a Phone's last second
    is never diarized, as the Listener isn't told when a Phone's Recording ends. The voiceprint model hears each turn
    alone, over its speaker's talking without a break up to the turn's end, as far back as the turn's window holds,
    and at least SHORTEST_VOICEPRINT samples, reaching back before the turn where that is shorter, or past its end
    when it ends nearer than that to the Phone's first sample.
    """

    # Made from the numbers that change what the models hear, so changing any of them makes every Recorded hearing
    # stale (ADRs 46, 68).
    builds: tuple[str, ...] = (
        f"Omnilingual CTC 3B, {SPEECH_MODEL} at {SPEECH_MODEL_REVISION}, {_PRECISION[SPEECH_MODEL_PRECISION]}, "
        f"{GUESSES} guesses with log scores, each window at least {SHORTEST_WINDOW} samples at {RATE} a second, "
        f"brought to zero mean and unit variance at {_PRECISION[SPEECH_NORM_PRECISION]}, guarded by "
        f"{SPEECH_NORM_GUARD}",
        f"Nemotron 3 Diarization, {DIARIZER} at {DIARIZER_REVISION}, {_PRECISION[DIARIZER_PRECISION]}, "
        f"{DIARIZER_MODE} mode, its view of the sound made on the GPU, its log guarded by {DIARIZER_LOG_GUARD}, "
        f"frames of {DIARIZER_FRAME_SAMPLES} samples, talking above {TALKING}",
        f"WeSpeaker ResNet34-LM, {VOICEPRINT_MODEL} at {VOICEPRINT_MODEL_REVISION}, "
        f"{_PRECISION[VOICEPRINT_MODEL_PRECISION]}, over each turn's talking without a break in its window, at least "
        f"{SHORTEST_VOICEPRINT} samples, hearing {VOICEPRINT_BANDS} Kaldi filter banks over {VOICEPRINT_FRAME_MS} ms "
        f"{VOICEPRINT_WINDOW} frames {VOICEPRINT_SHIFT_MS} ms apart, no dither, no energy, of sound scaled by "
        f"{VOICEPRINT_SCALE}, its spread guarded by {VOICEPRINT_SPREAD_GUARD}",
    )

    def __init__(self, models: GpuModels) -> None:
        self._models = models
        self._streams: dict[int, _DiarizerStream] = {}
        # Where the last trip ended, on this machine's own counters of time passed and of the CPU time this program
        # used; before the first, where the session started.
        self._last_ended = time.perf_counter()
        self._cpu_used = time.process_time()

    async def hear(self, windows: Sequence[Window]) -> Trip:
        """Keeps the Listener's promise, with every measure of how this machine spent the trip; the GPU's work is
        timed by marks the GPU passes, so nothing waits for the GPU to time it (ADR 36)."""
        started = time.perf_counter()
        watch = _Stopwatch()
        # Heard where the session runs, so a session's trips stay one after another (ADR 36).
        with torch.inference_mode():
            guesses = self._guesses(windows, watch)
            turns = self._turns(windows, watch)
        ended, cpu_used = time.perf_counter(), time.process_time()
        cores = self._models.cores_offered
        since = ended - self._last_ended
        gpu = watch.gpu()
        spent = Spent(
            trip=round(ended - started, 3),
            preparing=round(watch.preparing.seconds, 3),
            gpu=round(gpu, 3),
            reading_out=round(watch.reading_out.seconds, 3),
            cores_offered=cores,
            cpu_busy=round((cpu_used - self._cpu_used) / (since * cores), 3),
            gpu_busy=round(gpu / since, 3),
        )
        self._last_ended, self._cpu_used = ended, cpu_used
        heard = [
            Heard(window.phone, guessed, turned)
            for window, guessed, turned in zip(windows, guesses, turns, strict=True)
        ]
        return Trip(heard, spent)

    def _guesses(self, windows: Sequence[Window], watch: "_Stopwatch") -> list[tuple[Guesses, ...]]:
        models = self._models
        guesses: list[tuple[Guesses, ...]] = [() for _ in windows]
        by_length: dict[int, list[int]] = {}
        for number, window in enumerate(windows):
            if window.transcribed and len(window.samples) >= SHORTEST_WINDOW:
                by_length.setdefault(len(window.samples), []).append(number)
        for length, numbers in by_length.items():
            with watch.preparing:
                heard = torch.stack([windows[number].samples for number in numbers]).to(
                    models.device, SPEECH_NORM_PRECISION
                )
            with watch.on_gpu():
                # Each window to zero mean and unit variance, as the speech model's own processor does.
                heard = torch.nn.functional.layer_norm(heard, (length,), eps=SPEECH_NORM_GUARD)
                logits = models.speech_model(input_values=heard[:, None].to(models.speech_model.dtype)).logits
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
                    window = windows[number]
                    moment = length / RATE / len(scored)
                    moments = []
                    for n, (scores_at, tokens_at) in enumerate(zip(scored, tokens, strict=True)):
                        # Each spelling once, at its likeliest token's score.
                        spelt: dict[str, float] = {}
                        for token, score in zip(tokens_at, scores_at, strict=True):
                            spelt.setdefault(models.spellings[int(token)], score)
                        moments.append(
                            Guesses(
                                window.starts_at + n * moment,
                                window.starts_at + (n + 1) * moment,
                                tuple(Guess(spelling, score) for spelling, score in spelt.items()),
                            )
                        )
                    guesses[number] = tuple(moments)
        return guesses

    def _turns(self, windows: Sequence[Window], watch: "_Stopwatch") -> list[tuple[SpeakerTurn, ...]]:
        """Each window's Diarizer turns with their voiceprints, every Phone's steps taken in order and each Phone's
        next step heard in one run with the other Phones' next steps."""
        steps_of_window: list[list[_Step]] = []
        steps_of_phone: dict[int, list[_Step]] = {}
        with watch.preparing:
            for window in windows:
                stream = self._streams.setdefault(window.phone, _DiarizerStream(self._models.diarizer_processor))
                steps = stream.steps(window)
                steps_of_window.append(steps)
                steps_of_phone.setdefault(window.phone, []).extend(steps)
        rounds = max((len(steps) for steps in steps_of_phone.values()), default=0)
        for round_number in range(rounds):
            together = [steps[round_number] for steps in steps_of_phone.values() if round_number < len(steps)]
            self._step_together(together, watch)
        with watch.reading_out:
            talks = [[talk for step in steps for talk in step.talks()] for steps in steps_of_window]
            for stream in self._streams.values():
                stream.forget_heard()
        return self._with_voiceprints(windows, talks, watch)

    def _with_voiceprints(
        self, windows: Sequence[Window], talks: Sequence[Sequence["_Talk"]], watch: "_Stopwatch"
    ) -> list[tuple[SpeakerTurn, ...]]:
        """Each window's `talks` as turns, each with the voiceprint of its stretch of the window's audio."""
        models = self._models
        with watch.preparing:
            stretches = []
            for window, talked in zip(windows, talks, strict=True):
                for talk in talked:
                    end = round((talk.end - window.starts_at) * RATE)
                    start = max(min(round((talk.since - window.starts_at) * RATE), end - SHORTEST_VOICEPRINT), 0)
                    # Only a turn ending in a Phone's first 0.25 s reaches past its end instead; the Diarizer has
                    # heard over a second of the window before it gives any turn.
                    end = max(end, start + SHORTEST_VOICEPRINT)
                    stretches.append(window.samples[start:end].to(models.device, torch.float32))
        with watch.on_gpu():
            vectors = [models.voiceprint(stretch) for stretch in stretches]
        with watch.reading_out:
            # Every voiceprint copied back in one go.
            numbers = iter(torch.stack(vectors).cpu().tolist() if vectors else [])
            return [
                tuple(
                    SpeakerTurn(talk.speaker, talk.start, talk.end, Voiceprint(tuple(next(numbers)))) for talk in talked
                )
                for talked in talks
            ]

    def _step_together(self, steps: Sequence["_Step"], watch: "_Stopwatch") -> None:
        """One streaming step of each of several Phones' Diarizer streams in one run of the Diarizer, each hearing
        what it would alone: its own memory of its speakers, then its chunk, lined up from the start, with the shorter
        ones' ends masked from them and silenced before the one layer that looks at a frame's neighbours (ADR 36)."""
        models = self._models
        diarizer = models.diarizer
        processor = models.diarizer_processor
        with watch.preparing:
            rows = models.diarizer_view.rows(steps)
            # A step's own frames, without the look-ahead after them that its next step opens with.
            chunk_frames = processor.num_mel_frames_per_step // processor.subsampling_factor
            memories = [
                step.stream.memory or Nemotron3DiarizationSpeakerCache(diarizer.config.streaming_config)
                for step in steps
            ]
        # The memories' updates stay in the GPU's stretch: each is the GPU's work, given one Phone at a time.
        with watch.on_gpu():
            chunk_embeds = diarizer.model.audio_tower.embedder(models.diarizer_view(rows))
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
                step.stream.memory = memory
                memory.update(
                    heard[n : n + 1, : lengths[n]],
                    logits[n : n + 1, : lengths[n] * per_frame],
                    diarizer.silence_embeds,
                    chunk_frames,
                )
                start = remembered[n].shape[1] * per_frame
                chances.append(logits[n, start : start + chunk_frames * per_frame].sigmoid())
        with watch.reading_out:
            for step, chance in zip(steps, chances, strict=True):
                step.chances = chance.cpu()


class _DiarizerView:
    """The Diarizer's view of the sound: each streaming step's chunk of audio as the log-mel frames the Diarizer hears,
    made for every Phone's step together on `device`, as the pinned library's processor makes them one chunk at a time
    on the CPU, give or take rounding (ADR 36). A stream's first chunk is shorter, its frames centred on its samples;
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

    def rows(self, steps: Sequence["_Step"]) -> "_Rows":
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


class _DiarizerStream:
    """One Phone's Diarizer stream: the audio it is owed, cut into the Diarizer's streaming steps, and its memory of
    the Phone's speakers between them."""

    def __init__(self, processor: Any) -> None:
        self._processor = processor
        self.memory: Nemotron3DiarizationSpeakerCache | None = None
        self._audio = torch.zeros(0)
        # The number, in the stream, of the first sample still held, and of the sample after the last received.
        self._audio_from = 0
        self._received = 0
        # The first frame of the next step, None before the first step.
        self._next_frame: int | None = None
        # Where on the session's clock each window's owed audio began: its number in the stream, and its time.
        self._anchors: list[tuple[int, float]] = []
        # For each speaker, the frame their last turn ended at, and where on the session's clock they began talking
        # without a break up to it.
        self._talking: dict[int, tuple[int, float]] = {}

    def steps(self, window: Window) -> list["_Step"]:
        """The steps the audio `window` owes the Diarizer completes, in order."""
        owed = window.samples[len(window.samples) - window.diarizer_owed :]
        self._anchors.append((self._received, window.starts_at + (len(window.samples) - len(owed)) / RATE))
        self._audio = torch.cat([self._audio, owed])
        self._received += len(owed)
        processor = self._processor
        steps: list[_Step] = []
        while True:
            if self._next_frame is None:
                begin, end, frame = 0, processor.num_samples_first_audio_chunk, 0
            else:
                begin = processor.audio_chunk_start(self._next_frame)
                end, frame = begin + processor.num_samples_per_audio_chunk, self._next_frame
            if end > self._received:
                return steps
            steps.append(_Step(self, self._audio[begin - self._audio_from : end - self._audio_from], frame))
            self._next_frame = frame + processor.num_mel_frames_per_step
            forget = processor.audio_chunk_start(self._next_frame)
            self._audio = self._audio[forget - self._audio_from :]
            self._audio_from = forget

    def time(self, frame: int) -> float:
        """Where the start of the stream's `frame` falls on the session's clock, in seconds from the session's start:
        placed by the window whose owed audio held it."""
        sample = frame * DIARIZER_FRAME_SAMPLES
        received, at = self._anchors[bisect.bisect_right(self._anchors, sample, key=lambda anchor: anchor[0]) - 1]
        return at + (sample - received) / RATE

    def talk(self, speaker: int, first: int, last: int) -> "_Talk":
        """`speaker`'s turn from the stream's frame `first` to just before `last`, on the session's clock, with where
        they began talking without a break up to its end, carried on from a turn of theirs that ended at `first`;
        asked for each turn in the order the stream heard them."""
        began = self.time(first)
        ended_at, since = self._talking.get(speaker, (-1, began))
        since = since if ended_at == first else began
        self._talking[speaker] = (last, since)
        return _Talk(speaker, began, self.time(last), since)

    def forget_heard(self) -> None:
        """Forgets where the windows began whose audio every step yet to come starts after."""
        sample = (self._next_frame or 0) * DIARIZER_FRAME_SAMPLES
        while len(self._anchors) > 1 and self._anchors[1][0] <= sample:
            self._anchors.pop(0)


class _Step:
    """One streaming step of a Diarizer stream: its chunk of audio, the stream's frame it starts at, and, once heard,
    each speaker's chance of talking in each of its frames."""

    def __init__(self, stream: _DiarizerStream, samples: torch.Tensor, first_frame: int) -> None:
        self.stream = stream
        self.samples = samples
        self.first_frame = first_frame
        self.chances = torch.zeros(0)

    def talks(self) -> list["_Talk"]:
        """Every stretch of the step's frames in which a speaker talked, on the session's clock, with where they began
        talking without a break up to its end, within this step or carried on from the stream's steps before; asked
        once per step, each stream's steps in order."""
        talking = self.chances > TALKING
        talks = []
        for speaker in range(talking.shape[1]):
            edges = torch.diff(torch.nn.functional.pad(talking[:, speaker].int(), (1, 1))).nonzero()[:, 0].tolist()
            for start, end in zip(edges[::2], edges[1::2], strict=True):
                talks.append(self.stream.talk(speaker, self.first_frame + start, self.first_frame + end))
        return sorted(talks, key=lambda talk: (talk.start, talk.speaker))


class _Talk(NamedTuple):
    """A Diarizer turn on the session's clock before its voiceprint, and where its speaker began talking without a
    break up to its end."""

    speaker: int
    start: float
    end: float
    since: float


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
    the GPU to time it (ADR 36)."""

    def __init__(self) -> None:
        self.preparing = _CpuStretches()
        self.reading_out = _CpuStretches()
        self._marks: list[tuple[torch.cuda.Event, torch.cuda.Event]] = []

    @contextlib.contextmanager
    def on_gpu(self) -> Iterator[None]:
        # torch leaves its GPU marks unannotated.
        start, end = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)  # type: ignore[no-untyped-call]
        start.record()  # type: ignore[no-untyped-call]
        yield
        end.record()  # type: ignore[no-untyped-call]
        self._marks.append((start, end))

    def gpu(self) -> float:
        """How long, in seconds, the GPU worked on the trip's stretches, once everything they gave has been read out."""
        return sum(start.elapsed_time(end) for start, end in self._marks) / 1000  # type: ignore[no-untyped-call]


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
