import asyncio
import hashlib
import json
from collections.abc import Callable
from typing import Protocol

from voicewell.session.bubbles.translator import Clause, ToTranslate, Translation, Translator


class KeptReplies(Protocol):
    def recall(self, key: str) -> str | None: ...

    def keep(self, key: str, *, value: str) -> None: ...


class Replay:
    def __init__(self, translator: Translator, sent: Callable[[ToTranslate], str], kept: KeptReplies) -> None:
        self._translator = translator
        self._sent = sent
        self._kept = kept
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
            return Translation(tuple(Clause(last_word, text) for last_word, text in json.loads(kept)))
        self.fresh += 1
        self._out[key] = asyncio.Event()
        try:
            reply = await self._translator.translate(request)
            if reply is None:
                self.failed += 1
            else:
                clauses = [[clause.last_word, clause.text] for clause in reply.clauses]
                self._kept.keep(key, value=json.dumps(clauses, ensure_ascii=False))
            return reply
        finally:
            self._out.pop(key).set()
