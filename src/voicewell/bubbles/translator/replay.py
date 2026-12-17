"""The translator's Replay, for the Benchmark: a request made before, word for word, model and instructions included, is
answered at once from the reply kept, and only a new one goes to the translator. Translation requests, guesses and guesses
put into words are each kept so."""

import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from voicewell.bubbles.translator import (
    TranslatorRequest,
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
    """Where replies are kept between plays, each by a key naming its whole request: the reply it gives back for a key is
    the reply once given to that request."""

    def recall(self, key: str) -> str | None: ...

    def keep(self, key: str, value: str) -> None: ...


class Replay:
    """`translator`, its replies kept in `kept` by the request whole, as `sent` says it: a request kept is answered at once
    from its reply, costing nothing; any other goes to `translator`, and a reply is kept. A request already out waits for
    that one's reply, as kept, so requests at once get the same reply as requests one after another. `fresh` and `remembered`
    count the requests each way, of every kind, and `failed` the fresh ones given no reply."""

    def __init__(self, translator: Translator, sent: Callable[[TranslatorRequest], str], kept: KeptReplies) -> None:
        self._translator = translator
        self._sent = sent
        self._kept = kept
        # Each fresh request still out, by its key: set once its reply is kept, or given up.
        self._out: dict[str, asyncio.Event] = {}
        self.fresh = 0
        self.remembered = 0
        self.failed = 0

    async def translate(self, request: ToTranslate) -> Translation | None:
        return await self._replied(
            request,
            lambda: self._translator.translate(request),
            lambda reply: [[clause.last_word, clause.text] for clause in reply.clauses],
            lambda kept: Translation(tuple(Clause(last_word, text) for last_word, text in kept), 0.0),
        )

    async def guess(self, request: ToGuess) -> Guess | None:
        return await self._replied(
            request,
            lambda: self._translator.guess(request),
            lambda reply: list(reply.words),
            lambda kept: Guess(tuple(kept), 0.0),
        )

    async def translate_guess(self, request: GuessToTranslate) -> TranslatedGuess | None:
        return await self._replied(
            request,
            lambda: self._translator.translate_guess(request),
            lambda reply: reply.word,
            lambda kept: TranslatedGuess(kept, 0.0),
        )

    async def _replied[R](
        self,
        request: TranslatorRequest,
        fresh: Callable[[], Awaitable[R | None]],
        to_keep: Callable[[R], object],
        from_kept: Callable[[Any], R],
    ) -> R | None:
        """The reply to `request`: from the one kept, made by `from_kept`; or else `fresh`, kept as `to_keep` makes it,
        counting it fresh; None, counted failed, is no reply, so the request goes to the translator again next time."""
        key = hashlib.sha256(self._sent(request).encode()).hexdigest()
        while (out := self._out.get(key)) is not None:
            await out.wait()
        if (kept := self._kept.recall(key)) is not None:
            self.remembered += 1
            return from_kept(json.loads(kept))
        self.fresh += 1
        self._out[key] = asyncio.Event()
        try:
            reply = await fresh()
            if reply is None:
                self.failed += 1
            else:
                self._kept.keep(key, json.dumps(to_keep(reply), ensure_ascii=False))
            return reply
        finally:
            self._out.pop(key).set()
