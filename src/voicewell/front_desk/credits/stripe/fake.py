import hashlib
import hmac
import itertools
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

import httpx2

from voicewell.front_desk.credits.cents import Cents
from voicewell.front_desk.credits.stripe import Payment, PaymentId, RefundKey
from voicewell.hosting.groups import AccountId
from voicewell.shared.wire import read_others

_SIGNATURE_HEADER = "Stripe-Signature"
_SECRET = b"the fake Stripe's signing secret"


@dataclass(frozen=True)
class StripesCall:
    body: bytes
    headers: Mapping[str, str]


@dataclass(frozen=True)
class _Paid:
    payment: PaymentId
    account: AccountId
    paid: int
    fee: int


class FakeStripe:
    def __init__(self, *, test_mode: bool) -> None:
        self.test_mode = test_mode
        self.checkout_pages = "https://checkout.stripe.test"
        self._trouble: Literal["out of reach", "answers lost"] | None = None
        self._numbers = itertools.count(1)
        self.checkouts: dict[str, tuple[AccountId, int]] = {}
        self.refunds: dict[PaymentId, list[int]] = {}
        self._paid: dict[PaymentId, int] = {}
        self._keys: set[RefundKey] = set()

    def goes_out_of_reach(self) -> None:
        self._trouble = "out of reach"

    def loses_its_answers(self) -> None:
        self._trouble = "answers lost"

    def answers_again(self) -> None:
        self._trouble = None

    async def checkout(self, account: AccountId, amount: Cents) -> str:
        self._is_reached()
        address = f"{self.checkout_pages}/{next(self._numbers)}"
        self.checkouts[address] = (account, amount.count)
        self._answers()
        return address

    def pay(self, checkout: str, fee_cents: int) -> StripesCall:
        account, cents = self.checkouts[checkout]
        payment = PaymentId(f"pi_{checkout.rsplit('/', 1)[1]}")
        self._paid[payment] = cents
        body = json.dumps({"payment": payment, "account": account, "paid": cents, "fee": fee_cents}).encode()
        return StripesCall(body, {_SIGNATURE_HEADER: _signed(body)})

    async def paid(self, body: bytes, headers: Mapping[str, str]) -> Payment | None:
        if not hmac.compare_digest(headers.get(_SIGNATURE_HEADER, ""), _signed(body)):
            return None
        said = read_others(body, _Paid)
        return Payment(said.payment, said.account, paid=Cents(said.paid), fee=Cents(said.fee))

    async def refund(self, payment: PaymentId, amount: Cents, *, key: RefundKey) -> None:
        self._is_reached()
        if key in self._keys:
            return
        made = self.refunds.setdefault(payment, [])
        assert 0 < amount.count <= self._paid[payment] - sum(made), "Stripe refunds no more than is left of a payment"
        self._keys.add(key)
        made.append(amount.count)
        self._answers()

    def _is_reached(self) -> None:
        if self._trouble == "out of reach":
            raise httpx2.ConnectError("Stripe can't be reached")

    def _answers(self) -> None:
        if self._trouble == "answers lost":
            raise httpx2.ReadTimeout("Stripe's answer never arrived")


def _signed(body: bytes) -> str:
    return hmac.new(_SECRET, body, hashlib.sha256).hexdigest()
