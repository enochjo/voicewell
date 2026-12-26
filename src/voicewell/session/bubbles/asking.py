import asyncio
import logging
from collections.abc import Callable

from voicewell.session.bubbles.events import (
    BubbleEvent,
    TranslationAnswered,
    TranslationAsked,
    TranslationFailed,
    TranslationUnseen,
)
from voicewell.session.bubbles.translator import ToTranslate, Translation, Translator
from voicewell.session.watcher import Watcher
from voicewell.shared.clock import Clock

log = logging.getLogger(__name__)


class Asking:
    def __init__(
        self, translator: Translator, clock: Clock, time_limit_seconds: float, watcher: Watcher[BubbleEvent]
    ) -> None:
        self._translator = translator
        self._clock = clock
        self._time_limit_seconds = time_limit_seconds
        self._watcher = watcher
        self._out: set[asyncio.Task[None]] = set()

    def ask(self, request: ToTranslate, showing: str, answered: Callable[[Translation | None], None]) -> None:

        async def asked() -> None:
            translation = await self._translated(request, showing)
            try:
                answered(translation)
            except Exception:
                log.exception("A translation couldn't be shown")
                raise
            self._out.discard(asking)

        asking = asyncio.create_task(asked())
        self._out.add(asking)

    def unseen(self, request: ToTranslate, translation: Translation) -> None:
        self._watcher.saw(TranslationUnseen(request, translation))

    async def all_answered(self) -> None:
        while self._out:
            await asyncio.gather(*self._out)

    async def _translated(self, request: ToTranslate, showing: str) -> Translation | None:
        sent = self._clock.now()
        self._watcher.saw(TranslationAsked(request, showing))
        too_late = False
        translation = None
        try:
            translation = await self._within_the_limit(request)
        except TimeoutError:
            log.warning("No translation came within %s seconds", self._time_limit_seconds)
            too_late = True
        seconds = (self._clock.now() - sent).total_seconds()
        if translation is None:
            self._watcher.saw(TranslationFailed(request, seconds, too_late))
        else:
            self._watcher.saw(TranslationAnswered(request, translation, seconds))
        return translation

    async def _within_the_limit(self, request: ToTranslate) -> Translation | None:

        async def end_at_time_limit(limit: asyncio.Timeout) -> None:
            await self._clock.sleep(self._time_limit_seconds)
            limit.reschedule(asyncio.get_running_loop().time())

        async with asyncio.timeout(None) as limit:
            ending = asyncio.create_task(end_at_time_limit(limit))
            try:
                return await self._translator.translate(request)
            finally:
                ending.cancel()
