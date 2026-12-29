from decimal import Decimal
from typing import NewType

__all__ = ["Money", "dollars", "dollars_of", "whole_dollars"]

Money = NewType("Money", str)


def dollars(cents: int) -> Money:
    return Money(f"{'-' if cents < 0 else ''}${abs(cents) // 100}.{abs(cents) % 100:02d}")


def whole_dollars(cents: int) -> Money:
    return Money(f"${cents // 100}")


def dollars_of(amount: Decimal) -> Money:
    return Money(f"${amount:.2f}")
