"""Clips: the Benchmark's material naming each Source language's Test set and Training set, the turns timed word by
word by a human transcriber, and a set read as it is kept, each Clip's Reference and its Phones played as composed."""

import hashlib
import json
import os
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import soundfile

from voicewell import languages
from voicewell.benchmark.stopped import Stopped
from voicewell.bubbles.translator import Translator
from voicewell.clock.stepped import SteppedClock
from voicewell.group_voices import GroupVoices
from voicewell.home_shelf import HomeShelf
from voicewell.played_table import (
    TODAYS_BUBBLE_DIALS,
    PlayedTable,
    SavedLine,
    SimulatedPhone,
    WhoSpokeWhen,
    play_table,
)


# The Benchmark's material the code beside it reads.
MATERIAL = Path(__file__).parent / "material"
# Its Test set and Training set, by fingerprint.
_CLIPS = "clips.json"
# What a Source language lacks to be played, as refusals say it.
_NO_TEST_SET = "no Test set yet"


@dataclass(frozen=True)
class BenchmarkMaterial:
    """The Benchmark's material kept in `folder`."""

    folder: Path

    def test_set(self, language: str) -> str:
        """The fingerprint of the Test set of `language`, a Source language. Raises Stopped, in one sentence, when it
        has none."""
        fingerprint = self._read(language, _CLIPS).get("test")
        if not fingerprint:
            raise Stopped(f"{languages.english_name(language)} has {_NO_TEST_SET}.")
        return str(fingerprint)

    def has_clips(self, language: str) -> bool:
        """Whether `language` has a Test set of Clips, so it can be played and translated from."""
        return bool(self._read(language, _CLIPS).get("test"))

    def training_set(self, language: str) -> str | None:
        """The fingerprint of `language`'s Training set, which the learned scorers are fitted on; None for none."""
        fingerprint = self._read(language, _CLIPS).get("training")
        return str(fingerprint) if fingerprint else None

    def _read(self, folder: str, file: str) -> dict[str, Any]:
        """What `file` in `folder` keeps; nothing when it isn't there."""
        kept_in = self.folder / folder / file
        if not kept_in.exists():
            return {}
        kept: dict[str, Any] = json.loads(kept_in.read_text())
        return kept


@dataclass(frozen=True)
class Word:
    """Timed by a human transcriber, in seconds from the start of what it was said in."""

    text: str
    start_s: float
    end_s: float


@dataclass(frozen=True)
class Turn:
    """One turn, in seconds from the start of what it was said in, by `speaker`, in their language `language`, a
    language code such as "eng_Latn"."""

    speaker: str
    start_s: float
    end_s: float
    words: tuple[Word, ...]
    language: str

    @property
    def said(self) -> str:
        """Its words, as one line."""
        return " ".join(word.text for word in self.words)


_SETS = "test-sets/"
_DESCRIPTION = "set.json"
# How many samples a second each Phone's audio in a set holds.
PHONE_RATE = 48_000
# The name of each silent reader a table plays beside its Phones, before the language they speak; and how long after
# the table's end it would tap in.
_READER = "reader-"
_NEVER_TAPS_SECONDS = 3600.0
# The speech model's word timing is a little off the Reference's; guessed, not measured.
_NEAR_SECONDS = 0.5


@dataclass(frozen=True)
class KeptPhone:
    """A Phone of a Clip as composed. It taps in at `taps_at_own_clock` on its own clock, which reads
    `clock_offset` plus the first Phone's time, running `drift_ppm` millionths fast."""

    name: str
    file: str
    sha256: str
    taps_at_own_clock: float
    clock_offset: float
    drift_ppm: float
    missing: tuple[tuple[float, float], ...]
    round_trips: tuple[float, float]
    seed: int


