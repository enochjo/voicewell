"""The "stopped" outcome every part of the Bench may end in, shared so no part depends on another only to stop. It
imports nothing, as Replaying loads it and a side's label must hold no other Bench code (ADR 72)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Stopped:
    """What the Bench was asked to do can't be done or carried on, and `reason` says why and what to do, in plain
    English."""

    reason: str
