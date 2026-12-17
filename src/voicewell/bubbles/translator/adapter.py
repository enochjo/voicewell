"""The translator's adapter: Claude Haiku, translating live speech, with the Anthropic key."""

import json
import re
from collections.abc import Callable, Iterable
from typing import Any, assert_never

from voicewell.anthropic import Anthropic, as_sent
from voicewell.bubbles.translator import (
    TranslatorRequest,
    Clause,
    Guess,
    GuessToTranslate,
    Said,
    SaidWord,
    ToGuess,
    ToTranslate,
    TranslatedGuess,
    Translation,
    as_translated,
)
from voicewell.clock import Clock
from voicewell.hearing import DROWNED_WORD, DrownedWord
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


# The one way Haiku guesses: a form it fills in, the whole speech first, then each gap's answer and chance, though no
# guess is held to it; the `sentence` form of research/haiku_guessing/round2.py, branch prototype/707-haiku-candidates.
GUESSES = {
    "name": "fill_gaps",
    "description": "Gives the best answer for every gap, with its chance of being right.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "sentence": {
                "type": "string",
                "description": "The whole speech as you think it was said, gaps filled, before answering each gap.",
            },
            "gaps": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "gap": {"type": "integer", "description": "The gap's number."},
                        "answer": {
                            "type": "string",
                            "description": (
                                'The one word most likely said there, or "-" if most likely nothing was said there.'
                            ),
                        },
                        "chance": {
                            "type": "integer",
                            "description": "Your chance, 0 to 100, that this answer is right.",
                        },
                    },
                    "required": ["gap", "answer", "chance"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["sentence", "gaps"],
        "additionalProperties": False,
    },
}
# The one way Haiku puts a Guessed word into a Target language: a form holding the one word.
GUESS_IN_WORDS = {
    "name": "show_word",
    "description": "Gives the one word that fills the gap in the translation.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"word": {"type": "string", "description": "The one word that fills the gap."}},
        "required": ["word"],
        "additionalProperties": False,
    },
}
# The answer meaning nothing was said at a gap.
NOTHING_SAID = "-"


class HaikuTranslator:
    """Keeps the translator's promises with Claude Haiku, using the account's Anthropic key, which goes to Anthropic
    and nowhere else, waiting on `clock` before asking again while Anthropic is busy; asking as the Config's `entries`
    say: its model, instructions, answer caps and thinking."""

    def __init__(self, api_key: str, clock: Clock, entries: TranslationSection) -> None:
        self._anthropic = Anthropic(api_key, clock, entries.model)
        self._entries = entries

    async def translate(self, request: ToTranslate) -> Translation | None:
        body = _translation_request(request, self._entries)
        read = await self._form_filled(body, lambda form: tuple(_clause(clause) for clause in form["clauses"]))
        return None if read is None else Translation(*read)

    def sent(self, request: TranslatorRequest) -> str:
        """The request `request` whole, a Translation request, a guess or a Guessed word to translate, as Haiku is sent
        it: its model, its instructions and every word, so two requests giving the same are the same request."""
        match request:
            case ToTranslate():
                body = _translation_request(request, self._entries)
            case ToGuess():
                body = _guess_request(request, self._entries)
            case GuessToTranslate():
                body = _guess_in_words_request(request, self._entries)
            case _:
                assert_never(request)
        return json.dumps(as_sent(body, self._entries.model), ensure_ascii=False, sort_keys=True)

    async def guess(self, request: ToGuess) -> Guess | None:
        body = _guess_request(request, self._entries)
        gaps = sum(isinstance(word, DrownedWord) and word.guess is None for word in request.speech)

        def words(form: dict[str, Any]) -> tuple[str | None, ...]:
            by_gap = {int(gap["gap"]): gap["answer"] for gap in form["gaps"]}
            return tuple(_guessed_word(by_gap[number]) for number in range(1, gaps + 1))

        read = await self._form_filled(body, words)
        return None if read is None else Guess(*read)

    async def translate_guess(self, request: GuessToTranslate) -> TranslatedGuess | None:
        read = await self._form_filled(
            _guess_in_words_request(request, self._entries), lambda form: _guessed_word(form["word"])
        )
        if read is None or (word := read[0]) is None:
            return None
        return TranslatedGuess(word, read[1])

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


def _guess_request(request: ToGuess, entries: TranslationSection) -> dict[str, object]:
    return {
        "max_tokens": entries.most_tokens,
        "thinking": {"type": entries.thinking},
        "system": _filled_in(entries.guessing_instructions, GUESSES),
        "messages": [{"role": "user", "content": _to_guess_in_words(request, entries)}],
        "tools": [GUESSES],
        "tool_choice": {"type": "tool", "name": GUESSES["name"]},
    }


