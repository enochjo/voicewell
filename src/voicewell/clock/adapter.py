"""The shared clock's adapter: the clock of the machine the program runs on."""

import asyncio
from datetime import UTC, datetime


class SystemClock:
    """Keeps the Clock's promises with the machine's own clock."""

    def now(self) -> datetime:
        return datetime.now(UTC)

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)