class _Recording:
    """Read whole when first heard, and kept from then on."""

    def __init__(self, file: Path) -> None:
        self._file = file
        self._samples: np.ndarray | None = None

    def samples(self) -> np.ndarray:
        if self._samples is None:
            self._samples = np.asarray(soundfile.read(self._file, dtype="int16")[0])
        return self._samples

    def __call__(self, first: int, moments: np.ndarray) -> np.ndarray:
        return self.samples()[first : first + len(moments)]


@dataclass(frozen=True)
class Clip:
    """A Clip of the set: its Reference, its Phones, and a fingerprint of everything its Phones send but when, by which
    its Stored model outputs are kept, with the Source languages its set was said in."""

    name: str
    reference: tuple[Turn, ...]
    audio: str
    source_languages: tuple[str, ...]
    phones: tuple[KeptPhone, ...]
    _copy: Path
    _shelf: HomeShelf
    _fingerprint: str

    async def play(
        self,
        who_spoke_when: WhoSpokeWhen,
        voices: GroupVoices,
        translator: Callable[[SteppedClock], Translator],
        source: tuple[str, ...],
        reader: tuple[str, str] | None = None,
    ) -> PlayedTable:
        """The table its Phones make, with the Group's `voices`, Source languages `source`, and a silent `reader` Phone,
        a name and a Target language never a Source language, whose messages are kept; voices named by who said most."""
        # Its Phones' readers speak its own language; a silent reader joins for each other Source language, as the
        # Source languages are those the table's readers speak. Left out of what it played, as no Phone of the clip.
        own = self.source_languages[0]
        phones = {kept.name: _plays_as(kept, _Recording(self.recording_of(kept)), own) for kept in self.phones}
        seconds = self.seconds()
        readers = {f"{_READER}{code}": _silent_reader(code, seconds) for code in source if code != own}
        if reader is not None:
            readers[reader[0]] = _silent_reader(reader[1], seconds)
        played = await play_table(
            who_spoke_when,
            phones | readers,
            seconds,
            voices,
            translator,
            self._names_at_the_end,
            frozenset(source),
            bubble_dials=TODAYS_BUBBLE_DIALS,
        )
        kept = {*phones, *([reader[0]] if reader is not None else [])}
        return replace(
            played,
            closed={name: closed for name, closed in played.closed.items() if name in phones},
            shown={name: shown for name, shown in played.shown.items() if name in phones},
            received={name: received for name, received in played.received.items() if name in kept},
            as_heard=played.as_heard & frozenset(phones),
        )

    def heard_by_first_phone_alone(self) -> "Clip":
        """It heard by its first Phone alone, the clock every other keeps to, as the Stored model outputs of all its
        Phones replay for that Phone."""
        return replace(self, phones=self.phones[:1])

    def seconds(self) -> float:
        """How long it plays, fetching its audio first if this Mac has no copy."""
        for kept in self.phones:
            _fetch_file(kept.file, kept.sha256, self._fingerprint, self._shelf, self._copy)
        return float(soundfile.info(self._copy / self.phones[0].file).duration)

    def recording_of(self, phone: KeptPhone) -> Path:
        """Where this Mac keeps the Recording of `phone`, one of its Phones, once its audio is fetched."""
        return self._copy / phone.file

    def _names_at_the_end(self, played: PlayedTable) -> dict[int, str]:
        said: dict[int, Counter[str]] = {}
        for line in played.saved:
            said.setdefault(line.voice, Counter()).update(person for person in self._who_said(line) if person)
        shown = played.shown[self.phones[0].name][-1].names
        return {
            voice: person
            for voice, people in said.items()
            if people and shown.get(voice) != (person := people.most_common(1)[0][0])
        }

    def _who_said(self, line: SavedLine) -> list[str | None]:
        """By the Reference: who said the nearest word close by, the same word first; None for an extra word."""
        who = []
        for shown in line.words:
            middle = (shown.start + shown.end) / 2
            near = [
                (_spelt(word.text) != _spelt(shown.text), abs((word.start_s + word.end_s) / 2 - middle), turn.speaker)
                for turn in self.reference
                for word in turn.words
                if word.start_s - _NEAR_SECONDS <= shown.end and shown.start <= word.end_s + _NEAR_SECONDS
            ]
            who.append(min(near)[2] if near else None)
        return who


