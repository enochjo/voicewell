from dataclasses import dataclass
from typing import Protocol

from voicewell.shared.desk_link import HaikuUse

__all__ = ["Anthropic", "ToFillIn"]


@dataclass(frozen=True)
class ToFillIn[Form]:
    form: type[Form]
    instructions: str
    given: str
    most_tokens: int
    thinks: bool


class Anthropic(Protocol):
    @property
    def used(self) -> HaikuUse: ...

    async def fill_in[Form](self, asked: ToFillIn[Form]) -> Form | None: ...
