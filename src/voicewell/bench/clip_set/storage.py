"""The Test clip set."""

import dataclasses
import hashlib
import io
import json
import os
import shutil
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import soundfile

from voicewell.bench.clip_set.definitions import (
    PHONE_RATE,
    AnswerLine,
    ComposedClip,
    Layout,
    Recipe,
    Span,
    Word,
)
from voicewell.home_shelf import HomeShelf
from voicewell.bench.stopped import Stopped
from voicewell.bubbles import BubbleDials
from voicewell.bubbles.translator import Translator
from voicewell.clock.stepped import SteppedClock
from voicewell.group_voices import GroupVoices
from voicewell.hearing import Listener
from voicewell.played_table import PlayedTable, SavedLine, SimulatedPhone, play_table

__all__ = [
    "RecordingClock",
    "TestClip",
    "TestClipSet",
    "Word",
    "keep_test_clip_set",
    "open_test_clip_set",
]

SETS = "test-clip-sets/"
DESCRIPTION = "set.json"
FORMAT = "test clip set 3"
# The speech model's word timing is a little off the Answer key's; guessed, not measured.
NEAR_SECONDS = 0.5
# Guessed, not measured.
FETCHES_AT_ONCE = 16


class _Recording:
    """Read whole when first heard, and kept from then on."""

    def __init__(self, file: Path) -> None:
        self._file = file
        self._samples: np.ndarray | None = None

    def samples(self) -> np.ndarray:
        if self._samples is None:
            self._samples = np.asarray(soundfile.read(self._file, dtype="int16")[0])
        return self._samples

    def seconds(self) -> float:
        """Without reading it."""
        return float(soundfile.info(self._file).duration)

    def __call__(self, first: int, moments: np.ndarray) -> np.ndarray:
        return self.samples()[first : first + len(moments)]


@dataclass(frozen=True)
class RecordingClock:
    """Where the session's moments fall in a Phone's Recording, which starts at its tap, on its own clock: the
    session's moment `t`, in seconds, is its Recording's second
    `recording_at_session_start + recording_seconds_per_session_second * t`, negative before its tap."""

    recording_at_session_start: float
    recording_seconds_per_session_second: float


@dataclass(frozen=True)
class _ClipPhone:
    simulated: SimulatedPhone
    recording: _Recording
    # The Recording's file, which the Watching page streams.
    file: Path

    @property
    def recording_clock(self) -> RecordingClock:
        clock = self.simulated.clock
        return RecordingClock(clock(0.0) - self.simulated.taps_at_own_clock, clock(1.0) - clock(0.0))


class ClipReading(Protocol):
    """How a clip's Phones read what is said, which Replay's own reading gives."""

    @property
    def reads_in(self) -> str | None: ...

    @property
    def bubble_dials(self) -> BubbleDials: ...

    def translator(self, session_clock: SteppedClock) -> Translator: ...


@dataclass(frozen=True)
class TestClip:
    """Its Answer key is in seconds of the first Phone's audio. Each Phone plays as composed, so it is alike in every
    run."""

    name: str
    scenario: str
    phones: Mapping[str, _ClipPhone]
    answer_key: tuple[AnswerLine, ...]
    # A fingerprint of everything its Phones send but when: the same exactly when the audio is.
    audio: str

    async def play(self, listener: Listener, reading: ClipReading, voices: GroupVoices) -> PlayedTable:
        """The table its Phones make as composed, read as `reading` says, with the Group's Remembered voices. At its end
        each voice is named after whoever said most of its words, which helps later clips only, never its own scores."""
        phones = {
            name: dataclasses.replace(phone.simulated, reads_in=reading.reads_in) for name, phone in self.phones.items()
        }
        return await play_table(
            listener,
            phones,
            self.seconds(),
            voices,
            reading.translator,
            self._names_at_the_end,
            bubble_dials=reading.bubble_dials,
        )

    def _names_at_the_end(self, played: PlayedTable) -> dict[int, str]:
        said: dict[int, Counter[str]] = {}
        for line in played.saved:
            said.setdefault(line.voice, Counter()).update(
                person for person in self.who_said(line) if person is not None
            )
        shown = played.shown[next(iter(self.phones))][-1].names
        return {
            voice: person
            for voice, people in said.items()
            if people and shown.get(voice) != (person := people.most_common(1)[0][0])
        }

    def who_said(self, line: SavedLine) -> tuple[str | None, ...]:
        """By the Answer key: who said the nearest word close by, the same word first; None for an extra word."""
        return tuple(self._who_said(word.text, word.start, word.end) for word in line.words)

    def _who_said(self, text: str, start: float, end: float) -> str | None:
        middle = (start + end) / 2
        near = [
            (_spelt(word.text) != _spelt(text), abs((word.start_s + word.end_s) / 2 - middle), line.speaker)
            for line in self.answer_key
            for word in line.words
            if word.start_s - NEAR_SECONDS <= end and start <= word.end_s + NEAR_SECONDS
        ]
        return min(near)[2] if near else None

    def seconds(self) -> float:
        """Its first Phone records all of it."""
        return next(iter(self.phones.values())).recording.seconds()


