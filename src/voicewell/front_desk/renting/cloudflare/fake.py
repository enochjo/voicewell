"""The Cloudflare port's one fake, for tests."""

import itertools

from voicewell.front_desk.renting.cloudflare import Tunnel


class FakeCloudflare:
    """A Cloudflare for tests. It names its tunnels session-1, session-2 and so on, in the order made, each reached at
    https://<name>.voicewell.test."""

    def __init__(self) -> None:
        self._numbers = itertools.count(1)
        # Every tunnel still on Cloudflare, by its name.
        self.tunnels: dict[str, Tunnel] = {}

    async def make_tunnel(self) -> Tunnel:
        number = next(self._numbers)
        tunnel = Tunnel(f"session-{number}", f"https://session-{number}.voicewell.test", f"tunnel-token-{number}")
        self.tunnels[tunnel.name] = tunnel
        return tunnel

    async def tunnel_names(self) -> list[str]:
        return list(self.tunnels)

    async def remove_tunnel(self, name: str) -> None:
        self.tunnels.pop(name, None)

    def token_reached_at(self, address: str) -> str | None:
        """The token of the tunnel still on Cloudflare that `address` leads into, if any."""
        return next((tunnel.token for tunnel in self.tunnels.values() if tunnel.address == address), None)