def _guess_in_words_request(request: GuessToTranslate, entries: TranslationSection) -> dict[str, object]:
    return {
        "max_tokens": entries.most_guess_tokens,
        "thinking": {"type": entries.thinking},
        "system": _filled_in(
            entries.guess_translating_instructions, GUESS_IN_WORDS, target_language=request.target_language
        ),
        "messages": [{"role": "user", "content": _guess_to_translate_in_words(request)}],
        "tools": [GUESS_IN_WORDS],
        "tool_choice": {"type": "tool", "name": GUESS_IN_WORDS["name"]},
    }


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
    """One clause of Haiku's answer, each "…" a word of its own however Haiku spaced it, so the reader's grey "…" sits
    where it put it; raises TypeError when it isn't one."""
    last_word, text = clause["last_word"], clause["translation"]
    if not isinstance(last_word, int) or not isinstance(text, str):
        raise TypeError(clause)
    return Clause(last_word, " ".join(re.sub(DROWNED_WORD, f" {DROWNED_WORD} ", text).split()))


def _guessed_word(answer: object) -> str | None:
    """`answer`, Haiku's for one gap, as a guess: one word, or None for nothing said, or for anything else, such as two
    words or none."""
    if not isinstance(answer, str):
        raise TypeError(answer)
    word = answer.strip().strip("[]")
    if word == NOTHING_SAID or not word or len(word.split()) != 1 or word == DROWNED_WORD:
        return None
    return word


def _to_guess_in_words(request: ToGuess, entries: TranslationSection) -> str:
    # As the prototype asked: each line a JSON string, quoted speech, each speaker by their voice's number.
    speech: list[str] = []
    clues: list[str] = []
    for word in request.speech:
        if isinstance(word, DrownedWord) and word.guess is None:
            number = len(clues) + 1
            speech.append(f"[{number}]")
            likely = [(spelling, chance) for spelling, chance in word.heard if chance >= entries.least_chance][
                : entries.shown_heard
            ]
            heard = ", ".join(f'"{spelling}" {chance:.0%}' for spelling, chance in likely)
            clues.append(f"[{number}]: heard {heard or 'no word'}; nothing said here {word.nothing:.0%}")
        else:
            speech.append(_written([word]))
    return (
        f"The meeting before, oldest first:\n{_said(request.meeting)}\n\n"
        f"{_speaker(request.voice)}'s speech with gaps: {json.dumps(' '.join(speech), ensure_ascii=False)}\n\n"
        "What the speech recogniser heard at each gap:\n" + "\n".join(clues) + "\n\n"
        f"Said just after, oldest first:\n{_said(request.after)}"
    )


def _guess_to_translate_in_words(request: GuessToTranslate) -> str:
    # The guessed word in square brackets, every other Drowned word "…", as its translation shows it.
    speech = [
        f"[{word.guess}]" if place == request.place and isinstance(word, DrownedWord) else as_translated([word])
        for place, word in enumerate(request.speech)
    ]
    gap = sum(isinstance(word, DrownedWord) for word in request.speech[: request.place]) + 1
    return (
        f"The clause: {json.dumps(' '.join(speech), ensure_ascii=False)}\n"
        f"Its translation: {json.dumps(request.translated, ensure_ascii=False)}\n"
        f'The guessed word goes in the translation\'s "…" number {gap}, counting from the start.'
    )


def _said(lines: tuple[Said, ...]) -> str:
    return (
        "\n".join(
            f"{_speaker(line.voice)} said: {json.dumps(_written(line.words), ensure_ascii=False)}" for line in lines
        )
        or "(nothing)"
    )


def _written(words: Iterable[SaidWord]) -> str:
    """`words` as Haiku is shown them to guess from: each Drowned word "…", or its Guessed word in square brackets."""
    return " ".join(
        word if isinstance(word, str) else DROWNED_WORD if word.guess is None else f"[{word.guess}]" for word in words
    )


def _request_in_words(request: ToTranslate) -> str:
    # Each line goes as a JSON string, quoted speech whose own quotation marks can't end it.
    # Each speaker is given by their voice's number, a code, never a name.
    meeting = "\n".join(
        f"{_speaker(line.voice)} said: {json.dumps(as_translated(line.words), ensure_ascii=False)}\n"
        f"Translated: {json.dumps(line.translated, ensure_ascii=False)}"
        for line in request.meeting
    )
    # Numbered by the speech model's own timed words, never by spaces, which some languages don't write between words.
    words = [as_translated([word]) for word in request.speech]
    numbered = " ".join(f"{number}:{word}" for number, word in enumerate(words, 1))
    state = (
        "The speaker has finished this speech, so every clause will be shown now."
        if request.finished
        else "The speaker may still be talking: more words may follow these."
    )
    return (
        f"The meeting so far, oldest first:\n{meeting or '(nothing yet)'}\n\n"
        f"The speech to translate: {json.dumps(as_translated(request.speech), ensure_ascii=False)}\n"
        f"Its words by number: {numbered}\n"
        f"{state}"
    )


def _speaker(voice: int | None) -> str:
    return "Someone not yet known" if voice is None else f"Speaker {voice}"
