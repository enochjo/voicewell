from collections.abc import Mapping
from pathlib import Path
from typing import Literal, Protocol

__all__ = [
    "BELOW_THE_TAB",
    "CLOCK_HIGH",
    "CONTROLS_HIGH",
    "HIGH",
    "PICTURES",
    "SHOWS_WITHIN_SECONDS",
    "FromTheTab",
    "HeldPhone",
    "NoPhone",
    "NotOnTheScreen",
]

PICTURES = Path("phone_page/pictures")
SHOWS_WITHIN_SECONDS = 20
HIGH = 852
CLOCK_HIGH = 59
CONTROLS_HIGH = 83

type FromTheTab = Literal["far-from", "near", "beside"]
BELOW_THE_TAB: Mapping[FromTheTab, int] = {"far-from": 260, "near": 100, "beside": 0}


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
