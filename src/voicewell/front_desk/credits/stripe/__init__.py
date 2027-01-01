from collections.abc import Mapping
from dataclasses import dataclass
from typing import NewType, Protocol

from voicewell.front_desk.credits.cents import Cents
from voicewell.hosting.groups import AccountId

__all__ = ["Payment", "PaymentId", "RefundKey", "Stripe"]

PaymentId = NewType("PaymentId", str)
RefundKey = NewType("RefundKey", str)


@dataclass(frozen=True)
class Payment:
    id: PaymentId
    account: AccountId
    paid: Cents
    credits: Cents


class Stripe(Protocol):
    @property
    def test_mode(self) -> bool: ...

    @property
    def checkout_pages(self) -> str: ...

    async def checkout(self, account: AccountId, credits_sold: Cents, *, price: Cents) -> str: ...

    async def paid(self, body: bytes, headers: Mapping[str, str]) -> Payment | None: ...

    async def refund(self, payment: PaymentId, amount: Cents, *, key: RefundKey) -> None: ...
