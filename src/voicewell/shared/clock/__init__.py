from datetime import datetime
from typing import Protocol

__all__ = ["Clock", "MachineClock"]


class Clock(Protocol):
    def now(self) -> datetime: ...

    async def sleep(self, seconds: float) -> None: ...


class MachineClock(Protocol):
    def machine_seconds(self) -> float: ...