@dataclass(frozen=True)
class _KeptPhone:
    name: str
    file: str
    sha256: str
    taps_at_own_clock: float
    clock_offset: float
    drift_ppm: float
    missing: tuple[Span, ...]
    round_trips: Span
    seed: int

    def plays_as(self, recording: "_Recording") -> SimulatedPhone:
        return SimulatedPhone(
            recording,
            PHONE_RATE,
            taps_at_own_clock=self.taps_at_own_clock,
            clock_offset=self.clock_offset,
            drift_ppm=self.drift_ppm,
            missing=self.missing,
            round_trips=self.round_trips,
            seed=self.seed,
        )


@dataclass(frozen=True)
class _KeptClip:
    name: str
    scenario: str
    recipe: Any
    seed: int
    phones: tuple[_KeptPhone, ...]
    answer_key: tuple[AnswerLine, ...]

    def audio(self) -> str:
        sent = [[phone.sha256, phone.missing] for phone in self.phones]
        return hashlib.sha256(json.dumps(sent).encode()).hexdigest()


def _written(clips: Sequence[tuple[_KeptClip, Layout]]) -> bytes:
    """Its SHA-256 is the set's fingerprint. Each clip's layout is kept for a person checking it; nothing reads it."""
    test_clips = [{**dataclasses.asdict(clip), "layout": dataclasses.asdict(layout)} for clip, layout in clips]
    return json.dumps({"format": FORMAT, "test_clips": test_clips}, indent=1, sort_keys=True).encode()


def _read(description: bytes) -> tuple[_KeptClip, ...]:
    return tuple(
        _KeptClip(
            clip["name"],
            clip["scenario"],
            clip["recipe"],
            clip["seed"],
            tuple(
                _KeptPhone(
                    **{
                        **phone,
                        "missing": tuple((start, end) for start, end in phone["missing"]),
                        "round_trips": tuple(phone["round_trips"]),
                    }
                )
                for phone in clip["phones"]
            ),
            tuple(
                AnswerLine(
                    line["speaker"], line["start_s"], line["end_s"], tuple(Word(**word) for word in line["words"])
                )
                for line in clip["answer_key"]
            ),
        )
        for clip in json.loads(description)["test_clips"]
    )


def keep_test_clip_set(
    scenarios: Sequence[Recipe], compose: Callable[[Recipe, int], ComposedClip], shelf: HomeShelf, local_copies: Path
) -> str:
    """Keeps the set on `shelf`, with a copy in `local_copies`, and returns its fingerprint. The same clips composed
    make the same set."""
    making = local_copies / f"making-{os.getpid()}"
    shutil.rmtree(making, ignore_errors=True)
    clips = []
    for recipe in scenarios:
        for name, seed in _clips_of(recipe):
            clip = compose(recipe, seed)
            phones = []
            for number, phone in enumerate(clip.phones, start=1):
                file = f"{name}/phone-{number}.flac"
                flac = io.BytesIO()
                soundfile.write(flac, phone.audio, PHONE_RATE, format="FLAC", subtype="PCM_16")
                (making / name).mkdir(parents=True, exist_ok=True)
                (making / file).write_bytes(flac.getvalue())
                simulated = phone.plays_as
                phones.append(
                    _KeptPhone(
                        f"phone-{number}",
                        file,
                        hashlib.sha256(flac.getvalue()).hexdigest(),
                        simulated.taps_at_own_clock,
                        simulated.clock_offset,
                        simulated.drift_ppm,
                        simulated.missing,
                        simulated.round_trips,
                        simulated.seed,
                    )
                )
            clips.append(
                (
                    _KeptClip(name, recipe.scenario, _as_json(recipe), seed, tuple(phones), tuple(clip.answer_key)),
                    clip.layout,
                )
            )
    description = _written(clips)
    fingerprint = hashlib.sha256(description).hexdigest()
    for kept, _ in clips:
        for kept_phone in kept.phones:
            shelf.put(f"{SETS}{fingerprint}/{kept_phone.file}", (making / kept_phone.file).read_bytes())
    # The description goes last, so a set whose description is kept is whole.
    shelf.put(f"{SETS}{fingerprint}/{DESCRIPTION}", description)
    (making / DESCRIPTION).write_bytes(description)
    shutil.rmtree(local_copies / fingerprint, ignore_errors=True)
    making.rename(local_copies / fingerprint)
    return fingerprint


