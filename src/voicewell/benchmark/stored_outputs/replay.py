import base64
import gzip
import json
import sys
from array import array
from collections.abc import Iterable, Iterator, MutableSequence, Sequence
from dataclasses import dataclass

from voicewell.session.hearing import HeardWith
from voicewell.session.hearing.listener import (
    DiarizerChances,
    Guess,
    Guesses,
    Heard,
    Listener,
    SpeakerTurn,
    Trip,
    Voiceprint,
    Window,
)

_PLACE_LIMIT_SAMPLES = 8

FORMAT = "stored model outputs 8"


@dataclass(frozen=True)
class KeptBeat:
    phone: str
    beat: int
    place: int
    heard: Heard
    listening: float
    transcribing: float


@dataclass(frozen=True)
class StoredModelOutputs:
    heard_with: HeardWith
    audio: str
    beats: tuple[KeptBeat, ...]

    def written(self) -> bytes:
        return gzip.compress(
            json.dumps(
                {
                    "format": FORMAT,
                    "heard_with": self.heard_with.kept(),
                    "audio": self.audio,
                    "beats": [
                        [
                            beat.phone,
                            beat.beat,
                            beat.place,
                            _written_guesses(beat.heard.guesses),
                            [
                                [t.speaker, t.start, t.end, _written_numbers(t.voiceprint.values)]
                                for t in beat.heard.turns
                            ],
                            beat.listening,
                            beat.transcribing,
                            [_written_chances(chances) for chances in beat.heard.chances],
                        ]
                        for beat in self.beats
                    ],
                },
                separators=(",", ":"),
            ).encode(),
            mtime=0,
        )

    @staticmethod
    def read(written: bytes) -> "StoredModelOutputs":
        kept = json.loads(gzip.decompress(written))
        assert kept["format"] == FORMAT, f"Stored model outputs kept as {kept['format']}"
        builds = tuple(kept["heard_with"].pop("builds"))
        beats = kept.pop("beats")
        return StoredModelOutputs(
            HeardWith(builds, kept["heard_with"]),
            kept["audio"],
            tuple(
                KeptBeat(
                    phone,
                    beat,
                    place,
                    Heard(
                        phone,
                        _read_guesses(guesses),
                        tuple(
                            SpeakerTurn(speaker, start, end, Voiceprint(tuple(_read_numbers(voiceprint))))
                            for speaker, start, end, voiceprint in turns
                        ),
                        tuple(_read_chances(kept) for kept in chances),
                    ),
                    listening,
                    transcribing,
                )
                for phone, beat, place, guesses, turns, listening, transcribing, chances in _letting_go(beats)
            ),
        )


type _WrittenGuesses = tuple[float, float, list[tuple[str, float]]]
type _WrittenChances = tuple[float, float, int, str]


def _written_guesses(guesses: Sequence[Guesses]) -> list[_WrittenGuesses]:
    return [(g.start, g.end, [(guess.spelling, guess.score) for guess in g.likeliest]) for g in guesses]


def _read_guesses(written: Sequence[_WrittenGuesses]) -> tuple[Guesses, ...]:
    return tuple(
        Guesses(start, end, tuple(Guess(sys.intern(spelling), score) for spelling, score in likeliest))
        for start, end, likeliest in written
    )


def _written_numbers(numbers: Iterable[float]) -> str:
    return base64.b64encode(array("f", numbers).tobytes()).decode()


def _read_numbers(written: str) -> "array[float]":
    return array("f", base64.b64decode(written))


def _written_chances(chances: DiarizerChances) -> _WrittenChances:
    numbers = _written_numbers(chance for frame in chances.frames for chance in frame)
    return chances.start, chances.end, len(chances.frames), numbers


def _read_chances(kept: _WrittenChances) -> DiarizerChances:
    start, end, frames, written = kept
    numbers = _read_numbers(written)
    speakers = len(numbers) // frames
    return DiarizerChances(start, end, tuple(tuple(numbers[n * speakers : (n + 1) * speakers]) for n in range(frames)))


def _letting_go[Row](rows: MutableSequence[Row]) -> Iterator[Row]:
    rows.reverse()
    while rows:
        yield rows.pop()


class StoredModelOutputsMaker:
    def __init__(self, listener: Listener) -> None:
        self._listener = listener
        self.builds = listener.builds
        self._kept: list[KeptBeat] = []

    async def hear(self, windows: Sequence[Window]) -> Trip:
        trip = await self._listener.hear(windows)
        assert trip.spent is not None, "Stored model outputs made through a Listener that spends nothing"
        owed = sum(window.diarizer_owed for window in windows)
        listening, transcribing = trip.spent.gpu - trip.spent.transcribing, trip.spent.transcribing
        for window, what in zip(windows, trip.heard, strict=True):
            share = window.diarizer_owed / owed
            self._kept.append(
                KeptBeat(window.phone, window.beat, window.place, what, listening * share, transcribing * share)
            )
        return trip

    def heard_to_the_end(self, phone: str) -> None:
        self._listener.heard_to_the_end(phone)

    def kept(self) -> tuple[KeptBeat, ...]:
        return tuple(self._kept)


class Replay:
    def __init__(self, hearing: StoredModelOutputs) -> None:
        self.builds = hearing.heard_with.builds
        self._kept = {(beat.phone, beat.beat): beat for beat in hearing.beats}
        self._after = {beat.phone: beat.beat + 1 for beat in sorted(hearing.beats, key=lambda beat: beat.beat)}
        self._asked: set[tuple[str, int]] = set()
        self._refused = False

    async def hear(self, windows: Sequence[Window]) -> Trip:
        return Trip(tuple(self._answer(window) for window in windows), None)

    def heard_to_the_end(self, phone: str) -> None:
        pass

    def _answer(self, window: Window) -> Heard:
        if window.beat == self._after.get(window.phone) and not self._refused:
            return Heard(window.phone, (), (), ())
        kept = self._kept.get((window.phone, window.beat))
        self._asked.add((window.phone, window.beat))
        self._refused = self._refused or kept is None or abs(window.place - kept.place) > _PLACE_LIMIT_SAMPLES
        if self._refused or kept is None:
            return Heard(window.phone, (), (), ())
        return kept.heard

    def replayed(self) -> bool:
        return not self._refused and self._asked == set(self._kept)
