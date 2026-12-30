from dataclasses import dataclass
from typing import Protocol

from voicewell.shared.desk_link import NO_HAIKU, HaikuUse

__all__ = ["Haiku", "NoTranslator", "OpenAiCompatible", "ToFillIn", "Translator", "TranslatorChoice"]


@dataclass(frozen=True)
class Haiku:
    anthropic_api_key: str


@dataclass(frozen=True)
class OpenAiCompatible:
    address: str
    model: str
    api_key: str | None


@dataclass(frozen=True)
class NoTranslator:
    @property
    def haiku_used(self) -> HaikuUse:
        return NO_HAIKU


type TranslatorChoice = Haiku | OpenAiCompatible | NoTranslator


@dataclass(frozen=True)
class ToFillIn[Form]:
    form: type[Form]
    instructions: str
    given: str
    most_tokens: int
    thinks: bool


class Translator(Protocol):
    @property
    def haiku_used(self) -> HaikuUse: ...

    async def fill_in[Form](self, asked: ToFillIn[Form]) -> Form | None: ...
