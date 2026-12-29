import statistics
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from voicewell.benchmark import Grade, Read, Reading
from voicewell.shared.languages import LANGUAGES, Language

__all__ = ["report"]

_WORST = 10
_COLUMNS = (
    "Room",
    "Read in",
    "Said in",
    "Turns",
    "Stray captions",
    "What and by whom",
    "Every fact",
    "Gist",
    "Right person",
    "Seconds to caption",
)


@dataclass(frozen=True)
class _Group:
    room: str
    read_in: str
    said_in: str
    readings: Sequence[Reading]


def report(rooms: Sequence[Read]) -> str:
    rows = [
        f"| {' | '.join(_COLUMNS)} |",
        "|" + "---|" * len(_COLUMNS),
        *(_row(group) for group in _groups(rooms)),
    ]
    return "\n".join([*rows, "", *_worst(rooms)])


def _groups(rooms: Sequence[Read]) -> Iterable[_Group]:
    everything = [reading for room in rooms for reading in room.readings]
    for room, readings in [("all", everything), *((each.room, each.readings) for each in rooms)]:
        if translated := [each for each in readings if each.read_in != each.spoken.language]:
            yield _Group(room, read_in="all translated", said_in="", readings=translated)
        for read_in in sorted({_name(each.read_in) for each in readings}):
            in_one = [each for each in readings if _name(each.read_in) == read_in]
            for said_in in sorted({_name(each.spoken.language) for each in in_one}):
                some = [each for each in in_one if _name(each.spoken.language) == said_in]
                yield _Group(room, read_in=read_in, said_in=said_in, readings=some)


def _right(reading: Reading) -> bool:
    return reading.right_person and reading.grade == Grade.EVERY_FACT


def _waited(reading: Reading) -> float | None:
    shown_at = max((line.caption.shown_at for line in reading.lines), default=None)
    return None if shown_at is None else shown_at - reading.spoken.end


def _row(group: _Group) -> str:
    each, strays = group.readings, sum(len(reading.strays) for reading in group.readings)
    turns = len(each)
    cells = [
        group.room,
        group.read_in,
        group.said_in,
        str(turns),
        str(strays),
        _share(sum(_right(reading) for reading in each), of=turns + strays),
        _share(sum(reading.grade == Grade.EVERY_FACT for reading in each), of=turns),
        _share(sum(reading.grade >= Grade.GIST for reading in each), of=turns),
        _share(sum(reading.right_person for reading in each), of=turns),
        _wait([waited for reading in each if (waited := _waited(reading)) is not None]),
    ]
    return f"| {' | '.join(cells)} |"


def _name(language: Language) -> str:
    return LANGUAGES[language].english_name


def _share(right: int, *, of: int) -> str:
    return f"{100 * right / of:.0f}%"


def _wait(waits: Sequence[float]) -> str:
    return f"{statistics.median(waits):.1f} (most {max(waits):.1f})" if waits else "no caption"


def _worst(rooms: Sequence[Read]) -> Iterable[str]:
    wrong = [
        (room.room, reading) for room in rooms for reading in room.readings if not _right(reading) or reading.strays
    ]
    wrong.sort(key=lambda each: (each[1].grade + each[1].right_person, -len(each[1].strays)))
    yield f"The worst {min(_WORST, len(wrong))} of {len(wrong)} that went wrong:"
    for room, reading in wrong[:_WORST]:
        yield f"\n{room}, read in {_name(reading.read_in)}. {reading.why}"
        yield f"  said by {reading.spoken.person}: {reading.spoken.text}"
        for line in reading.lines:
            under = "nobody known" if line.credited_to is None else line.credited_to
            yield f"  saw under {under}: {line.caption.text}"
            yield f"  understood: {line.understood}"
        if not reading.lines:
            yield "  saw nothing of it"
        for stray in reading.strays:
            yield f"  saw beside it, though nobody said it: {stray.text}"
