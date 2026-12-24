"""Credits' Stripe port: the one way the Front desk sells Credits, through Stripe's Checkout page, learns a payment
was made, and refunds part of one. Its adapter and its fake sit beside it."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from voicewell.front_desk.database import AccountId

__all__ = ["Payment", "Stripe"]


@dataclass(frozen=True)
class Payment:
    """One payment Stripe confirmed: its own id, which never changes, the Account it buys Credits for, what was paid
    and the fee Stripe took from it, in US cents."""

    id: str
    account: AccountId
    paid_cents: int
    fee_cents: int


class Stripe(Protocol):
    """Voicewell's Stripe account, through the keys the Front desk holds."""

    @property
    def test_mode(self) -> bool:
        """Whether those keys are test keys, so no real money moves."""
        ...

    async def checkout(self, account: AccountId, cents: int) -> str:
        """The address of a Stripe Checkout page where `account` pays `cents` for Credits, and from which it comes back
        to the Phone page."""
        ...

    async def paid(self, body: bytes, headers: Mapping[str, str]) -> Payment | None:
        """The payment a delivery to the Front desk's Stripe address confirms, or None unless Stripe sent it and it
        confirms a payment. Stripe may deliver the same payment more than once."""
        ...

    async def refund(self, payment: str, cents: int, key: str) -> None:
        """Refunds `cents` of the payment `payment`, no more than is left of it, to its card. Asked again with the same
        `key` and `cents`, it refunds nothing more. When it fails, the refund may have been made or not."""
        ...
