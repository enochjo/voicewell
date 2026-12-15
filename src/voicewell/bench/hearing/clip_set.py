"""The Test clip set, read as it is kept: each Test clip's Answer key, and its Phones played as composed."""

import hashlib
import json
import os
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import soundfile

from voicewell.bench.language_material import HEARD_BEFORE_NAMED
from voicewell.bench.stopped import Stopped
from voicewell.bench.timed_turns import Turn, Word
from voicewell.bubbles.translator import (
    Guess,
    GuessToTranslate,
    ToGuess,
    ToTranslate,
    TranslatedGuess,
    Translation,
    Translator,
)
from voicewell.clock.stepped import SteppedClock
from voicewell.group_voices import GroupVoices
from voicewell.hearing import Listener
from voicewell.home_shelf import HomeShelf
from voicewell.played_table import (
    TODAYS_BUBBLE_DIALS,
    PlayedTable,
    SavedLine,
    SimulatedPhone,
    play_table,
)

_SETS = "test-clip-sets/"
_DESCRIPTION = "set.json"
_PHONE_RATE = 48_000
# The name of each silent reader a table plays beside its Phones, before the language they speak; and how long after
# the table's end it would tap in.
_READER = "reader-"
_NEVER_TAPS_SECONDS = 3600.0
# The speech model's word timing is a little off the Answer key's; guessed, not measured.
_NEAR_SECONDS = 0.5


