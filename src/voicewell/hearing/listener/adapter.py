"""The GPU listener (ADRs 18, 24, 37): the Listener's adapter, hearing every Phone with the app's pinned pair of models
on this machine's GPU, in Shared trips (ADR 36)."""

import sys
import bisect
from collections.abc import Sequence
from typing import Any

import torch
from transformers import AutoModelForAudioFrameClassification, AutoModelForCTC, AutoProcessor
from transformers.models.nemotron3_diarization.modeling_nemotron3_diarization import (
    Nemotron3DiarizationSpeakerCache,
)

from voicewell.hearing.listener import RATE, Guesses, Heard, SpeakerTurn, Window

# The speech model's pinned build, run at half precision (ADR 37).
SPEECH_MODEL = "hf-audio/omniasr-ctc-3b-v2"
SPEECH_MODEL_REVISION = "e7483763385b84177e31d6c211ba6e95b3be1688"
# The Diarizer's pinned build, at full precision in its low_latency streaming mode (ADR 18).
DIARIZER = "nvidia/Nemotron-3-Diarization"
DIARIZER_REVISION = "52a432672732425e4c19765b9fec9b5810e6f4ba"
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


class GpuModels:
    """Both of the GPU listener's models, each at its pinned build, loaded once on this machine's GPU and shared by
    every session it hears, downloading them first when this machine has none, with HF_TOKEN's key.

    Stops the program, saying why, before downloading or loading anything, when this machine has no GPU to hear on:
    the models never run on a CPU (ADR 24).
    """

    def __init__(self) -> None:
        if not torch.cuda.is_available():
            sys.exit(
                "The GPU listener can't start: PyTorch finds no working GPU on this machine, and the models never run "
                "on a CPU (ADR 24)"
            )
        self.device = torch.device("cuda")
        self.speech_model: Any = AutoModelForCTC.from_pretrained(
            SPEECH_MODEL, revision=SPEECH_MODEL_REVISION, dtype=torch.float16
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
            DIARIZER, revision=DIARIZER_REVISION, dtype=torch.float32
        )
        self.diarizer.to(self.device).eval()
        self.diarizer_processor: Any = AutoProcessor.from_pretrained(DIARIZER, revision=DIARIZER_REVISION)  # type: ignore[no-untyped-call]
        self.diarizer_processor.set_streaming_mode(DIARIZER_MODE)


