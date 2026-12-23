"""Anthropic's Messages API as the live translator asks it, answered by a stand-in for Anthropic's servers: the one
adapter whose own promise, asking again while Anthropic is busy, no seam's fake can reach."""

import asyncio
from typing import Any

import httpx2

from voicewell.shared.anthropic import Answered, Anthropic, TokensUsed
from voicewell.shared.clock.stepped import SteppedClock

# Anthropic's answer when it is overloaded.
OVERLOADED = 529
A_REPLY: dict[str, Any] = {
    "content": [{"type": "text", "text": "안녕하세요"}],
    "stop_reason": "end_turn",
    "usage": {"input_tokens": 1000, "output_tokens": 200},
}


def a_reply(input_tokens: int, output_tokens: int, stop_reason: str = "end_turn") -> dict[str, Any]:
    """Anthropic's reply having read `input_tokens` and written `output_tokens`, stopping for `stop_reason`."""
    return A_REPLY | {
        "stop_reason": stop_reason,
        "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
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

    anthropic = Anthropic("a key", clock, "a model", transport=httpx2.MockTransport(answer))
    answered = asyncio.run(anthropic.asked({"max_tokens": 10, "messages": []}))
    return answered, reached


class TestAskingAnthropic:
    def test_an_ask_anthropic_is_too_busy_for_is_asked_again_and_answered(self) -> None:
        answered, reached = asked_of([OVERLOADED, 200], SteppedClock())

        # 1,000 tokens read and 200 written at $0.10 and $0.50 a million: 0.02 cents.
        assert answered == Answered(A_REPLY["content"], 0.02, TokensUsed(1000, 200))
        assert reached == [0.0, 2.0]


class TestCountingTokens:
    def test_anthropic_keeps_every_token_its_answers_read_and_wrote_cut_off_ones_too(self) -> None:
        replies = iter([a_reply(1000, 200), a_reply(3000, 64, "max_tokens"), a_reply(500, 40)])
        anthropic = Anthropic(
            "a key",
            SteppedClock(),
            "a model",
            transport=httpx2.MockTransport(lambda _request: httpx2.Response(200, json=next(replies))),
        )

        async def asked_thrice() -> list[Answered | None]:
            return [await anthropic.asked({"max_tokens": 64, "messages": []}) for _ in range(3)]

        answers = asyncio.run(asked_thrice())

        assert [answer and answer.used for answer in answers] == [TokensUsed(1000, 200), None, TokensUsed(500, 40)]
        assert anthropic.used == TokensUsed(4500, 304)
