from dataclasses import dataclass
from typing import Literal, Protocol

from voicewell.shared.desk_link import NO_HAIKU, HaikuUse

__all__ = [
    "Haiku",
    "NoAnswer",
    "NoTranslator",
    "OpenAiCompatible",
    "ToFillIn",
    "Translator",
    "TranslatorChoice",
    "words_in",
]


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


@dataclass(frozen=True)
class NoAnswer:
    why: Literal["out_of_reach", "too_slow", "key_refused", "not_found", "refused", "not_understood", "not_filled_in"]
    said: str


class Translator(Protocol):
    @property
    def haiku_used(self) -> HaikuUse: ...

    async def made_ready(self) -> NoAnswer | None: ...

    async def let_go(self) -> None: ...

    async def fill_in[Form](self, asked: ToFillIn[Form]) -> Form | None: ...


def words_in(text: str) -> str | None:
    return " ".join(text.split()) or None
