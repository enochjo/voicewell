import json
import logging
from collections.abc import Callable, Mapping, Sequence

import httpx2

from voicewell.session.config import CaptionEntries
from voicewell.session.phones.captions.writer import ToWrite, Written
from voicewell.session.phones.captions.writer.anthropic import Anthropic
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import HaikuUse
from voicewell.shared.languages import LANGUAGES

log = logging.getLogger(__name__)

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
        answered = await self._anthropic.asked(
            {
                "model": self._entries.model,
                "max_tokens": self._entries.most_tokens,
                "thinking": {"type": "disabled"},
                "system": self._entries.instructions.replace("{language}", language),
                "messages": [{"role": "user", "content": _in_words(request)}],
                "output_config": {"format": {"type": "json_schema", "schema": _form(language.lower())}},
            }
        )
        if answered is None:
            return None
        try:
            return _caption(answered, language.lower())
        except ValueError:
            log.exception("Haiku's answer can't be read, so it gives no caption")
            return None


def _in_words(request: ToWrite) -> str:
    before = "\n".join(f"Voice {said.voice}: {said.english}" for said in request.before)
    hearings = "\n".join(f"- {hearing}" for hearing in request.hearings)
    return f"Conversation so far:\n{before or '(nothing yet)'}\n\nNewest turn, by Voice {request.voice}:\n{hearings}"


def _form(language: str) -> Mapping[str, object]:
    asked = {written: {"type": "string"} for written in (_ENGLISH, language)}
    return {"type": "object", "properties": asked, "required": list(asked), "additionalProperties": False}


def _caption(answered: Sequence[object], language: str) -> Written:
    match answered:
        case [{"type": "text", "text": str(text)}]:
            return _written(json.loads(text), language)
        case _:
            raise ValueError("it isn't one text")


def _written(form: object, language: str) -> Written:
    if not isinstance(form, dict) or not {_ENGLISH, language} <= form.keys():
        raise ValueError(f"it lacks its English or its {language}")
    return Written(" ".join(str(form[_ENGLISH]).split()), " ".join(str(form[language]).split()))
