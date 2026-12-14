"""Forms the Judge fills in on the owner's subscription, a few at a time, each asked again until it comes back whole,
counting the asks and the subscription dollars they used; and the commands that have Opus make something for each Test
meeting by such forms, keeping each meeting as it is made."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from voicewell.bench.stopped import Stopped
from voicewell.bench.timed_turns import Turn
from voicewell.bench.translation.transcripts import Meeting
from voicewell.claude_code import ClaudeCode

# Forms asked for at once: quicker, without crowding the subscription. Guessed.
AT_ONCE = 4
# Tries at one form before giving up on it. Guessed.
TRIES = 3
# Turns said just before a run's, given to Opus so it knows what they follow.
_TURNS_BEFORE = 5


class OpusForms:
    """The Judge's forms; `asks` and `dollars` count every one asked, whole or not."""

    def __init__(self, claude_code: ClaudeCode) -> None:
        self._claude_code = claude_code
        self.asks = 0
        self.dollars = 0.0
        self._at_once = asyncio.Semaphore(AT_ONCE)

    async def stop_unless_through_the_subscription(self, so: str) -> None:
        """Raises Stopped unless the Judge is asked on the owner's subscription, saying that `so` and how to log in."""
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
        """The Judge's form about `run`, turns of `meeting`, read by `whole`, asked for again until whole. Raises
        Stopped, in one line, when it never comes whole."""
        for _ in range(TRIES):
            filled_in = await self.filled_in(instructions, asked, schema)
            if filled_in is not None and (read := whole(filled_in)) is not None:
                return read
        raise Stopped(
            f"Opus filled in no whole form for {meeting.name}'s turns {run.start + 1} to {run.stop} in {TRIES} tries, "
            "so it stopped; the meetings already made are kept, so running it again carries on."
        )

    async def filled_in(self, instructions: str, asked: str, schema: dict[str, Any]) -> Any | None:
        """The Judge's form, asked for once; None when none came back whole: cut off, too slow, or an error."""
        async with self._at_once:
            answer = await self._claude_code.opus_form(instructions, asked, schema)
        self.asks += 1
        self.dollars += answer.dollars
        return answer.filled_in


def made_by_opus(
    claude_code: ClaudeCode,
    meetings: Sequence[Meeting],
    what: str,
    make: Callable[[Meeting, OpusForms], Awaitable[None]],
) -> str:
    """Has `make` make and keep `what`, such as "answer sheet", for each of `meetings` in turn, and says what it
    asked. Raises Stopped, in one line, when the Judge isn't on the subscription or a form never comes whole."""
    if not meetings:
        return f"Every meeting already has its {what}, so Opus wasn't asked."
    asking = OpusForms(claude_code)

    async def made() -> None:
        await asking.stop_unless_through_the_subscription("Opus wasn't asked")
        # One meeting at a time, so a run stopped part-way keeps every meeting it finished.
        for meeting in meetings:
            await make(meeting, asking)

    asyncio.run(made())
    count = f"{len(meetings)} meeting{'s' * (len(meetings) != 1)}"
    return (
        f"Made the {what} for {count}, asking Opus {asking.asks} times for ${asking.dollars:.2f} of the subscription."
    )


def turns_before(meeting: Meeting, run: range) -> list[Turn]:
    """The few turns of `meeting` said just before `run`'s, given to Opus so it knows what they follow."""
    return list(meeting.turns[max(0, run.start - _TURNS_BEFORE) : run.start])
