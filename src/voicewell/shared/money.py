from decimal import ROUND_HALF_DOWN, ROUND_HALF_UP, Decimal
from typing import NewType

__all__ = [
    "Money",
    "cents_of",
    "dollars",
    "dollars_in",
    "dollars_of",
    "whole_cents",
    "whole_cents_half_down",
    "whole_dollars",
]

Money = NewType("Money", str)


def dollars(cents: int) -> Money:
    return Money(f"{'-' if cents < 0 else ''}${abs(cents) // 100}.{abs(cents) % 100:02d}")


def whole_dollars(cents: int) -> Money:
    return Money(f"${cents // 100}")


def cents_of(dollars: Decimal) -> Decimal:
    return dollars * 100


def dollars_in(text: str) -> Decimal:
    return Decimal(text.removeprefix("$"))


def whole_cents(exact: Decimal) -> int:
    return int(exact.quantize(Decimal(1), ROUND_HALF_UP))


def whole_cents_half_down(exact: Decimal) -> int:
    return int(exact.quantize(Decimal(1), ROUND_HALF_DOWN))


def dollars_of(amount: Decimal) -> Money:
    return Money(f"${amount:.2f}")
