"""Anthropic's Messages API as the live translator asks it, answered by a stand-in for Anthropic's servers: the one
adapter whose own promise, asking again while Anthropic is busy, no seam's fake can reach."""

import asyncio
from typing import Any

import httpx2

from voicewell.anthropic import Answered, Anthropic
from voicewell.clock.stepped import SteppedClock

# Anthropic's answer when it is overloaded.
OVERLOADED = 529
A_REPLY: dict[str, Any] = {
    "content": [{"type": "text", "text": "안녕하세요"}],
    "stop_reason": "end_turn",
    "usage": {"input_tokens": 1000, "output_tokens": 200},
}


def asked_of(answers: list[int], clock: SteppedClock) -> tuple[Answered | None, list[float]]:
    """What asking Anthropic once comes to when its servers give `answers` in turn, each a status, 200 with a reply;
    and when each request reached them, in seconds on `clock` from the ask."""
    began = clock.now()
    reached: list[float] = []
    left = iter(answers)

    def answer(_request: httpx2.Request) -> httpx2.Response:
        reached.append((clock.now() - began).total_seconds())
        status = next(left)
        return httpx2.Response(status, json=A_REPLY if status == 200 else {"type": "error"})

    anthropic = Anthropic("a key", clock, transport=httpx2.MockTransport(answer))
    answered = asyncio.run(anthropic.asked({"max_tokens": 10, "messages": []}))
    return answered, reached


class TestAskingAnthropic:
    def test_an_ask_anthropic_is_too_busy_for_is_asked_again_and_answered(self) -> None:
        answered, reached = asked_of([OVERLOADED, 200], SteppedClock())

        # 1,000 tokens read and 200 written at 0.001 and 0.005 cents a hundred: 0.02 cents.
        assert answered == Answered(A_REPLY["content"], 0.02)
        assert reached == [0.0, 2.0]

    def test_an_ask_anthropic_refuses_as_wrong_is_never_asked_again(self) -> None:
        answered, reached = asked_of([400, 200], SteppedClock())

        assert answered is None
        assert reached == [0.0]

    def test_an_ask_anthropic_stays_too_busy_for_is_given_up_after_four_tries_waiting_2_4_and_8_s(self) -> None:
        answered, reached = asked_of([OVERLOADED] * 5, SteppedClock())

        assert answered is None
        assert reached == [0.0, 2.0, 6.0, 14.0]
