from datetime import datetime, timedelta
from typing import Protocol

__all__ = ["Clock", "MachineClock"]


class Clock(Protocol):
    def now(self) -> datetime: ...

    async def sleep(self, lasts: timedelta) -> None: ...


class MachineClock(Protocol):
    def machine_seconds(self) -> float: ...
