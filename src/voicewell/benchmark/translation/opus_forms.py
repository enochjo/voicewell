"""Forms Opus fills in on the owner's subscription, a few at a time, each asked again until it comes back whole,
counting the asks and the subscription dollars they used."""

import asyncio
from collections.abc import Callable
from typing import Any

from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.translation.transcripts import Meeting
from voicewell.claude_code import ClaudeCode

# Forms asked for at once: quicker, without crowding the subscription. Guessed.
AT_ONCE = 4
# Tries at one form before giving up on it. Guessed.
TRIES = 3


class OpusForms:
    """Opus's forms; `asks` and `dollars` count every one asked, whole or not."""

    def __init__(self, claude_code: ClaudeCode) -> None:
        self._claude_code = claude_code
        self.asks = 0
        self.dollars = 0.0
        self._at_once = asyncio.Semaphore(AT_ONCE)

    async def stop_unless_through_the_subscription(self, so: str) -> None:
        """Raises Stopped unless Opus is asked on the owner's subscription, saying that `so` and how to log in."""
        if not await self._claude_code.through_the_subscription():
            raise Stopped(
                f"Claude Code isn't logged in through the Claude subscription, so {so}: "
                "run claude auth login, then scripts/check-accounts."
            )

    async def form[T](
        self,
        meeting: Meeting,
        run: range,
        instructions: str,
        asked: str,
        schema: dict[str, Any],
        whole: Callable[[Any], T | None],
    ) -> T:
        """Opus's form about `run`, turns of `meeting`, read by `whole`, asked for again until whole. Raises
        Stopped, in one line, when it never comes whole."""
        for _ in range(TRIES):
            filled_in = await self._filled_in(instructions, asked, schema)
            if filled_in is not None and (read := whole(filled_in)) is not None:
                return read
        raise Stopped(
            f"Opus filled in no whole form for {meeting.name}'s turns {run.start + 1} to {run.stop} in {TRIES} tries, "
            "so it stopped; the meetings already made are kept, so running it again carries on."
        )

    async def _filled_in(self, instructions: str, asked: str, schema: dict[str, Any]) -> Any | None:
        """Opus's form, asked for once; None when none came back whole: cut off, too slow, or an error."""
        async with self._at_once:
            answer = await self._claude_code.opus_form(instructions, asked, schema)
        self.asks += 1
        self.dollars += answer.dollars
        return answer.filled_in
