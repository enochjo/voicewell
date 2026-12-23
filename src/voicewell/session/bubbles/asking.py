"""Asking the translator: each request within the time limit, all still out kept hold of, and each request and what came
of it said to the Trace."""

import asyncio
from collections.abc import Callable

from voicewell.session.bubbles.translator import ToTranslate, Translation, Translator
from voicewell.session.trace import Recorder, Saying
from voicewell.shared.clock import Clock


class Asking:
    """Asks `translator`, giving each request up once `time_limit_seconds` have passed on `clock`, the session's, so the
    Benchmark's clock counts the translator's real time."""

    def __init__(self, translator: Translator, clock: Clock, time_limit_seconds: float, recorder: Recorder) -> None:
        self._translator = translator
        self._clock = clock
        self._time_limit_seconds = time_limit_seconds
        self._recorder = recorder
        # Every request not yet answered, and every one that failed, to fail whoever waits for them.
        self._out: set[asyncio.Task[None]] = set()

    def ask(self, request: ToTranslate, showing: str, answered: Callable[[Translation | None], None]) -> None:
        """Asks for `request`, its Bubble already showing `showing`, and returns at once. `answered` is told the
        translation as soon as it arrives, or None once the translator fails or the time limit passes."""

        async def asked() -> None:
            answered(await self._translated(request, showing))

        asking = asyncio.create_task(asked())
        self._out.add(asking)
        asking.add_done_callback(self._done)

    def unseen(self, request: ToTranslate, translation: Translation) -> None:
        """Says that `translation`, the answer to `request`, showed nothing."""
        self._said(
            "answer unseen",
            f'Never shown: "{translation.text}", for "{" ".join(request.speech)}", as none of its clauses '
            "was ready to show, or its Bubble's words changed or it ended first.",
        )

    async def all_answered(self) -> None:
        """Returns once every request so far, and every one made as they were answered, is answered or given up. Fails if
        showing an answer did."""
        while self._out:
            await asyncio.gather(*self._out)
            # A gather of answers all in answers at once, before their own callbacks have taken them out of `_out`.
            await asyncio.sleep(0)

    def _done(self, asking: asyncio.Task[None]) -> None:
        if not asking.cancelled() and asking.exception() is None:
            self._out.discard(asking)

    async def _translated(self, request: ToTranslate, showing: str) -> Translation | None:
        speech = " ".join(request.speech)
        after = f', its Bubble already showing "{showing}"' if showing else ""
        limit = f"the time limit of {self._time_limit_seconds} s"
        sent = self._clock.now()
        self._said("requested", f'Asked the translator for {request.target_language} of "{speech}"{after}.')
        try:
            translation = await self._within_the_limit(request)
        except TimeoutError:
            self._said(
                "no answer", f'No answer for "{speech}": it timed out at {limit}; its words wait for the next request.'
            )
            return None
        took = f"after {(self._clock.now() - sent).total_seconds():.1f} s"
        if translation is None:
            self._said(
                "no answer",
                f'No answer for "{speech}": the translator gave no translation, within {limit}, {took}, as when it '
                "fails or refuses; its words wait for the next request.",
            )
        else:
            self._said("answered", f'Answered {took} for "{speech}": "{translation.text}".')
        return translation

    async def _within_the_limit(self, request: ToTranslate) -> Translation | None:
        """The translator's answer to `request`; raises TimeoutError once the time limit passes on the session's clock."""

        async def end_at_time_limit(limit: asyncio.Timeout) -> None:
            await self._clock.sleep(self._time_limit_seconds)
            limit.reschedule(asyncio.get_running_loop().time())

        async with asyncio.timeout(None) as limit:
            ending = asyncio.create_task(end_at_time_limit(limit))
            try:
                return await self._translator.translate(request)
            finally:
                ending.cancel()

    def _said(self, label: str, explanation: str) -> None:
        if self._recorder.keeps:
            self._recorder.said(Saying("Translation", None, label, explanation))
