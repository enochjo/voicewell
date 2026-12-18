"""The translator's adapter: Claude Haiku, translating live speech, with the Anthropic key."""

import json
from collections.abc import Callable
from typing import Any

from voicewell.anthropic import Anthropic, TokensUsed, as_sent
from voicewell.bubbles.translator import (
    Clause,
    ToTranslate,
    Translation,
)
from voicewell.clock import Clock
from voicewell.settings import TranslationSection

# The one way Haiku answers: a form it must fill in, so its answer is always the translation, clause by clause.
CLAUSES = {
    "name": "show_clauses",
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
    """Keeps the translator's promises with Claude Haiku, using the account's Anthropic key, which goes to Anthropic
    and nowhere else, waiting on `clock` before asking again while Anthropic is busy; asking as the Config's `entries`
    say: its model, instructions, answer caps and thinking."""

    def __init__(self, api_key: str, clock: Clock, entries: TranslationSection) -> None:
        self._anthropic = Anthropic(api_key, clock, entries.model)
        self._entries = entries

    @property
    def used(self) -> TokensUsed:
        return self._anthropic.used

    async def translate(self, request: ToTranslate) -> Translation | None:
        body = _translation_request(request, self._entries)
        read = await self._form_filled(body, lambda form: tuple(_clause(clause) for clause in form["clauses"]))
        return None if read is None else Translation(*read)

    def sent(self, request: ToTranslate) -> str:
        """The Translation request `request` whole, as Haiku is sent it: its model, its instructions and every word, so
        two requests giving the same are the same request."""
        body = _translation_request(request, self._entries)
        return json.dumps(as_sent(body, self._entries.model), ensure_ascii=False, sort_keys=True)

    async def _form_filled[T](
        self, body: dict[str, object], read: Callable[[dict[str, Any]], T]
    ) -> tuple[T, float] | None:
        """The one form filled in answering `body`, as `read` reads it, and its cost in US cents; None for any other
        answer, such as one cut off, a refusal, or one `read` can't read, so the asker goes on without it."""
        answered = await self._anthropic.asked(body)
        if answered is None:
            return None
        try:
            (form,) = (block["input"] for block in answered.content if block["type"] == "tool_use")
            return read(form), answered.cents
        except (ValueError, KeyError, TypeError):
            return None


def _translation_request(request: ToTranslate, entries: TranslationSection) -> dict[str, object]:
    # The whole answer at once and nothing cached, as measured in the prototypes (branch prototype/771-asking); each
    # request stands alone.
    instructions = _filled_in(
        entries.translating_instructions,
        CLAUSES,
        source_language=request.source_language,
        target_language=request.target_language,
    )
    return {
        "max_tokens": entries.most_tokens,
        "thinking": {"type": entries.thinking},
        "system": instructions,
        "messages": [{"role": "user", "content": _request_in_words(request)}],
        "tools": [CLAUSES],
        "tool_choice": {"type": "tool", "name": CLAUSES["name"]},
    }


def _filled_in(instructions: str, form: dict[str, Any], **codes: str) -> str:
    """The Config's `instructions` with `{form}` the name of the `form` Haiku fills in, and each other placeholder, such
    as `{target_language}`, its code in `codes`."""
    for name, value in {"form": form["name"], **codes}.items():
        instructions = instructions.replace(f"{{{name}}}", value)
    return instructions


def _clause(clause: dict[str, object]) -> Clause:
    """One clause of Haiku's answer, one space between words; raises TypeError when it isn't one."""
    last_word, text = clause["last_word"], clause["translation"]
    if not isinstance(last_word, int) or not isinstance(text, str):
        raise TypeError(clause)
    return Clause(last_word, " ".join(text.split()))


def _request_in_words(request: ToTranslate) -> str:
    # Each line goes as a JSON string, quoted speech whose own quotation marks can't end it.
    # Each speaker is given by their voice's number, a code, never a name.
    meeting = "\n".join(
        f"{_speaker(line.voice)} said: {json.dumps(' '.join(line.words), ensure_ascii=False)}\n"
        f"Translated: {json.dumps(line.translated, ensure_ascii=False)}"
        for line in request.meeting
    )
    # Numbered by the speech model's own timed words, never by spaces, which some languages don't write between words.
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
