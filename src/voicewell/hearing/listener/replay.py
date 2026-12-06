"""The Listener's Replay (ADR 150): Recorded hearings, made by a Listener that keeps what it heard, and answered from
on the Mac for the Bench, refused when the session asks other beats or places than were kept (ADR 141)."""

import base64
import gzip
import json
import sys
from array import array
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from typing import Any

from voicewell.hearing.listener import (
    RATE,
    DiarizerChances,
    Guess,
    Guesses,
    Heard,
    Listener,
    Separated,
    SpeakerTurn,
    Trip,
    Voiceprint,
    Window,
)
from voicewell.hearing.listener.listening import LISTENING_VERSION, SEPARATING_VERSION
from voicewell.hearing.timeline import CONVERTING_VERSION, WINDOW_SECONDS

# How far, in samples of the models' 16 kHz audio, a beat may fall from where a Recorded hearing kept it and still
# replay: rounding on another machine moves a place by 1 or 2, a real change to the Clock match by 8 to 130 (ADR 141;
# docs/research/clock-match-on-real-phones.md). Agents may move it within 16 by pull request with measurements.
PLACE_LIMIT_SAMPLES = 8

FORMAT = "recorded hearing 8"


@dataclass(frozen=True)
class HeardWith:
    """Everything besides a Phone's audio that changes what the Listener answers for it: each model's build, the Grid
    run's window in seconds, Times heard, the converter's version and Listening's. A Recorded hearing made with others
    is stale (ADR 141)."""

    builds: tuple[str, ...]
    window_seconds: float
    times_heard: int
    converter: int
    listening: int


def heard_with(builds: tuple[str, ...], times_heard: int, separating: bool) -> HeardWith:
    """Everything besides the Phones' audio that changes what a Listener whose models are at `builds`, as its
    `builds` gives them, answers in a session (ADR 141), heard `times_heard` times, separating two voices where two
    people talk at once when `separating` (spec #531)."""
    listening = SEPARATING_VERSION if separating else LISTENING_VERSION
    return HeardWith(builds, WINDOW_SECONDS, times_heard, CONVERTING_VERSION, listening)


@dataclass(frozen=True)
class KeptBeat:
    """What the Listener heard of the Phone named `phone` at the `beat`th beat of the Hearing grid, where that beat
    fell in its audio, as Window gives it, and the seconds its GPU worked `listening` to the window and `transcribing`
    it, kept apart so a replay's cost follows the Phones it transcribes (ADR 120)."""

    phone: str
    beat: int
    place: int
    heard: Heard
    listening: float
    transcribing: float


@dataclass(frozen=True)
class RecordedHearing:
    """One Test clip's Recorded hearing: what was heard at every beat of every Phone, what it was heard with, and a
    fingerprint of the clip's audio given by whoever made it."""

    heard_with: HeardWith
    audio: str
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
                        "listening": self.heard_with.listening,
                    },
                    "audio": self.audio,
                    "beats": [
                        [
                            beat.phone,
                            beat.beat,
                            beat.place,
                            _written_guesses(beat.heard.guesses),
                            [[t.speaker, t.start, t.end, _written(t.voiceprint)] for t in beat.heard.turns],
                            beat.listening,
                            beat.transcribing,
                            [_written_chances(chances) for chances in beat.heard.chances],
                            # Only a hearing made separating keeps separated voices, so today's is written as before.
                            *(
                                [
                                    [
                                        [s.speaker, s.start, s.end, _written_guesses(s.guesses)]
                                        for s in beat.heard.separated
                                    ]
                                ]
                                if beat.heard.separated
                                else []
                            ),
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
                heard_with["listening"],
            ),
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
                            SpeakerTurn(speaker, start, end, _read(voiceprint))
                            for speaker, start, end, voiceprint in turns
                        ),
                        tuple(_read_chances(*kept) for kept in chances),
                        tuple(
                            Separated(speaker, start, end, _read_guesses(guessed))
                            for separated in apart
                            for speaker, start, end, guessed in separated
                        ),
                    ),
                    listening,
                    transcribing,
                )
                for phone, beat, place, guesses, turns, listening, transcribing, chances, *apart in _letting_go(beats)
            ),
        )


def _written_guesses(guesses: Sequence[Guesses]) -> list[Any]:
    return [[g.start, g.end, [[guess.spelling, guess.score] for guess in g.likeliest]] for g in guesses]


def _read_guesses(written: list[Any]) -> tuple[Guesses, ...]:
    return tuple(
        Guesses(start, end, tuple(Guess(sys.intern(spelling), score) for spelling, score in likeliest))
        for start, end, likeliest in written
    )


# A voiceprint's numbers kept as single-precision floats, as the voiceprint model gives them, in text: about a
# quarter of the room written out as decimals takes.
def _written(voiceprint: Voiceprint) -> str:
    return base64.b64encode(array("f", voiceprint.values).tobytes()).decode()


def _read(written: str) -> Voiceprint:
    numbers = array("f")
    numbers.frombytes(base64.b64decode(written))
    return Voiceprint(tuple(numbers))


# The Diarizer's chances kept as single-precision floats, as it gives them, frame after frame, with how many frames.
def _written_chances(chances: DiarizerChances) -> list[Any]:
    numbers = array("f", [chance for frame in chances.frames for chance in frame])
    return [chances.start, chances.end, len(chances.frames), base64.b64encode(numbers.tobytes()).decode()]