def open_test_clip_set(
    scenarios: Sequence[Recipe], fingerprint: str, shelf: HomeShelf, local_copies: Path
) -> "TestClipSet":
    """The Test clip set `fingerprint` kept on `shelf`, copied to `local_copies` as its clips are asked for. Stops,
    having fetched only its description, when it was made from recipes other than `scenarios`."""
    _fetch_file(DESCRIPTION, fingerprint, fingerprint, shelf, local_copies / fingerprint)
    kept_bytes = (local_copies / fingerprint / DESCRIPTION).read_bytes()
    wanted = {
        (name, recipe.scenario, json.dumps(_as_json(recipe), sort_keys=True), seed)
        for recipe in scenarios
        for name, seed in _clips_of(recipe)
    }
    kept = {
        (clip.name, clip.scenario, json.dumps(clip.recipe, sort_keys=True), clip.seed) for clip in _read(kept_bytes)
    }
    if differing := sorted({clip[1] for clip in wanted ^ kept}):
        raise Stopped(
            f"The Test clip set {fingerprint[:8]} was made from other recipes than the code's for "
            f"{', '.join(differing)}, so nothing was played. Either {_REMAKE}, or put the recipes back."
        )
    return TestClipSet(tuple(scenarios), fingerprint, kept_bytes, shelf, local_copies)


class TestClipSet:
    """Gives its Test clips from this machine's copy, fetching each file from the Home shelf once, and keeps
    its Test clips' reference translations, key questions and best cases beside it on the Home shelf."""

    def __init__(
        self, scenarios: tuple[Recipe, ...], fingerprint: str, description: bytes, shelf: HomeShelf, local_copies: Path
    ) -> None:
        self.fingerprint = fingerprint
        self._references = f"{SETS}{fingerprint}/reference-translations/"
        self._key_questions = f"{SETS}{fingerprint}/key-questions/"
        self._best_cases = f"{SETS}{fingerprint}/best-cases/"
        kept = {clip.name: clip for clip in _read(description)}
        # Checked against the recipes when opened, so every name is there.
        self._scenarios = tuple((recipe, tuple(kept[name] for name, _ in _clips_of(recipe))) for recipe in scenarios)
        self._shelf = shelf
        self._copy = local_copies / fingerprint

    def first(self, count: int) -> dict[str, tuple[TestClip, ...]]:
        """The first `count` Test clips of each Scenario, by Scenario, fetching only their files."""
        chosen = [(recipe, clips[:count]) for recipe, clips in self._scenarios]
        _fetch([clip for _, clips in chosen for clip in clips], self.fingerprint, self._shelf, self._copy)
        return {recipe.scenario: tuple(self._test_clip(clip) for clip in clips) for recipe, clips in chosen}

    def test_clips_named(self, names: Collection[str]) -> tuple[TestClip, ...]:
        """In the set's order, fetching only their files."""
        named = [clip for _, clips in self._scenarios for clip in clips if clip.name in names]
        _fetch(named, self.fingerprint, self._shelf, self._copy)
        return tuple(self._test_clip(clip) for clip in named)

    def reference_translation(self, name: str) -> str | None:
        """The Test clip `name`'s kept reference translation, if one is kept."""
        kept = f"{self._references}{name}.txt"
        return self._shelf.get(kept).decode() if kept in self._shelf.names(self._references) else None

    def keep_reference_translation(self, name: str, translation: str) -> None:
        """Keeps `translation` as the Test clip `name`'s reference translation on the Home shelf, beside this set, so
        `reference_translation` returns it in every later run; one kept before is replaced."""
        self._shelf.put(f"{self._references}{name}.txt", translation.encode())

    def key_questions(self, name: str) -> str | None:
        """The Test clip `name`'s kept clauses and key questions, if kept."""
        kept = f"{self._key_questions}{name}.json"
        return self._shelf.get(kept).decode() if kept in self._shelf.names(self._key_questions) else None

    def keep_key_questions(self, name: str, kept: str) -> None:
        """Keeps `kept` as the Test clip `name`'s clauses and key questions on the Home shelf, beside this set, so
        `key_questions` returns it in every later run."""
        self._shelf.put(f"{self._key_questions}{name}.json", kept.encode())

    def best_case(self, name: str) -> str | None:
        """The Test clip `name`'s kept best case, if kept."""
        kept = f"{self._best_cases}{name}.json"
        return self._shelf.get(kept).decode() if kept in self._shelf.names(self._best_cases) else None

    def keep_best_case(self, name: str, kept: str) -> None:
        """Keeps `kept` as the Test clip `name`'s best case on the Home shelf, beside this set, so `best_case` returns
        it in every later run; one kept before is replaced."""
        self._shelf.put(f"{self._best_cases}{name}.json", kept.encode())

    def _test_clip(self, clip: _KeptClip) -> TestClip:
        phones = {}
        for phone in clip.phones:
            file = self._copy / phone.file
            recording = _Recording(file)
            phones[phone.name] = _ClipPhone(phone.plays_as(recording), recording, file)
        return TestClip(clip.name, clip.scenario, phones, clip.answer_key, clip.audio())


