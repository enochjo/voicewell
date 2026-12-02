"""GPU startup, as far as a session needs it: Renting's port to getting a session's GPU, just rented, running its
Session app (ADR 79), with its fake beside it (ADR 39). Production has no adapter until GPU startup is built. The Mac's
adapter sits in the Mac's startup, since it builds the session's program, which Renting may not load (ADR 21)."""

from typing import Protocol


class GpuStartup(Protocol):
    """GPU startup, as far as a session needs it: a session's GPU, just rented, gets its Session app running."""

    async def start(self, gpu: str) -> None:
        """Gets the Session app running on the GPU named `gpu`, just rented for a session, holding that GPU's Shared
        secret. Returns at once; the session is ready when it answers a Front desk ask."""
        ...
