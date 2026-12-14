"""The Translation route's dials. A plan sets each by its name; one it leaves out is at its default. The mistakes'
defaults are real hearing's, measured in docs/research/real-hearing-mistake-rates.md."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

# What the rest of the route reads; the plan check reads OFFERED.
__all__ = ["OFFERED", "dials_set"]


@dataclass(frozen=True)
class Dial:
    """A dial a plan may set to a number no less than `least` and no more than `most`, where it has them, and `whole`
    if it must be a whole number; `default` when it doesn't, None meaning unset."""

    name: str
    default: float | None
    most: float | None = None
    whole: bool = False
    least: float | None = 0

    def refusal(self, value: Any) -> str | None:
        """Why the plan can't set it to `value`, in one line, or None when it can."""
        if isinstance(value, bool) or not isinstance(value, int | float) or (self.whole and not isinstance(value, int)):
            return f"The plan's dial {self.name} can't be read: give it as a {'whole ' * self.whole}number."
        if self.least is not None and value < self.least:
            return f"The plan's dial {self.name} is {value}: give it as {self.least:g} or more."
        if self.most is not None and value > self.most:
            return f"The plan's dial {self.name} is {value}: give it from 0 to {self.most:g}."
        return None


_DIALS = (
    # corrections: the words shown first as another word and corrected once final, for each final word, as real hearing
    # takes back 0.05.
    Dial("corrections", 0.05, most=1),
    # delay_final: the seconds from a word's end as said to its being final, as real hearing typically takes 2.1 s;
    # never before it first shows.
    Dial("delay_final", 2.1),
    # delay_first_shown: the seconds from a word's end as said to its first showing, as real hearing typically takes
    # 1.6 s.
    Dial("delay_first_shown", 1.6),
    # dropped: the percentage of words said that never show, as real hearing drops a third. Words said over another
    # talker are dropped about 59 in 100, the rest less, so the whole comes to this; they drop in runs of a few words.
    Dial("dropped", 33, most=100),
    # ellipsis: the percentage of words said that show as a Drowned word, "…", as real hearing shows 2 in 100 at first.
    # Nothing is guessed on this route, so each stays "…".
    Dial("ellipsis", 2, most=100),
    # misheard: the percentage of words said that show as another word of the same stretch, as real hearing mishears
    # 9 in 100.
    Dial("misheard", 9, most=100),
    # random_seed: what every random choice of a reading starts from, picking and hearing's mistakes, so a rerun chooses
    # the same and before and after get the same mistakes; unset, they differ each time.
    Dial("random_seed", None, whole=True, least=None),
    # repeats: how many times the code before the change plays, each afresh, so the gap between them shows how much the
    # translator and the Judge wobble; a change no bigger than that gap is within noise.
    Dial("repeats", 2, whole=True, least=1),
    # wrong_speaker: the percentage of words said that show in another talker's voice, or a voice of no one else's when
    # none is there, as real hearing shows 8 in 100; they come in runs of a few words.
    Dial("wrong_speaker", 8, most=100),
)

# Every dial, by its name.
OFFERED = {dial.name: dial for dial in _DIALS}


def dials_set(asked: Mapping[str, Any]) -> dict[str, float | None]:
    """Every dial as the plan `asked` sets it, or at its default; the plan's check has refused any it can't set."""
    return {name: asked.get(name, dial.default) for name, dial in OFFERED.items()}
