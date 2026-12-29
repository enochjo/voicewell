from collections.abc import Awaitable
from datetime import UTC, datetime
from decimal import Decimal

import httpx2

from voicewell.front_desk.accounts import SignInMark
from voicewell.front_desk.accounts.google import GoogleAccount
from voicewell.front_desk.faked import FakedVoicewell, Line
from voicewell.front_desk.trials.story import Story
from voicewell.front_desk.website import asks
from voicewell.front_desk.website.asks import Ask, Record
from voicewell.shared.money import Money
from voicewell.shared.tasks import Failed
from voicewell.shared.wire import read_any_version, written

_LONG_BEFORE = datetime.min.replace(tzinfo=UTC)


class Host:
    def __init__(self, person: GoogleAccount) -> None:
        self.person = person
        self._sign_in: SignInMark | None = None
        self.given = 0
        self.payments: list[str] = []
        self.money_came_at = _LONG_BEFORE

    @property
    def is_signed_in(self) -> bool:
        return self._sign_in is not None

    @property
    def sign_in(self) -> SignInMark:
        assert self._sign_in is not None, "a Host asks nothing before signing in"
        return self._sign_in

    def signs_in(self, sign_in: SignInMark) -> None:
        self._sign_in = sign_in

    def gets(self, cents: int, *, at: datetime) -> None:
        self.given += cents
        self.money_came_at = at

    def pays(self, payment: str) -> None:
        self.payments.append(payment)


def cents_in(worded: Money) -> int:
    return int(Decimal(worded.replace("$", "")) * 100)


async def unless_lost(answer: Awaitable[httpx2.Response]) -> httpx2.Response | Failed:
    try:
        return await answer
    except httpx2.TransportError:
        return Failed()


class Asking:
    def __init__(self, voicewell: FakedVoicewell, story: Story) -> None:
        self._voicewell = voicewell
        self._story = story

    async def account(self, host: Host) -> asks.AccountShown:
        shown = await self.insisted(asks.SEE_ACCOUNT, asks.SeeAccount(host.sign_in))
        assert isinstance(shown, asks.AccountShown), "a Host stays signed in all evening"
        return shown

    async def insisted[Asked: Record, Answer: Record](self, ask: Ask[Asked, Answer], asked: Asked) -> Answer:
        while isinstance(answer := await self.asked(ask, asked), Failed):
            await self._story.clock.sleep(2)
        return answer

    async def asked[Asked: Record, Answer: Record](self, ask: Ask[Asked, Answer], asked: Asked) -> Answer | Failed:
        answer = await unless_lost(Line(self._voicewell).asks("POST", path=ask.path, body=written(asked), headers={}))
        if isinstance(answer, Failed):
            return answer
        if answer.status_code != httpx2.codes.OK:
            self._story.fault(f"{asked} was answered {answer.status_code}")
        return read_any_version(answer.text, ask.answers)
