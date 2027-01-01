from collections.abc import Sequence
from dataclasses import dataclass
from typing import Self

from voicewell.benchmark import Played
from voicewell.benchmark.who_is_who import people
from voicewell.session.listener import as_heard

__all__ = ["count"]

_COLUMNS = ("Room", "Letters said", "Misheard", "Missed", "Extra", "Wrong in all")


@dataclass(frozen=True)
class _Wrong:
    said: int
    misheard: int
    missed: int
    extra: int

    def __add__(self, other: Self) -> "_Wrong":
        return _Wrong(
            self.said + other.said,
            self.misheard + other.misheard,
            self.missed + other.missed,
            self.extra + other.extra,
        )


def count(rooms: Sequence[Played]) -> str:
    each = {played.room: _wrong_in(played) for played in rooms}
    return "\n".join(
        [
            f"| {' | '.join(_COLUMNS)} |",
            "|" + "---|" * len(_COLUMNS),
            *(_row(room, wrong) for room, wrong in {**each, "all": sum(each.values(), _Wrong(0, 0, 0, 0))}.items()),
        ]
    )


def _row(room: str, wrong: _Wrong) -> str:
    counts = (wrong.misheard, wrong.missed, wrong.extra, wrong.misheard + wrong.missed + wrong.extra)
    return f"| {' | '.join([room, str(wrong.said), *(f'{100 * each / wrong.said:.1f}%' for each in counts)])} |"


def _wrong_in(played: Played) -> _Wrong:
    credited = people(played.spoken, played.heard)
    wrong = _Wrong(0, 0, 0, 0)
    for person in dict.fromkeys(spoken.person for spoken in played.spoken):
        said = _letters([spoken.text for spoken in played.spoken if spoken.person == person])
        heard = _letters([each.text for each in played.heard if credited.get(each.voice) == person])
        wrong += _between(said, heard=heard)
    nobodys = _letters([each.text for each in played.heard if each.voice not in credited])
    return wrong + _Wrong(0, 0, 0, len(nobodys))


def _letters(words: Sequence[str]) -> str:
    return "".join(as_heard(each) for each in words).replace(" ", "")


def _between(said: str, *, heard: str) -> _Wrong:
    so_far = [_Wrong(0, 0, 0, extra) for extra in range(len(heard) + 1)]
    for letter in said:
        before, so_far = so_far, [so_far[0] + _Wrong(1, 0, 1, 0)]
        for place, other in enumerate(heard):
            so_far.append(
                min(
                    before[place] + _Wrong(1, int(letter != other), 0, 0),
                    before[place + 1] + _Wrong(1, 0, 1, 0),
                    so_far[place] + _Wrong(0, 0, 0, 1),
                    key=lambda wrong: wrong.misheard + wrong.missed + wrong.extra,
                )
            )
    return so_far[-1]
