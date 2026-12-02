"""The run record: what every part of a Bench run shares about the run itself, a full run's or a Quick look's alike.
Which Test clips the run chose (`Clips`); why main was played, when it was for want of a usable Main's newest result
(`NoMainsResult`); how a run ends when it can't go on (`Stopped`); and how the Bench says a count in words
(`counted`). It knows nothing else of the Bench, so every part of it, a Bench rental too, may use it."""

from dataclasses import dataclass
from enum import Enum, auto


@dataclass(frozen=True)
class Stopped:
    """What the Bench was asked to do can't be done or carried on, and `reason` says why and what to do, in plain
    English. Every part of the Bench may end in it."""

    reason: str


def counted(number: int, thing: str) -> str:
    """`number` of `thing`, as the Bench's summaries say it, as "1 GPU" or "3 GPUs"."""
    return f"{number} {thing}{'s' if number > 1 else ''}"


class Clips(Enum):
    """Which Test clips of the set a Bench run plays (ADR 142)."""

    # A full Bench run: every Test clip.
    EVERY_CLIP = auto()
    # A Quick look: the first Test clip of each Scenario, a hint while trying ideas, which never rents.
    FIRST_OF_EACH_SCENARIO = auto()


class NoMainsResult(Enum):
    """Why a run on a branch had no usable Main's newest result to compare with, and so played main (ADR 142)."""

    # No earlier run on the Mac whose Reports this run reads played main's code.
    NONE_KEPT = auto()
    # Main's newest result was played on another Test clip set.
    ON_ANOTHER_SET = auto()
    # A results file newer than any kept main's result is in an older layout, which is never read.
    IN_AN_OLDER_LAYOUT = auto()
    # A results file newer than any kept main's result was made by code with other Measures, which is never read.
    MADE_WITH_OTHER_MEASURES = auto()