class GpuListener:
    """The Listener the app is tuned for: one session's hearing through `models`, each Phone with a Diarizer stream
    of its own.

    The speech model hears each window whole, windows of one length together and never padded, and passes on its 16
    likeliest guesses at each of its moments, spread evenly over the window. The Diarizer hears each Phone's audio
    once, in its streaming steps, every Phone's next step in one run, and says who talked in each of its 10 ms
    frames once it has heard the look-ahead after it, about a second later; so a Phone's last second is never
    diarized, as the Listener isn't told when a Phone's Recording ends.
    """

    builds: tuple[str, ...] = (
        f"Omnilingual CTC 3B, {SPEECH_MODEL} at {SPEECH_MODEL_REVISION}, half precision",
        f"Nemotron 3 Diarization, {DIARIZER} at {DIARIZER_REVISION}, full precision, {DIARIZER_MODE} mode",
    )

    def __init__(self, models: GpuModels) -> None:
        self._models = models
        self._streams: dict[int, _DiarizerStream] = {}

    async def hear(self, windows: Sequence[Window]) -> list[Heard]:
        # Heard where the session runs, so a session's trips stay one after another (ADR 36).
        with torch.inference_mode():
            guesses = self._guesses(windows)
            turns = self._turns(windows)
        return [
            Heard(window.phone, guessed, turned)
            for window, guessed, turned in zip(windows, guesses, turns, strict=True)
        ]

    def _guesses(self, windows: Sequence[Window]) -> list[tuple[Guesses, ...]]:
        models = self._models
        guesses: list[tuple[Guesses, ...]] = [() for _ in windows]
        by_length: dict[int, list[int]] = {}
        for number, window in enumerate(windows):
            if len(window.samples) >= SHORTEST_WINDOW:
                by_length.setdefault(len(window.samples), []).append(number)
        for length, numbers in by_length.items():
            heard = torch.stack([windows[number].samples for number in numbers]).to(models.device, torch.float32)
            # Each window to zero mean and unit variance, as the speech model's own processor does.
            heard = torch.nn.functional.layer_norm(heard, (length,), eps=1e-5)
            scores = models.speech_model(input_values=heard[:, None].to(models.speech_model.dtype)).logits
            # Likeliest first, equal scores by the lowest token, so a GPU picks the same guesses every time.
            likeliest = (-scores.float()).sort(dim=-1, stable=True).indices[..., :GUESSES].cpu().tolist()
            for number, moments in zip(numbers, likeliest, strict=True):
                window = windows[number]
                moment = length / RATE / len(moments)
                guesses[number] = tuple(
                    Guesses(
                        window.starts_at + n * moment,
                        window.starts_at + (n + 1) * moment,
                        tuple(dict.fromkeys(models.spellings[token] for token in tokens)),
                    )
                    for n, tokens in enumerate(moments)
                )
        return guesses

    def _turns(self, windows: Sequence[Window]) -> list[tuple[SpeakerTurn, ...]]:
        """Each window's Diarizer turns, every Phone's steps taken in order and each Phone's next step heard in one
        run with the other Phones' next steps."""
        steps_of_window: list[list[_Step]] = []
        steps_of_phone: dict[int, list[_Step]] = {}
        for window in windows:
            stream = self._streams.setdefault(window.phone, _DiarizerStream(self._models.diarizer_processor))
            steps = stream.steps(window)
            steps_of_window.append(steps)
            steps_of_phone.setdefault(window.phone, []).extend(steps)
        rounds = max((len(steps) for steps in steps_of_phone.values()), default=0)
        for round_number in range(rounds):
            together = [steps[round_number] for steps in steps_of_phone.values() if round_number < len(steps)]
            self._step_together(together)
        turns = [tuple(turn for step in steps for turn in step.turns()) for steps in steps_of_window]
        for stream in self._streams.values():
            stream.forget_heard()
        return turns

    def _step_together(self, steps: Sequence["_Step"]) -> None:
        """One streaming step of each of several Phones' Diarizer streams in one run of the Diarizer, each hearing
        what it would alone: its own memory of its speakers, then its chunk, lined up from the start, with the shorter
        ones' ends masked from them and silenced before the one layer that looks at a frame's neighbours (ADR 36)."""
        models = self._models
        diarizer = models.diarizer
        processor = models.diarizer_processor
        seen = [
            processor(
                step.samples,
                sampling_rate=RATE,
                is_streaming=True,
                is_first_audio_chunk=step.stream.memory is None,
                is_last_audio_chunk=False,
            )
            for step in steps
        ]
        features = torch.cat([view["input_features"] for view in seen]).to(models.device)
        lookahead = seen[0]["num_lookahead_frames"]
        chunk_embeds = diarizer.model.audio_tower.embedder(features)
        _, frames, hidden = chunk_embeds.shape
        chunk_frames = frames - lookahead
        memories = [
            step.stream.memory or Nemotron3DiarizationSpeakerCache(diarizer.config.streaming_config) for step in steps
        ]
        remembered = [memory.get_embeds(chunk_embeds[n : n + 1]) for n, memory in enumerate(memories)]
        lengths = [each.shape[1] + frames for each in remembered]
        longest = max(lengths)
        heard = chunk_embeds.new_zeros(len(steps), longest, hidden)
        for n, each in enumerate(remembered):
            heard[n, : lengths[n]] = torch.cat([each[0], chunk_embeds[n]])
        mask = torch.arange(longest, device=heard.device)[None] < torch.tensor(lengths, device=heard.device)[:, None]
        places = torch.arange(longest, device=heard.device)[None]
        encoded = diarizer.model.audio_tower(inputs_embeds=heard, attention_mask=mask, position_ids=places)
        encoded = diarizer.model.proj(encoded.last_hidden_state) * mask[..., None].to(heard.dtype)
        logits = diarizer.classifier(diarizer.model.upsampler(encoded))
        per_frame = logits.shape[1] // longest
        for n, (step, memory) in enumerate(zip(steps, memories, strict=True)):
            step.stream.memory = memory
            memory.update(
                heard[n : n + 1, : lengths[n]],
                logits[n : n + 1, : lengths[n] * per_frame],
                diarizer.silence_embeds,
                chunk_frames,
            )
            start = remembered[n].shape[1] * per_frame
            step.chances = logits[n, start : start + chunk_frames * per_frame].sigmoid().cpu()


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
            steps.append(_Step(self, self._audio[begin - self._audio_from : end - self._audio_from].numpy(), frame))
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

    def forget_heard(self) -> None:
        """Forgets where the windows began whose audio every step yet to come starts after."""
        sample = (self._next_frame or 0) * DIARIZER_FRAME_SAMPLES
        while len(self._anchors) > 1 and self._anchors[1][0] <= sample:
            self._anchors.pop(0)


class _Step:
    """One streaming step of a Diarizer stream: its chunk of audio, the stream's frame it starts at, and, once heard,
    each speaker's chance of talking in each of its frames."""

    def __init__(self, stream: _DiarizerStream, samples: Any, first_frame: int) -> None:
        self.stream = stream
        self.samples = samples
        self.first_frame = first_frame
        self.chances = torch.zeros(0)

    def turns(self) -> list[SpeakerTurn]:
        """Every stretch of the step's frames in which a speaker talked, as turns on the session's clock."""
        talking = self.chances > TALKING
        turns = []
        for speaker in range(talking.shape[1]):
            edges = torch.diff(torch.nn.functional.pad(talking[:, speaker].int(), (1, 1))).nonzero()[:, 0].tolist()
            for start, end in zip(edges[::2], edges[1::2], strict=True):
                turns.append(
                    SpeakerTurn(
                        speaker,
                        self.stream.time(self.first_frame + start),
                        self.stream.time(self.first_frame + end),
                    )
                )
        return sorted(turns, key=lambda turn: (turn.start, turn.speaker))
