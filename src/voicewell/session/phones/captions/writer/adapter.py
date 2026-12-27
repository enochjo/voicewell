import json
import logging
from collections.abc import Callable, Mapping, Sequence

import httpx2

from voicewell.session.phones.captions.writer import ToWrite
from voicewell.session.phones.captions.writer.anthropic import Anthropic
from voicewell.session.config import CaptionEntries
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import HaikuUse
from voicewell.shared.languages import LANGUAGES

log = logging.getLogger(__name__)

_CAPTION: Mapping[str, object] = {
    "type": "object",
    "properties": {"caption": {"type": "string"}},
    "required": ["caption"],
    "additionalProperties": False,
}


class HaikuWriter:
    def __init__(
        self, api_key: str, clock: Clock, entries: CaptionEntries, *, made: Callable[[], httpx2.AsyncBaseTransport]
    ) -> None:
        self._anthropic = Anthropic(api_key, clock, model=entries.model, made=made)
        self._entries = entries

    @property
    def used(self) -> HaikuUse:
        return self._anthropic.used

    async def write(self, request: ToWrite) -> str | None:
        answered = await self._anthropic.asked(
            {
                "model": self._entries.model,
                "max_tokens": self._entries.most_tokens,
                "thinking": {"type": "disabled"},
                "system": self._entries.instructions.replace("{language}", LANGUAGES[request.language].english_name),
                "messages": [{"role": "user", "content": _in_words(request)}],
                "output_config": {"format": {"type": "json_schema", "schema": _CAPTION}},
            }
        )
        if answered is None:
            return None
        try:
            return _caption(answered)
        except ValueError:
            log.exception("Haiku's answer can't be read, so it gives no caption")
            return None


def _in_words(request: ToWrite) -> str:
    before = "\n".join(f"Voice {said.voice}: {said.text}" for said in request.before)
    hearings = "\n".join(f"- {hearing}" for hearing in request.hearings)
    return f"Conversation so far:\n{before or '(nothing yet)'}\n\nNewest turn, by Voice {request.voice}:\n{hearings}"


def _caption(answered: Sequence[object]) -> str:
    match answered:
        case [{"type": "text", "text": str(text)}]:
            match json.loads(text):
                case {"caption": str(caption)}:
                    return " ".join(caption.split())
    raise ValueError("it isn't one caption")