def _fetch(clips: Sequence[_KeptClip], fingerprint: str, shelf: HomeShelf, copy: Path) -> None:
    """A file counts only once whole, so runs fetching at once, or a crash, leave no half file. Several at once, since
    one at a time left a rented GPU idle for most of its first 20 minutes."""
    with ThreadPoolExecutor(FETCHES_AT_ONCE) as fetching_at_once:
        list(
            fetching_at_once.map(
                lambda phone: _fetch_file(phone.file, phone.sha256, fingerprint, shelf, copy),
                [phone for clip in clips for phone in clip.phones],
            )
        )


# What a person does when a kept set no longer matches the code, said for either set.
_REMAKE = (
    "remake the set with scripts/bench remake (scripts/bench remake --fitting for the Fitting clip set) and record the "
    "fingerprint it prints as TEST_CLIP_SET (FITTING_CLIP_SET for the Fitting clip set) in "
    "src/voicewell/bench/clip_set/scenarios.py"
)


def _fetch_file(name: str, sha256: str, fingerprint: str, shelf: HomeShelf, copy: Path) -> None:
    file = copy / name
    if file.exists():
        return
    content = shelf.get(f"{SETS}{fingerprint}/{name}")
    if hashlib.sha256(content).hexdigest() != sha256:
        raise Stopped(
            f"{name} came back from the Home shelf changed, so nothing was played: the copy there no longer matches "
            f"the Test clip set. Run the Bench again; if it comes back changed again, {_REMAKE}."
        )
    file.parent.mkdir(parents=True, exist_ok=True)
    fetching = file.with_name(f"{file.name}.fetching-{os.getpid()}")
    fetching.write_bytes(content)
    fetching.rename(file)


def _clips_of(recipe: Recipe) -> list[tuple[str, int]]:
    """With its recipe, a clip's name and seed define it alone."""
    slug = recipe.scenario.lower().replace(" ", "-")
    return [
        (f"{slug}-{number}", int(np.random.SeedSequence([recipe.seed, number]).generate_state(1)[0]))
        for number in range(1, recipe.clips + 1)
    ]


def _as_json(value: Recipe) -> Any:
    """As JSON reads it back, tuples as lists."""
    return json.loads(json.dumps(dataclasses.asdict(value)))


def _spelt(word: str) -> str:
    return "".join(letter for letter in word.casefold() if letter.isalnum())
