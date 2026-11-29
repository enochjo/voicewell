"""The Listener's Replay (ADR 39): Recorded hearings, made by a Listener that keeps what it heard, and answered from
on the Mac for the Bench, refused when the session asks other beats or places than were kept (ADRs 46, 68)."""

import gzip
import json
import sys
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any

from voicewell.hearing.listener import Guess, Guesses, Heard, Listener, SpeakerTurn, Trip, Window

# How far, in samples of the models' 16 kHz audio, a beat may fall from where a Recorded hearing kept it and still
# replay: rounding on another machine moves a place by 1 or 2, a real change to the Clock match by 8 to 130 (ADR 68;
# docs/research/clock-match-on-real-phones.md). Agents may move it within 16 by pull request with measurements.
PLACE_LIMIT_SAMPLES = 8

FORMAT = "recorded hearing 2"


@dataclass(frozen=True)
class HeardWith:
    """Everything besides a Phone's audio that changes what the models hear in it: each model's build, the Grid run's
    window in seconds, Times heard and the converter's version. A Recorded hearing made with others is stale (ADRs
    46, 68)."""

    builds: tuple[str, ...]
    window_seconds: float
    times_heard: int
    converter: int


@dataclass(frozen=True)
class KeptBeat:
    """What the Listener heard of Phone `phone`, numbered from 1 in the order Phones tapped to record, at the `beat`th
    beat of the Hearing grid, and where that beat fell in its audio, as Window gives it."""

    phone: int
    beat: int
    place: int
    heard: Heard


@dataclass(frozen=True)
class RecordedHearing:
    """One Test clip's Recorded hearing: what was heard at every beat of every Phone, what it was heard with, a
    fingerprint of the clip's audio given by whoever made it, and the kind of Card that heard it."""

    heard_with: HeardWith
    audio: str
    card: str
    beats: tuple[KeptBeat, ...]

    def written(self) -> bytes:
        """The hearing as it is kept, read back whole by `read`."""
        return gzip.compress(
            json.dumps(
                {
                    "format": FORMAT,
                    "heard_with": {
                        "builds": self.heard_with.builds,
                        "window_seconds": self.heard_with.window_seconds,
                        "times_heard": self.heard_with.times_heard,
                        "converter": self.heard_with.converter,
                    },
                    "audio": self.audio,
                    "card": self.card,
                    "beats": [
                        [
                            beat.phone,
                            beat.beat,
                            beat.place,
                            [
                                [g.start, g.end, [[guess.spelling, guess.score] for guess in g.likeliest]]
                                for g in beat.heard.guesses
                            ],
                            [[t.speaker, t.start, t.end] for t in beat.heard.turns],
                        ]
                        for beat in self.beats
                    ],
                },
                separators=(",", ":"),
            ).encode(),
            mtime=0,
        )

    @staticmethod
    def read(written: bytes) -> "RecordedHearing":
        """The hearing `written` gave."""
        kept: dict[str, Any] = json.loads(gzip.decompress(written))
        assert kept["format"] == FORMAT, f"a Recorded hearing kept as {kept['format']}"
        heard_with = kept["heard_with"]
        # A hearing holds over a million guesses with a few dozen spellings, each spelling kept once rather than once a
        # guess, and each beat let go of as it is read: replaying a Test clip on the Mac is held back by memory (#105).
        beats = kept.pop("beats")
        return RecordedHearing(
            HeardWith(
                tuple(heard_with["builds"]),
                heard_with["window_seconds"],
                heard_with["times_heard"],
                heard_with["converter"],
            ),
            kept["audio"],
            kept["card"],
            tuple(
                KeptBeat(
                    phone,
                    beat,
                    place,
                    Heard(
                        phone,
                        tuple(
                            Guesses(
                                start,
                                end,
                                tuple(Guess(sys.intern(spelling), score) for spelling, score in likeliest),
                            )
                            for start, end, likeliest in guesses
                        ),
                        tuple(SpeakerTurn(speaker, start, end) for speaker, start, end in turns),
                    ),
                )
                for phone, beat, place, guesses, turns in _letting_go(beats)
            ),
        )


def _letting_go(rows: list[Any]) -> Iterator[Any]:
    """Each of `rows` in turn, each let go of by `rows` once the next is asked for."""
    for number, row in enumerate(rows):
        rows[number] = None
        yield row


class RecordingListener:
    """A Listener that hears through `listener` and keeps everything it heard, beat by beat, as `kept` gives it."""

    def __init__(self, listener: Listener) -> None:
        self._listener = listener
        self.builds = listener.builds
        self._kept: list[KeptBeat] = []

    async def hear(self, windows: Sequence[Window]) -> Trip:
        trip = await self._listener.hear(windows)
        self._kept.extend(
            KeptBeat(window.phone, window.beat, window.place, what)
            for window, what in zip(windows, trip.heard, strict=True)
        )
        return trip

    def kept(self) -> tuple[KeptBeat, ...]:
        """Every beat heard so far, in the order heard."""
        return tuple(self._kept)


@dataclass(frozen=True)
class Replayed:
    """A replay that answered every beat from its Recorded hearing: the largest gap, in samples, between where a beat
    fell and where it was kept, and whether that gap passed half PLACE_LIMIT_SAMPLES (ADR 68)."""

    largest_place_gap: int
    near_the_limit: bool


@dataclass(frozen=True)
class Refused:
    """A replay whose Recorded hearing is stale, first seen in Phone `phone`, numbered from 1 in the order Phones
    tapped to record; `why` says how in plain English, as words that follow the Phone's name."""

    phone: int
    why: str


class Replay:
    """A Listener that answers from `hearing` alone, whatever the audio holds, as its Listener heard it.

    Each window is answered with what was kept for its Phone at its beat. Once the session asks a beat the hearing
    never kept, or one whose place lies more than PLACE_LIMIT_SAMPLES from where it was kept, the replay is refused
    and every window from then on is heard as nothing. Its builds are those the hearing was heard with.
    """

    def __init__(self, hearing: RecordedHearing) -> None:
        self.builds = hearing.heard_with.builds
        self._kept = {(beat.phone, beat.beat): beat for beat in hearing.beats}
        self._asked: set[tuple[int, int]] = set()
        self._largest_gap = 0
        self._refused: Refused | None = None

    async def hear(self, windows: Sequence[Window]) -> Trip:
        return Trip([self._answer(window) for window in windows], None)

    def _answer(self, window: Window) -> Heard:
        kept = self._kept.get((window.phone, window.beat))
        if self._refused is None:
            if kept is None:
                self._refused = Refused(window.phone, f"was asked beat {window.beat}, which the hearing never kept")
            else:
                gap = abs(window.place - kept.place)
                self._largest_gap = max(self._largest_gap, gap)
                if gap > PLACE_LIMIT_SAMPLES:
                    self._refused = Refused(
                        window.phone,
                        f"had beat {window.beat} fall {gap} samples from where the hearing kept it, past the limit "
                        f"of {PLACE_LIMIT_SAMPLES}",
                    )
        self._asked.add((window.phone, window.beat))
        if self._refused is not None or kept is None:
            return Heard(window.phone, (), ())
        return kept.heard

    def outcome(self) -> Replayed | Refused:
        """How the replay went, once the session is over: refused too when a beat kept was never asked."""
        if self._refused is not None:
            return self._refused
        if unasked := sorted(set(self._kept) - self._asked):
            phone, beat = unasked[0]
            return Refused(phone, f"was never asked beat {beat}, which the hearing kept")
        return Replayed(self._largest_gap, self._largest_gap > PLACE_LIMIT_SAMPLES / 2)
