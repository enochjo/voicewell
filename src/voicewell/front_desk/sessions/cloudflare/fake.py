from collections.abc import Callable
from datetime import timedelta

import httpx2

from voicewell.shared.clock import Clock
from voicewell.shared.keys import Key


class FakeCloudflare:
    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self.tunnels: dict[str, Key] = {}
        self.leads_from: Callable[[str], str] = lambda name: f"https://{name}.voicewell.test"
        self._serves: Callable[[str], bool] = lambda _name: True
        self._fails: Callable[[], bool] = lambda: False
        self._seconds: Callable[[], float] = lambda: 0

    def leads_to(self, address: str) -> None:
        self.leads_from = lambda _name: address

    def serves(self, is_served: Callable[[str], bool]) -> None:
        self._serves = is_served

    def fails(self, fails: Callable[[], bool]) -> None:
        self._fails = fails

    def takes(self, seconds: Callable[[], float]) -> None:
        self._seconds = seconds

    def address(self, name: str) -> str:
        return self.leads_from(name)

    async def make_tunnel(self, name: str) -> Key:
        assert name not in self.tunnels, "Cloudflare makes no second tunnel of a name"
        self.tunnels[name] = Key(f"token of {name}")
        await self._asked()
        return self.tunnels[name]

    async def reaches(self, name: str) -> bool:
        await self._wait()
        return name in self.tunnels and self._serves(name)

    async def tunnel_names(self) -> list[str]:
        await self._asked()
        return list(self.tunnels)

    async def remove_tunnel(self, name: str) -> None:
        await self._asked()
        self.tunnels.pop(name, None)

    async def _asked(self) -> None:
        await self._wait()
        if self._fails():
            raise httpx2.ReadTimeout("the fake Cloudflare's answer was lost")

    async def _wait(self) -> None:
        if seconds := self._seconds():
            await self._clock.sleep(timedelta(seconds=seconds))
