"""Sessions' port to Cloudflare, which gives each session's GPU a tunnel, so a Session address of its own leads to it. Its
adapter and its fake sit beside it."""

from typing import Protocol

__all__ = ["Cloudflare"]


class Cloudflare(Protocol):
    """The tunnels of every session, each by the one name its caller gave it, which begins as every session's does."""

    async def make_tunnel(self, name: str) -> str:
        """Makes the new tunnel `name`, with its address, and answers the token its GPU opens it with. When it fails, some of
        it may be there."""
        ...

    def address(self, name: str) -> str:
        """Where the tunnel `name` is reached, such as https://voicewell-session-1a2b.voicewell.stream."""
        ...

    async def reaches(self, name: str) -> bool:
        """Whether a program answers through the tunnel `name` now."""
        ...

    async def tunnel_names(self) -> list[str]:
        """The name of every session's tunnel of which anything is left."""
        ...

    async def remove_tunnel(self, name: str) -> None:
        """Removes what is left of the tunnel `name`, once its GPU is gone. What Cloudflare fails to remove is logged, and
        `tunnel_names` still names it."""
        ...