def kept_clips(fingerprint: str, shelf: HomeShelf, local_copies: Path) -> tuple[Clip, ...]:
    """Every Clip of the set `fingerprint` kept on `shelf`, in the set's order, copied to `local_copies` as each
    is played."""
    copy = local_copies / fingerprint
    _fetch_file(_DESCRIPTION, fingerprint, fingerprint, shelf, copy)
    described = json.loads((copy / _DESCRIPTION).read_bytes())
    source = tuple(described["spoken_languages"])
    return tuple(_clip(clip, source, copy, shelf, fingerprint) for clip in described["clips"])


def _clip(clip: dict[str, object], source: tuple[str, ...], copy: Path, shelf: HomeShelf, fingerprint: str) -> Clip:
    kept_phones = clip["phones"]
    reference = clip["reference"]
    layout = clip["layout"]
    assert isinstance(kept_phones, list) and isinstance(reference, list), "every set keeps both"
    assert isinstance(layout, dict), "every set keeps each Clip's layout"
    phones = tuple(
        KeptPhone(
            phone["name"],
            phone["file"],
            phone["sha256"],
            phone["taps_at_own_clock"],
            phone["clock_offset"],
            phone["drift_ppm"],
            tuple((start, end) for start, end in phone["missing"]),
            (phone["round_trips"][0], phone["round_trips"][1]),
            phone["seed"],
        )
        for phone in kept_phones
    )
    speaks = {person["speaker"]: person["language"] for person in layout["people"]}
    turns = tuple(
        Turn(
            turn["speaker"],
            turn["start_s"],
            turn["end_s"],
            tuple(Word(**word) for word in turn["words"]),
            speaks[turn["speaker"]],
        )
        for turn in reference
    )
    sent = [[phone.sha256, [list(span) for span in phone.missing]] for phone in phones]
    audio = hashlib.sha256(json.dumps(sent).encode()).hexdigest()
    return Clip(str(clip["name"]), turns, audio, source, phones, copy, shelf, fingerprint)


def _plays_as(phone: KeptPhone, recording: _Recording, reads_in: str) -> SimulatedPhone:
    return SimulatedPhone(
        recording,
        PHONE_RATE,
        taps_at_own_clock=phone.taps_at_own_clock,
        clock_offset=phone.clock_offset,
        drift_ppm=phone.drift_ppm,
        missing=phone.missing,
        round_trips=phone.round_trips,
        seed=phone.seed,
        reads_in=reads_in,
    )


def _silent_reader(code: str, seconds: float) -> SimulatedPhone:
    """A Phone whose reader speaks `code`, let in at the start, that never taps in before the table's end at `seconds`,
    so sends no audio."""
    return SimulatedPhone(
        lambda _first, moments: np.zeros(len(moments), dtype=np.int16),
        PHONE_RATE,
        taps_at_own_clock=seconds + _NEVER_TAPS_SECONDS,
        reads_in=code,
    )


def _fetch_file(name: str, sha256: str, fingerprint: str, shelf: HomeShelf, copy: Path) -> None:
    """A file counts only once whole, so runs fetching at once, or a crash, leave no half file."""
    file = copy / name
    if file.exists():
        return
    content = shelf.get(f"{_SETS}{fingerprint}/{name}").content
    if hashlib.sha256(content).hexdigest() != sha256:
        raise Stopped(f"{name} came back from the Home shelf changed, so nothing was played; run the Benchmark again.")
    file.parent.mkdir(parents=True, exist_ok=True)
    fetching = file.with_name(f"{file.name}.fetching-{os.getpid()}")
    fetching.write_bytes(content)
    fetching.rename(file)


def _spelt(word: str) -> str:
    return "".join(letter for letter in word.casefold() if letter.isalnum())
