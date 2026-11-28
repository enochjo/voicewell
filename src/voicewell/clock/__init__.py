"""The one shared clock: every reading of the time, and every wait, goes through it (ADR 39)."""

from datetime import datetime
from typing import Protocol

from voicewell.clock.fake import SteppedClock

__all__ = ["Clock", "SteppedClock"]


class Clock(Protocol):
    """The time as the program sees it. A program is handed one clock by its startup and reads the time nowhere else."""

    def now(self) -> datetime:
        """The current moment, in UTC."""
        ...

    async def sleep(self, seconds: float) -> None:
        """Returns once `seconds` have passed on this clock."""
        ...
