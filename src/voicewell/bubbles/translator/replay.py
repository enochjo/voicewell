"""The translator's Replay, for the Bench: a Translation ask asked before, word for word, model and instructions
included, is answered at once from the reply kept, and only a new ask goes to the translator."""

import hashlib
import json
from collections.abc import Callable
from typing import Protocol

from voicewell.bubbles.translator import (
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
    """`translator`, its replies to Translation asks kept in `kept` by the ask whole, as `sent` says it: an ask kept
    is answered at once from its reply, costing nothing; any other goes to `translator`, and a reply is kept. `fresh`
    and `remembered` count the asks each way, and `failed` the fresh ones given no reply. Guesses go to `translator`."""

    def __init__(self, translator: Translator, sent: Callable[[ToTranslate], str], kept: KeptReplies) -> None:
        self._translator = translator
        self._sent = sent
        self._kept = kept
        self.fresh = 0
        self.remembered = 0
        self.failed = 0

    async def translate(self, asked: ToTranslate) -> Translation | None:
        ask = hashlib.sha256(self._sent(asked).encode()).hexdigest()
        if (kept := self._kept.recall(ask)) is not None:
            self.remembered += 1
            return Translation(tuple(Clause(last_word, text) for last_word, text in json.loads(kept)), 0.0)
        self.fresh += 1
        reply = await self._translator.translate(asked)
        # No answer is no reply: the ask goes to the translator again next time.
        self.failed += reply is None
        if reply is not None:
            clauses = [[clause.last_word, clause.text] for clause in reply.clauses]
            self._kept.keep(ask, json.dumps(clauses, ensure_ascii=False))
        return reply

    async def guess(self, asked: ToGuess) -> Guess | None:
        return await self._translator.guess(asked)

    async def translate_guess(self, asked: GuessToTranslate) -> TranslatedGuess | None:
        return await self._translator.translate_guess(asked)
