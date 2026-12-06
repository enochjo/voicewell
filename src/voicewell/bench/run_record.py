"""What every part of the Bench shares about a run. It knows nothing else of the Bench, so every part may use it,
a remake's GPU too."""

from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True)
class Stopped:
    """`reason` says why and what to do, in plain English."""

    reason: str


class Clips(Enum):
    """Each value is as the results file names it."""

    QUICK_LOOK = "Quick look"
