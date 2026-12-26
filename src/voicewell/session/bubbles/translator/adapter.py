import json
import logging
from collections.abc import Callable, Mapping, Sequence

import httpx2

from voicewell.session.bubbles.translator import (
    Clause,
    ToTranslate,
    Translation,
)
from voicewell.session.bubbles.translator.anthropic import Anthropic
from voicewell.session.config import TranslationSection
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import HaikuUse

log = logging.getLogger(__name__)

_FORM = "show_clauses"
_CLAUSES: Mapping[str, object] = {
    "name": _FORM,
    "description": "Gives the speech translated clause by clause.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "clauses": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "last_word": {"type": "integer", "description": "The number of the clause's last word."},
                        "translation": {
                            "type": "string",
                            "description": "The clause translated, as a finished clause.",
                        },
                    },
                    "required": ["last_word", "translation"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["clauses"],
        "additionalProperties": False,
    },
}


class HaikuTranslator:
    def __init__(
        self,
        api_key: str,
        clock: Clock,
        entries: TranslationSection,
        *,
        made: Callable[[], httpx2.AsyncBaseTransport],
    ) -> None:
        self._anthropic = Anthropic(api_key, clock, model=entries.model, made=made)
        self._entries = entries

    @property
    def used(self) -> HaikuUse:
        return self._anthropic.used

    async def translate(self, request: ToTranslate) -> Translation | None:
        answered = await self._anthropic.asked(_translation_request(request, self._entries))
        if answered is None:
            return None
        try:
            return _translation(answered)
        except ValueError:
            log.exception("Haiku's answer can't be read, so it gives no translation")
            return None

    def sent(self, request: ToTranslate) -> str:
        return json.dumps(_translation_request(request, self._entries), ensure_ascii=False, sort_keys=True)


def _translation_request(request: ToTranslate, entries: TranslationSection) -> dict[str, object]:
    instructions = _filled_in(
        entries.translating_instructions,
        form=_FORM,
        source_language=request.source_language,
        target_language=request.target_language,
    )
    return {
        "model": entries.model,
        "max_tokens": entries.most_tokens,
        "thinking": {"type": entries.thinking},
        "system": instructions,
        "messages": [{"role": "user", "content": _request_in_words(request)}],
        "tools": [_CLAUSES],
        "tool_choice": {"type": "tool", "name": _FORM},
    }


def _filled_in(instructions: str, **codes: str) -> str:
    for name, value in codes.items():
        instructions = instructions.replace(f"{{{name}}}", value)
    return instructions


def _translation(answered: Sequence[object]) -> Translation:
    forms = [block for block in answered if isinstance(block, dict) and block.get("type") == "tool_use"]
    match forms:
        case [{"input": {"clauses": [*clauses]}}]:
            return Translation(tuple(_clause(clause) for clause in clauses))
        case _:
            raise ValueError("it isn't one form that lists its clauses")


def _clause(clause: object) -> Clause:
    match clause:
        case {"last_word": int(last_word), "translation": str(text)}:
            return Clause(last_word, " ".join(text.split()))
        case _:
            raise ValueError("a clause lacks its last word or its translation")


def _request_in_words(request: ToTranslate) -> str:
    meeting = "\n".join(
        f"{_speaker(line.voice)} said: {json.dumps(' '.join(line.words), ensure_ascii=False)}\n"
        f"Translated: {json.dumps(line.translated, ensure_ascii=False)}"
        for line in request.meeting
    )
    words = list(request.speech)
    numbered = " ".join(f"{number}:{word}" for number, word in enumerate(words, 1))
    state = (
        "The speaker has finished this speech, so every clause will be shown now."
        if request.finished
        else "The speaker may still be talking: more words may follow these."
    )
    return (
        f"The meeting so far, oldest first:\n{meeting or '(nothing yet)'}\n\n"
        f"The speech to translate: {json.dumps(' '.join(request.speech), ensure_ascii=False)}\n"
        f"Its words by number: {numbered}\n"
        f"{state}"
    )


def _speaker(voice: int | None) -> str:
    return "Someone not yet known" if voice is None else f"Speaker {voice}"
