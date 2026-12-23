"""The Viewer file: what a run keeps of each Clip it played, beside its results, for the Viewer to show. Its shape is
defined here once, in one layout."""

import contextlib
import dataclasses
import json
import types
import typing
from dataclasses import dataclass
from typing import Any, Literal, TypeAliasType

from voicewell.benchmark.clips import Turn
from voicewell.played_table import Received, TraceEntry

# The layout written into every Viewer file, so a file in any other is refused rather than read wrongly.
LAYOUT = 19


@dataclass(frozen=True)
class ViewerPhone:
    """A Phone of a Clip: where the session's moments fall in its Recording, which starts at its tap, on its own clock;
    its name; its Recording's file on the Mac; and every message it received, as sent, with when it arrived, in seconds
    on the session's clock."""

    recording_at_session_start: float
    recording_seconds_per_session_second: float
    name: str
    recording_file: str
    received: tuple[Received, ...]

    def recording_at(self, session: float) -> float:
        """The second of its Recording at the session's moment `session`, in seconds; negative before its tap."""
        return self.recording_at_session_start + self.recording_seconds_per_session_second * session


@dataclass(frozen=True)
class ShownFigure:
    """One figure of a Metric as the Viewer shows it: its name, such as median; and its value with its unit, or none."""

    name: str
    value: str


@dataclass(frozen=True)
class ScoredMetric:
    """One Metric of a row: what it means, said plainly; and its figures."""

    name: str
    meaning: str
    figures: tuple[ShownFigure, ...]


@dataclass(frozen=True)
class ScoredRow:
    """One row of a Clip's scores: its name, its Reference turns, the
    words said in them and how many came out wrong; and every Metric. Every row holds the same Metrics in one order."""

    row: str
    turns: int
    words_said: int
    wrong_words: int
    metrics: tuple[ScoredMetric, ...]


@dataclass(frozen=True)
class WrongWord:
    """A word said that a Clip's reader was shown wrong, as scoring found it: a deletion, a substitution by another, or
    shown right under another Speaker's Voice, a speaker confusion; its Reference turn, counted from 0; the word as
    said, cleaned up as scored, and when, on the first Phone's clock; and what was shown in its place and under which
    voice, nothing and None for a deletion."""

    kind: Literal["deletion", "substitution", "speaker confusion"]
    turn: int
    said: str
    start_s: float
    end_s: float
    shown: str
    voice: str | None


@dataclass(frozen=True)
class ShownLine:
    """A Saved line a Clip's Phones were sent: its voice as saved, such as "voice 2"; its words; when they were
    heard, its first word's start to its last word's end, on the first Phone's clock; and its Latency, the median wait
    from saying one of its words shown right to that word first showing, or None for none shown right."""

    voice: str
    words: str
    start_s: float
    end_s: float
    latency_s: float | None


@dataclass(frozen=True)
class SpeakerVoices:
    """An Reference speaker of a Clip, as scoring matched them with words free to be any voice's: each
    Voice most of whose words shown right they said, the one showing most of theirs first; and how many of their words
    were shown right, under any voice. Two or more voices are one person split; no voice and no word, never shown."""

    speaker: str
    voices: tuple[str, ...]
    words_shown: int


@dataclass(frozen=True)
class ViewerClause:
    """A Clause the reader was shown in its Target language: the Final words it translates; its translation as it
    first showed and as it showed last; when its words were said, from the first's start to the last's end, on the
    first Phone's clock; when its translation first reached the reader, on the session's clock; its Latency, in
    seconds; and the Quality estimate of each form, first and final, None where not estimated."""

    said: str
    first: str
    final: str
    from_s: float
    to_s: float
    shown_at: float
    latency_s: float
    first_estimate: float | None
    final_estimate: float | None


@dataclass(frozen=True)
class ViewerClip:
    """A Clip as the Viewer shows it: its Condition, name and Phones, the first first; its Reference, on the first Phone's
    clock; its scores, row by row; every word shown wrong, line shown and Speaker's Voices, in order; its Trace and every
    message the reader Phone, reading in the Target language, received, on the session's clock; and each Clause the
    reader was shown, first shown first."""

    condition: str
    name: str
    phones: tuple[ViewerPhone, ...]
    reference: tuple[Turn, ...]
    scores: tuple[ScoredRow, ...]
    wrong_words: tuple[WrongWord, ...]
    lines: tuple[ShownLine, ...]
    who_is_who: tuple[SpeakerVoices, ...]
    trace: tuple[TraceEntry, ...]
    reader: tuple[Received, ...]
    clauses: tuple[ViewerClause, ...]


@dataclass(frozen=True)
class ViewerFile:
    """A run's Viewer file: when the run started, as an ISO time, and each Clip it played, in order."""

    started: str
    clips: tuple[ViewerClip, ...]


def written(kept: Any) -> str:
    """`kept`, a Viewer file or what holds some, as text in today's layout, which `read_as` reads back; every message as it
    was sent."""
    return json.dumps({"layout": LAYOUT, **dataclasses.asdict(kept)})


def read_as[T](kept_as: type[T], text: str) -> T:
    """The `kept_as` that `written` wrote as `text`; fails with ValueError for any text it didn't, such as a file in
    another layout."""
    try:
        read = json.loads(text)
        if read["layout"] != LAYOUT:
            raise ValueError(f"a Viewer file in layout {read['layout']}, not {LAYOUT}")
        kept: T = _read(kept_as, read)
    except (KeyError, TypeError) as wrong:
        raise ValueError(f"not a Viewer file in layout {LAYOUT}: {wrong!r}") from wrong
    return kept


def of_the_phone_link(hint: TypeAliasType) -> bool:
    """Whether `hint` is a Phone's messages, which are the Phone link's, read and typed by its own definitions."""
    return str(hint.__module__).startswith("voicewell.shared.phone_link")


def _read(hint: Any, kept: Any) -> Any:
    """`kept`, JSON as read, as the `hint` it was written as, failing on anything else."""
    if isinstance(hint, TypeAliasType):
        if of_the_phone_link(hint):
            return Received.read_message(kept)
        return _read(hint.__value__, kept)
    if isinstance(hint, type) and dataclasses.is_dataclass(hint):
        hints = typing.get_type_hints(hint)
        return hint(**{field.name: _read(hints[field.name], kept[field.name]) for field in dataclasses.fields(hint)})
    origin, args = typing.get_origin(hint), typing.get_args(hint)
    if origin is tuple:
        return tuple(_read(args[0], each) for each in kept)
    if origin in (typing.Union, types.UnionType):
        if kept is None and types.NoneType in args:
            return None
        *others, last = (arg for arg in args if arg is not types.NoneType)
        for other in others:
            with contextlib.suppress(ValueError):
                return _read(other, kept)
        return _read(last, kept)
    if origin is Literal and kept in args:
        return kept
    if hint is float and isinstance(kept, int | float):
        return float(kept)
    if hint in (int, str, bool) and type(kept) is hint:
        return kept
    raise ValueError(f"{kept!r} is no {hint}")
