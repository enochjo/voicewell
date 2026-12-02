"""The shared clock's one fake, for tests (ADR 150)."""

from datetime import UTC, datetime, timedelta


class SteppedClock:
    """A Clock whose time moves only when something sleeps on it, at once and by exactly that long.

    It starts at midnight UTC on 1 January 2026, so a wait of minutes costs a test nothing.
    """

    def __init__(self) -> None:
        self._now = datetime(2026, 1, 1, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now

    async def sleep(self, seconds: float) -> None:
        self._now += timedelta(seconds=seconds)
