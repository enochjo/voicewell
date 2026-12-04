"""The run record: what every part of a Bench run shares about the run itself, a full run's or a Quick look's alike.
Which Test clips the run chose (`Clips`); and how a run ends when it can't go on (`Stopped`). It knows nothing else of
the Bench, so every part of it, a remake's one GPU too, may use it."""

from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True)
class Stopped:
    """What the Bench was asked to do can't be done or carried on, and `reason` says why and what to do, in plain
    English. Every part of the Bench may end in it."""

    reason: str


class Clips(Enum):
    """Which Test clips of the set a Bench run plays (ADR 142), each as its results file names it."""

    # A full run: the first 10 Test clips of each Scenario, the Quick look's among them, to check a promising idea more
    # widely before proposing it (spec #433).
    FULL_RUN = "full run"
    # A Quick look, a Bench run's default: the first 3 Test clips of each Scenario, the same every time, a reading on an
    # idea in a few minutes, which never rents (spec #433).
    QUICK_LOOK = "Quick look"
