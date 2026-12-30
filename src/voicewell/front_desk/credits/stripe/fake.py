import hashlib
import hmac
import itertools
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

import httpx2

from voicewell.front_desk.credits.stripe import Payment, PaymentId, RefundKey
from voicewell.front_desk.database import AccountId

_SIGNATURE_HEADER = "Stripe-Signature"
_SECRET = b"the fake Stripe's signing secret"


@dataclass(frozen=True)
class StripesCall:
    body: bytes
    headers: Mapping[str, str]


class FakeStripe:
    def __init__(self, *, test_mode: bool) -> None:
        self.test_mode = test_mode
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

    async def checkout(self, account: AccountId, cents: int) -> str:
        address = f"https://checkout.stripe.test/{next(self._numbers)}"
        self.checkouts[address] = (account, cents)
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
        said = json.loads(body)
        return Payment(said["payment"], said["account"], said["paid"], said["fee"])

    async def refund(self, payment: PaymentId, cents: int, *, key: RefundKey) -> None:
        if self._trouble == "out of reach":
            raise httpx2.ConnectError("Stripe can't be reached")
        if key in self._keys:
            return
        made = self.refunds.setdefault(payment, [])
        assert 0 < cents <= self._paid[payment] - sum(made), "Stripe refunds no more than is left of a payment"
        self._keys.add(key)
        made.append(cents)
        if self._trouble == "answers lost":
            raise httpx2.ReadTimeout("Stripe's answer never arrived")


def _signed(body: bytes) -> str:
    return hmac.new(_SECRET, body, hashlib.sha256).hexdigest()
