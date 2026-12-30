from collections.abc import Mapping
from dataclasses import dataclass
from typing import NewType, Protocol

from voicewell.front_desk.credits.cents import Cents
from voicewell.front_desk.database import AccountId

__all__ = ["Payment", "PaymentId", "RefundKey", "Stripe"]

PaymentId = NewType("PaymentId", str)
RefundKey = NewType("RefundKey", str)


@dataclass(frozen=True)
class Payment:
    id: PaymentId
    account: AccountId
    paid: Cents
    fee: Cents


class Stripe(Protocol):
    @property
    def test_mode(self) -> bool: ...

    async def checkout(self, account: AccountId, amount: Cents) -> str: ...

    async def paid(self, body: bytes, headers: Mapping[str, str]) -> Payment | None: ...

    async def refund(self, payment: PaymentId, amount: Cents, *, key: RefundKey) -> None: ...
