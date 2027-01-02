from dataclasses import dataclass
from typing import Protocol

from voicewell.session.ids import VoiceNumber
from voicewell.session.messages import Words
from voicewell.shared.desk_link import HaikuUse
from voicewell.shared.languages import LanguageCode, SpokenLanguage

__all__ = ["Said", "ToRead", "ToTranslate", "Writer"]


@dataclass(frozen=True)
class Said:
    voice: VoiceNumber | None
    words: str


@dataclass(frozen=True)
class ToRead:
    language: SpokenLanguage
    voice: VoiceNumber | None
    hearings: tuple[str, ...]
    before: tuple[Said, ...]


@dataclass(frozen=True)
class ToTranslate:
    into: LanguageCode
    voice: VoiceNumber | None
    words: Words
    or_perhaps: tuple[str, ...]
    before: tuple[Said, ...]


class Writer(Protocol):
    @property
    def haiku_used(self) -> HaikuUse: ...

    async def readings(self, request: ToRead) -> tuple[str, ...] | None: ...

    async def translated(self, request: ToTranslate) -> Words | None: ...
