"""The translator's Replay, for the Benchmark: an ask asked before, word for word, model and instructions included, is
answered at once from the reply kept, and only a new ask goes to the translator. Translation requests, guesses and guesses
put into words are each kept so."""

import hashlib
import json
from collections.abc import Callable
from typing import Any, Protocol

from voicewell.bubbles.translator import (
    Ask,
    Clause,
    Guess,
    GuessToTranslate,
    ToGuess,
    ToTranslate,
    TranslatedGuess,
    Translation,
    Translator,
)


class KeptReplies(Protocol):
    """Where replies are kept between plays, each by a key naming its whole ask: the reply it gives back for a key is
    the reply once given to that ask."""

    def recall(self, key: str) -> str | None: ...

    def keep(self, key: str, value: str) -> None: ...


class Replay:
    """`translator`, its replies kept in `kept` by the ask whole, as `sent` says it: an ask kept is answered at once
    from its reply, costing nothing; any other goes to `translator`, and a reply is kept. `fresh` and `remembered`
    count the asks each way, of every kind, and `failed` the fresh ones given no reply."""

    def __init__(self, translator: Translator, sent: Callable[[Ask], str], kept: KeptReplies) -> None:
        self._translator = translator
        self._sent = sent
        self._kept = kept
        self.fresh = 0
        self.remembered = 0
        self.failed = 0

    async def translate(self, asked: ToTranslate) -> Translation | None:
        key, kept = self._recalled(asked)
        if kept is not None:
            return Translation(tuple(Clause(last_word, text) for last_word, text in kept), 0.0)
        reply = await self._translator.translate(asked)
        self._answered(key, None if reply is None else [[clause.last_word, clause.text] for clause in reply.clauses])
        return reply

    async def guess(self, asked: ToGuess) -> Guess | None:
        key, kept = self._recalled(asked)
        if kept is not None:
            return Guess(tuple(kept), 0.0)
        reply = await self._translator.guess(asked)
        self._answered(key, None if reply is None else list(reply.words))
        return reply

    async def translate_guess(self, asked: GuessToTranslate) -> TranslatedGuess | None:
        key, kept = self._recalled(asked)
        if kept is not None:
            return TranslatedGuess(kept, 0.0)
        reply = await self._translator.translate_guess(asked)
        self._answered(key, None if reply is None else reply.word)
        return reply

    def _recalled(self, asked: Ask) -> tuple[str, Any]:
        """The key of `asked`, and its reply as kept, or None, counting it fresh, when none is kept."""
        key = hashlib.sha256(self._sent(asked).encode()).hexdigest()
        if (kept := self._kept.recall(key)) is None:
            self.fresh += 1
            return key, None
        self.remembered += 1
        return key, json.loads(kept)

    def _answered(self, key: str, reply: object) -> None:
        """Keeps `reply` to the fresh ask of `key`; None is no reply, so the ask goes to the translator again next
        time."""
        if reply is None:
            self.failed += 1
            return
        self._kept.keep(key, json.dumps(reply, ensure_ascii=False))
