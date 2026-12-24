"""The Cloudflare port's one fake."""

from collections.abc import Callable

from voicewell.shared.clock import Clock


class FakeCloudflare:
    """A Cloudflare on `clock`. The functions kept public say how it behaves from then on, at random if they do."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        # The token of every tunnel there is, by its name.
        self.tunnels: dict[str, str] = {}
        # Where the tunnel of a name is reached.
        self.leads_from: Callable[[str], str] = lambda name: f"https://{name}.voicewell.test"
        # Whether a program serves behind the tunnel of a name, asked each time it is tried.
        self.serves: Callable[[str], bool] = lambda _name: True
        # Whether making, listing or removing fails, asked for each. A tunnel is made all the same, but none is removed.
        self.fails: Callable[[], bool] = lambda: False
        # How many seconds any ask takes, asked for each.
        self.takes: Callable[[], float] = lambda: 0

    def address(self, name: str) -> str:
        return self.leads_from(name)

    async def make_tunnel(self, name: str) -> str:
        assert name not in self.tunnels, "Cloudflare makes no second tunnel of a name"
        self.tunnels[name] = f"token of {name}"
        await self._asked()
        return self.tunnels[name]

    async def reaches(self, name: str) -> bool:
        await self._wait()
        return name in self.tunnels and self.serves(name)

    async def tunnel_names(self) -> list[str]:
        await self._asked()
        return list(self.tunnels)

    async def remove_tunnel(self, name: str) -> None:
        await self._wait()
        if not self.fails():
            self.tunnels.pop(name, None)

    async def _asked(self) -> None:
        await self._wait()
        if self.fails():
            raise ConnectionError("the fake Cloudflare's answer was lost")

    async def _wait(self) -> None:
        if seconds := self.takes():
            await self._clock.sleep(seconds)
