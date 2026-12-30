import asyncio
import time
from datetime import UTC, datetime, timedelta


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)

    async def sleep(self, lasts: timedelta) -> None:
        await asyncio.sleep(lasts.total_seconds())

    def machine_seconds(self) -> float:
        return time.perf_counter()
