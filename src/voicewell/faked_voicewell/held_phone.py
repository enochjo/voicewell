from pathlib import Path
from typing import Literal, Protocol

__all__ = ["PICTURES", "SHOWS_WITHIN_SECONDS", "FromTheTab", "HeldPhone", "NoPhone", "NotOnTheScreen"]

PICTURES = Path("phone_page/pictures")
SHOWS_WITHIN_SECONDS = 20

type FromTheTab = Literal["far-from", "near", "beside"]


class NoPhone(Exception):
    pass


class NotOnTheScreen(Exception):
    pass


class HeldPhone(Protocol):
    @property
    def kind(self) -> str: ...

    async def opens(self, address: str) -> None: ...

    async def taps(self, name: str) -> None: ...

    async def types(self, words: str) -> None: ...

    async def swipes_down(self) -> None: ...

    async def scrolls(self, words: str, to: FromTheTab) -> None: ...

    async def reloads(self) -> None: ...

    async def sees(self, words: str) -> None: ...

    async def sees_within(self, seconds: float, words: str) -> None: ...

    async def pictured(self, file: Path) -> None: ...