@dataclass(frozen=True)
class KeptPhone:
    """A Phone of a Test clip as composed. It taps in at `taps_at_own_clock` on its own clock, which reads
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


@dataclass(frozen=True)
class Room:
    """What a Test clip's room was drawn as: how many people sat at the table, how long the room echoes, and how many
    other tables talked nearby."""

    people: int
    reverberation_seconds: float
    other_tables: int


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
class TestClip:
    """A Test clip of the set: the situation it was made in, its Answer key, its Phones, how far each person sits from
    their nearest Phone, its room, and a fingerprint of everything its Phones send but when, by which its Recorded
    hearings are kept, with the spoken languages its set was said in."""

    name: str
    situation: str
    answer_key: tuple[Turn, ...]
    audio: str
    spoken_languages: tuple[str, ...]
    phones: tuple[KeptPhone, ...]
    nearest_phone_metres: tuple[tuple[str, float], ...]
    room: Room
    _copy: Path
    _shelf: HomeShelf
    _fingerprint: str

    async def play(
        self,
        listener: Listener,
        voices: GroupVoices,
        translator: Callable[[SteppedClock], Translator],
        spoken: tuple[str, ...],
    ) -> PlayedTable:
        """The table its Phones make as composed, fetching its audio if this Mac has none, with the Group's Remembered
        voices and the Spoken languages `spoken`; each voice is named at its end after who said most of it."""
        # Its Phones' readers speak its own language; a silent reader joins for each other Spoken language, as the
        # Spoken languages are those the table's readers speak. Left out of what it played, as no Phone of the clip.
        own = self.spoken_languages[0]
        phones = {kept.name: _plays_as(kept, _Recording(self.recording_of(kept)), own) for kept in self.phones}
        seconds = self.seconds()
        readers = {f"{_READER}{code}": _silent_reader(code, seconds) for code in spoken if code != own}
        played = await play_table(
            listener,
            phones | readers,
            seconds,
            voices,
            lambda clock: _Untranslated(translator(clock)),
            self._names_at_the_end,
            frozenset(spoken),
            bubble_dials=TODAYS_BUBBLE_DIALS,
        )
        return replace(
            played,
            closed={name: closed for name, closed in played.closed.items() if name in phones},
            shown={name: shown for name, shown in played.shown.items() if name in phones},
            received={name: received for name, received in played.received.items() if name in phones},
            as_heard=played.as_heard & frozenset(phones),
        )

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
        """By the Answer key: who said the nearest word close by, the same word first; None for an extra word."""
        who = []
        for shown in line.words:
            middle = (shown.start + shown.end) / 2
            near = [
                (_spelt(word.text) != _spelt(shown.text), abs((word.start_s + word.end_s) / 2 - middle), turn.speaker)
                for turn in self.answer_key
                for word in turn.words
                if word.start_s - _NEAR_SECONDS <= shown.end and shown.start <= word.end_s + _NEAR_SECONDS
            ]
            who.append(min(near)[2] if near else None)
        return who


class _Untranslated:
    """`translator` guessing each "…", but translating nothing, as Hearing reads what was heard, never a translation,
    while a table of several Spoken languages asks for them."""

    def __init__(self, translator: Translator) -> None:
        self._translator = translator

    async def translate(self, asked: ToTranslate) -> Translation | None:
        return None

    async def guess(self, asked: ToGuess) -> Guess | None:
        return await self._translator.guess(asked)

    async def translate_guess(self, asked: GuessToTranslate) -> TranslatedGuess | None:
        return None


def kept_test_clips(fingerprint: str, shelf: HomeShelf, local_copies: Path) -> tuple[TestClip, ...]:
    """Every Test clip of the set `fingerprint` kept on `shelf`, in the set's order, copied to `local_copies` as each
    is played."""
    copy = local_copies / fingerprint
    _fetch_file(_DESCRIPTION, fingerprint, fingerprint, shelf, copy)
    described = json.loads((copy / _DESCRIPTION).read_bytes())
    spoken = tuple(described.get("spoken_languages", HEARD_BEFORE_NAMED))
    return tuple(_test_clip(clip, spoken, copy, shelf, fingerprint) for clip in described["test_clips"])


def _test_clip(
    clip: dict[str, object], spoken: tuple[str, ...], copy: Path, shelf: HomeShelf, fingerprint: str
) -> TestClip:
    kept_phones = clip["phones"]
    answer_key = clip["answer_key"]
    layout = clip["layout"]
    assert isinstance(kept_phones, list) and isinstance(answer_key, list), "a Test clip set 3 has both"
    assert isinstance(layout, dict), "a Test clip set 3 keeps each clip's layout"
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
    people = layout["people"]
    speaks = {person["person"]: _language_of(person, spoken) for person in people}
    turns = tuple(
        Turn(
            turn["speaker"],
            turn["start_s"],
            turn["end_s"],
            tuple(Word(**word) for word in turn["words"]),
            speaks.get(turn["speaker"]) or _language_of({}, spoken),
        )
        for turn in answer_key
    )
    sent = [[phone.sha256, [list(span) for span in phone.missing]] for phone in phones]
    audio = hashlib.sha256(json.dumps(sent).encode()).hexdigest()
    nearest = tuple((person["person"], float(person["nearest_phone_metres"])) for person in people)
    room = Room(len(people), float(layout["reverberation_seconds"]), len(layout["other_tables"]))
    return TestClip(
        str(clip["name"]), str(clip["scenario"]), turns, audio, spoken, phones, nearest, room, copy, shelf, fingerprint
    )


def _language_of(person: dict[str, object], spoken: tuple[str, ...]) -> str:
    """The language a person at a Test clip's table speaks: their own, as the set keeps it, else the one its set was
    said in, as every speaker of a set made before speakers' languages were kept speaks."""
    language = person.get("language")
    if isinstance(language, str):
        return language
    assert len(spoken) == 1, "a Test clip set said in several languages keeps each speaker's"
    return spoken[0]


def _plays_as(phone: KeptPhone, recording: _Recording, reads_in: str) -> SimulatedPhone:
    return SimulatedPhone(
        recording,
        _PHONE_RATE,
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
        _PHONE_RATE,
        taps_at_own_clock=seconds + _NEVER_TAPS_SECONDS,
        reads_in=code,
    )


def _fetch_file(name: str, sha256: str, fingerprint: str, shelf: HomeShelf, copy: Path) -> None:
    """A file counts only once whole, so readings fetching at once, or a crash, leave no half file."""
    file = copy / name
    if file.exists():
        return
    content = shelf.get(f"{_SETS}{fingerprint}/{name}").content
    if hashlib.sha256(content).hexdigest() != sha256:
        raise Stopped(f"{name} came back from the Home shelf changed, so nothing was played; run the Bench again.")
    file.parent.mkdir(parents=True, exist_ok=True)
    fetching = file.with_name(f"{file.name}.fetching-{os.getpid()}")
    fetching.write_bytes(content)
    fetching.rename(file)


def _spelt(word: str) -> str:
    return "".join(letter for letter in word.casefold() if letter.isalnum())
