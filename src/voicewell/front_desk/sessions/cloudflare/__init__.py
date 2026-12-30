from typing import Protocol

from voicewell.shared.keys import Key

__all__ = ["Cloudflare"]


class Cloudflare(Protocol):
    async def make_tunnel(self, name: str) -> Key: ...

    def address(self, name: str) -> str: ...

    async def reaches(self, name: str) -> bool: ...

    async def tunnel_names(self) -> list[str]: ...

    async def remove_tunnel(self, name: str) -> None: ...
