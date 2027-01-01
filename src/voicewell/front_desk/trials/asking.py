from collections.abc import Awaitable
from datetime import UTC, datetime
from decimal import Decimal

import httpx2

from voicewell.front_desk.accounts.google import GoogleAccount
from voicewell.front_desk.credits.stripe import PaymentId
from voicewell.front_desk.faked import FakedVoicewell, Line, buy_form, money_in
from voicewell.front_desk.trials.story import Story
from voicewell.front_desk.website import asks
from voicewell.hosting import page_asks
from voicewell.hosting.page_asks import Ask, Record, SignInMark
from voicewell.shared.wire import read_any_version, written

_LONG_BEFORE = datetime.min.replace(tzinfo=UTC)


class Host:
    def __init__(self, person: GoogleAccount) -> None:
        self.person = person
        self.sign_in = SignInMark("")
        self.given = 0
        self.payments: list[PaymentId] = []
        self.money_came_at = _LONG_BEFORE

    def signs_in(self, sign_in: SignInMark) -> None:
        self.sign_in = sign_in

    def gets(self, cents: int, *, at: datetime) -> None:
        self.given += cents
        self.money_came_at = at

    def pays(self, payment: PaymentId) -> None:
        self.payments.append(payment)


def cents_in(worded: str) -> int:
    return int(Decimal(worded.replace("$", "")) * 100)


async def unless_lost(answer: Awaitable[httpx2.Response]) -> httpx2.Response | None:
    try:
        return await answer
    except httpx2.TransportError:
        return None


class Asking:
    def __init__(self, voicewell: FakedVoicewell, story: Story) -> None:
        self._voicewell = voicewell
        self._story = story

    async def account(self, host: Host) -> page_asks.AccountShown:
        shown = await self.insisted(page_asks.SEE_ACCOUNT, page_asks.SeeAccount(host.sign_in))
        assert isinstance(shown, page_asks.AccountShown), "a Host stays signed in all evening"
        return shown

    async def refund(
        self, host: Host
    ) -> page_asks.AccountShown | asks.RefundableChanged | asks.EndSessionFirst | page_asks.SignedOut:
        refundable = money_in(await self.account(host)).refundable
        return await self.insisted(asks.REFUND, asks.Refund(host.sign_in, refundable or "$0.00"))

    async def opens_checkout(self, host: Host, offer: int) -> str:
        while True:
            buying = Line(self._voicewell).asks(
                "POST", path=asks.BUY_PATH, body=buy_form(host.sign_in, offer), headers={}
            )
            answer = await unless_lost(buying)
            if answer is not None and answer.headers["location"] != asks.STRIPE_UNREACHED:
                return answer.headers["location"]
            await self._story.clock.sleep(2)

    async def insisted[Asked: Record, Answer: Record](self, ask: Ask[Asked, Answer], asked: Asked) -> Answer:
        while (answer := await self.asked(ask, asked)) is None:
            await self._story.clock.sleep(2)
        return answer

    async def asked[Asked: Record, Answer: Record](self, ask: Ask[Asked, Answer], asked: Asked) -> Answer | None:
        answer = await unless_lost(Line(self._voicewell).asks("POST", path=ask.path, body=written(asked), headers={}))
        if answer is None:
            return None
        if answer.status_code != httpx2.codes.OK:
            self._story.fault(f"{asked} was answered {answer.status_code}")
        return read_any_version(answer.text, ask.answers)
