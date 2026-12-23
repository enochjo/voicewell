"""Cloudflare: Renting's port to the tunnels that give each session its own Session address, with its adapter and fake
beside it."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Tunnel:
    """A session's tunnel, named `name`, through which Phones and the Front desk reach the session's GPU at `address`,
    such as https://session-1a2b.voicewell.stream, once the GPU dials out with `token`."""

    name: str
    address: str
    token: str


class Cloudflare(Protocol):
    """Renting's port to Cloudflare: makes and removes sessions' tunnels, each with an address of its own."""

    async def make_tunnel(self) -> Tunnel:
        """A new tunnel, with a new random name and the address of that name."""
        ...

    async def tunnel_names(self) -> list[str]:
        """The name of every session's tunnel or address still on Cloudflare."""
        ...

    async def remove_tunnel(self, name: str) -> None:
        """Removes the tunnel named `name` and its address, whichever of them is still there. What Cloudflare fails to
        remove is logged, and `tunnel_names` still names it."""
        ...
