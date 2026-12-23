"""The translator's Replay, for the Benchmark: a request made before, word for word, model and instructions included, is
answered at once from the reply kept, and only a new one goes to the translator."""

import asyncio
import hashlib
import json
from collections.abc import Callable
from typing import Protocol

from voicewell.session.bubbles.translator import Clause, ToTranslate, Translation, Translator


class KeptReplies(Protocol):
    """Where replies are kept between plays, each by a key naming its whole request: the reply it gives back for a key is
    the reply once given to that request."""

    def recall(self, key: str) -> str | None: ...

    def keep(self, key: str, value: str) -> None: ...


class Replay:
    """`translator`, its replies kept in `kept` by the request whole, as `sent` says it: a request kept is answered at once
    from its reply, costing nothing; any other goes to `translator`, and a reply is kept. A request already out waits for
    that one's reply, as kept, so requests at once get the same reply as requests one after another. `fresh` and `remembered`
    count the requests each way, and `failed` the fresh ones given no reply."""

    def __init__(self, translator: Translator, sent: Callable[[ToTranslate], str], kept: KeptReplies) -> None:
        self._translator = translator
        self._sent = sent
        self._kept = kept
        # Each fresh request still out, by its key: set once its reply is kept, or given up.
        self._out: dict[str, asyncio.Event] = {}
        self.fresh = 0
        self.remembered = 0
        self.failed = 0

    async def translate(self, request: ToTranslate) -> Translation | None:
        key = hashlib.sha256(self._sent(request).encode()).hexdigest()
        while (out := self._out.get(key)) is not None:
            await out.wait()
        if (kept := self._kept.recall(key)) is not None:
            self.remembered += 1
            return Translation(tuple(Clause(last_word, text) for last_word, text in json.loads(kept)), 0.0)
        self.fresh += 1
        self._out[key] = asyncio.Event()
        try:
            reply = await self._translator.translate(request)
            if reply is None:
                self.failed += 1
            else:
                clauses = [[clause.last_word, clause.text] for clause in reply.clauses]
                self._kept.keep(key, json.dumps(clauses, ensure_ascii=False))
            return reply
        finally:
            self._out.pop(key).set()
