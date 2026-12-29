from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from voicewell.front_desk.credits.refund_life import Refund
from voicewell.front_desk.database import AccountId

__all__ = ["Payment", "Stripe"]


@dataclass(frozen=True)
class Payment:
    id: str
    account: AccountId
    paid_cents: int
    fee_cents: int


class Stripe(Protocol):
    @property
    def test_mode(self) -> bool: ...

    async def checkout(self, account: AccountId, cents: int) -> str: ...

    async def paid(self, body: bytes, headers: Mapping[str, str]) -> Payment | None: ...

    async def refund(self, taken: Refund) -> None: ...