def _read_chances(start: float, end: float, frames: int, written: str) -> DiarizerChances:
    numbers = array("f")
    numbers.frombytes(base64.b64decode(written))
    speakers = len(numbers) // frames if frames else 0
    return DiarizerChances(start, end, tuple(tuple(numbers[n * speakers : (n + 1) * speakers]) for n in range(frames)))


def _letting_go(rows: list[Any]) -> Iterator[Any]:
    """Each of `rows` in turn, each let go of by `rows` once the next is asked for."""
    for number, row in enumerate(rows):
        rows[number] = None
        yield row


class RecordingListener:
    """A Listener that hears through `listener` and keeps everything it heard, beat by beat, as `kept` gives it. Its
    speech model transcribes every window, whether asked to or not, so that any choice of which to transcribe replays
    from what it kept (ADR 120); it answers with guesses only for the windows asked.

    Each beat keeps its share of the GPU's work on its trip, listening and transcribing apart, each shared among the
    trip's windows by the audio each owed the Diarizer: a trip's windows are heard together, so no window's own time is
    known."""

    def __init__(self, listener: Listener) -> None:
        self._listener = listener
        self.builds = listener.builds
        self._kept: list[KeptBeat] = []

    async def hear(self, windows: Sequence[Window]) -> Trip:
        trip = await self._listener.hear([replace(window, transcribed=True) for window in windows])
        # Hearings are recorded only through the GPU listener or the Listener's fake, both of which spend on a GPU.
        assert trip.spent is not None, "a Recorded hearing made through a Listener that spends nothing"
        owed = sum(window.diarizer_owed for window in windows)
        listening, transcribing = trip.spent.gpu - trip.spent.transcribing, trip.spent.transcribing
        for window, what in zip(windows, trip.heard, strict=True):
            share = window.diarizer_owed / owed if owed else 1 / len(windows)
            self._kept.append(
                KeptBeat(window.phone, window.beat, window.place, what, listening * share, transcribing * share)
            )
        return Trip([_as_asked(window, what) for window, what in zip(windows, trip.heard, strict=True)], trip.spent)

    def kept(self) -> tuple[KeptBeat, ...]:
        """Every beat heard so far, in the order heard."""
        return tuple(self._kept)


def _as_asked(window: Window, heard: Heard) -> Heard:
    """`heard`, with the speech model's guesses, and the voices separated, only if `window` was asked to be
    transcribed."""
    return heard if window.transcribed else replace(heard, guesses=(), separated=())


@dataclass(frozen=True)
class Replayed:
    """A replay that answered every beat from its Recorded hearing: the largest gap, in samples, between where a beat
    fell and where it was kept, and whether that gap passed half PLACE_LIMIT_SAMPLES (ADR 141); and how much of a GPU
    like the one that made the hearing it kept busy (ADR 120): `listening` to each Phone, in seconds of the GPU's work
    for each second of a Phone's audio, and `transcribing` the Phones the session chose, in seconds of the GPU's work
    for each second of the session, however many Phones it had."""

    largest_place_gap: int
    near_the_limit: bool
    listening: float
    transcribing: float


@dataclass(frozen=True)
class Refused:
    """A replay whose Recorded hearing is stale, first seen in the Phone named `phone`; `why` says how in plain
    English, as words that follow the Phone's name."""

    phone: str
    why: str


class Replay:
    """A Listener that answers from `hearing` alone, whatever the audio holds, as its Listener heard it.

    Each window is answered with what was kept for its Phone, by name, at its beat, its guesses only if it is transcribed. Once the session asks a beat the hearing
    never kept, or one whose place lies more than PLACE_LIMIT_SAMPLES from where it was kept, the replay is refused
    and every window from then on is heard as nothing. Its builds are those the hearing was heard with.
    """

    def __init__(self, hearing: RecordedHearing) -> None:
        self.builds = hearing.heard_with.builds
        self._kept = {(beat.phone, beat.beat): beat for beat in hearing.beats}
        self._asked: set[tuple[str, int]] = set()
        self._largest_gap = 0
        self._refused: Refused | None = None
        # The GPU's seconds of work kept for the beats asked, listening to them all and transcribing those asked to
        # be, and the seconds of each Phone's audio they owed the Diarizer.
        self._listening = 0.0
        self._transcribing = 0.0
        self._owed: dict[str, int] = {}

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
        self._listening += kept.listening
        self._transcribing += kept.transcribing if window.transcribed else 0.0
        self._owed[window.phone] = self._owed.get(window.phone, 0) + window.diarizer_owed
        return _as_asked(window, kept.heard)

    def outcome(self) -> Replayed | Refused:
        """How the replay went, once the session is over: refused too when a beat kept was never asked."""
        if self._refused is not None:
            return self._refused
        if unasked := sorted(set(self._kept) - self._asked):
            phone, beat = unasked[0]
            return Refused(phone, f"was never asked beat {beat}, which the hearing kept")
        phone_seconds = sum(self._owed.values()) / RATE
        # Each Phone owes the Diarizer the whole session once, so the session lasted a Phone's seconds on average.
        session_seconds = phone_seconds / len(self._owed) if self._owed else 0.0
        return Replayed(
            self._largest_gap,
            self._largest_gap > PLACE_LIMIT_SAMPLES / 2,
            self._listening / phone_seconds if phone_seconds else 0.0,
            self._transcribing / session_seconds if session_seconds else 0.0,
        )
