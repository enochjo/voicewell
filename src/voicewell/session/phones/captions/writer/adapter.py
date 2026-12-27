from collections.abc import Callable

import httpx2

from voicewell.session.config import CaptionEntries
from voicewell.session.phones.captions.writer import ToWrite, Written
from voicewell.shared.anthropic import Anthropic, form
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import HaikuUse
from voicewell.shared.languages import LANGUAGES

_ENGLISH = "english"


class HaikuWriter:
    def __init__(
        self, api_key: str, clock: Clock, entries: CaptionEntries, *, made: Callable[[], httpx2.AsyncBaseTransport]
    ) -> None:
        self._anthropic = Anthropic(api_key, clock, model=entries.model, made=made)
        self._entries = entries

    @property
    def used(self) -> HaikuUse:
        return self._anthropic.used

    async def write(self, request: ToWrite) -> Written | None:
        language = LANGUAGES[request.language].english_name
        answered = await self._anthropic.fill_in(
            form(**{written: {"type": "string"} for written in (_ENGLISH, language.lower())}),
            instructions=self._entries.instructions.replace("{language}", language),
            given=_in_words(request),
            most_tokens=self._entries.most_tokens,
            thinks=False,
        )
        if answered is None:
            return None
        return Written(_in_one_line(answered[_ENGLISH]), _in_one_line(answered[language.lower()]))


def _in_words(request: ToWrite) -> str:
    before = "\n".join(f"Voice {said.voice}: {said.english}" for said in request.before)
    hearings = "\n".join(f"- {hearing}" for hearing in request.hearings)
    return f"Conversation so far:\n{before or '(nothing yet)'}\n\nNewest turn, by Voice {request.voice}:\n{hearings}"


def _in_one_line(text: object) -> str:
    return " ".join(str(text).split())
